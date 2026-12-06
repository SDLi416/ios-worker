"""Run local, session-scoped Maestro takes and verify their simctl footage."""
import hashlib
import json
import math
import os
import re
import shutil
import time
from pathlib import Path

from worker import Problem, atomic_json, ident, within

MAESTRO_VERSION = "2.13.0"
TOOLS_PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
SIMPLE = {"scroll", "hideKeyboard", "waitForAnimationToEnd"}
SELECT = {"tapOn", "doubleTapOn", "longPressOn", "assertVisible", "assertNotVisible"}
SHAPE = {"action", "operation", "session_id", "shot", "take", "setup", "steps"}


def literal(value, limit=240):
    return (isinstance(value, str) and 0 < len(value) <= limit and "${" not in value
            and all(ord(c) >= 32 for c in value))


def selector(value):
    if literal(value):
        return True
    if not isinstance(value, dict) or set(value) not in ({"id"}, {"text"}, {"id", "index"}, {"text", "index"}):
        return False
    index = value.get("index", 0)
    return literal(value.get("id", value.get("text"))) and type(index) is int and 0 <= index <= 99


def valid_step(step):
    if isinstance(step, str):
        return step in SIMPLE
    if not isinstance(step, dict) or len(step) != 1:
        return False
    cmd, value = next(iter(step.items()))
    if cmd in SELECT:
        return selector(value)
    if cmd == "inputText":
        return literal(value)
    if cmd == "swipe" and isinstance(value, dict) and set(value) <= {"direction", "duration"}:
        duration = value.get("duration", 400)
        return value.get("direction") in ("UP", "DOWN", "LEFT", "RIGHT") and type(duration) is int and 100 <= duration <= 2500
    if cmd == "extendedWaitUntil" and isinstance(value, dict):
        return (set(value) in ({"visible", "timeout"}, {"notVisible", "timeout"})
                and selector(value.get("visible", value.get("notVisible")))
                and type(value["timeout"]) is int and 100 <= value["timeout"] <= 15000)
    return False


def validate(req):
    if set(req) - SHAPE or req.get("operation") not in ("rehearse", "record"):
        raise Problem("Choose a studio rehearsal or recording with a session, shot, take and steps")
    for key in ("session_id", "shot", "take"):
        ident(req.get(key))
    for key, lower, upper in (("setup", 0, 20), ("steps", 1, 60)):
        steps = req.get(key, [])
        if not isinstance(steps, list) or not lower <= len(steps) <= upper or not all(valid_step(s) for s in steps):
            raise Problem("Invalid Maestro " + key + ". Use the documented UI command subset.")


def flow_text(bundle, req):
    steps = list(req.get("setup", []))
    record = req["operation"] == "record"
    if record:
        steps.append({"startRecording": "take"})
    steps.extend(req["steps"])
    if record:
        steps.append("stopRecording")
    # JSON is a YAML subset. Strings stay data, including colons and literal newlines.
    return "appId: " + json.dumps(bundle) + "\n---\n" + json.dumps(steps, ensure_ascii=False, indent=2) + "\n"


def media_details(raw):
    try:
        stream = next(s for s in raw["streams"] if s.get("codec_type") == "video")
        frames = int(stream["nb_read_frames"])
        duration = float(stream["duration"])
        width, height = int(stream["width"]), int(stream["height"])
        if stream["codec_name"] != "h264" or frames < 2 or not math.isfinite(duration) or duration < .5 or min(width, height) < 1:
            raise ValueError
    except (KeyError, StopIteration, ValueError, TypeError) as exc:
        raise Problem("The take has no usable H.264 motion track. Check the flow and record another take.", 422) from exc
    return {"codec": "h264", "frames": frames, "seconds": duration, "width": width, "height": height}


def motion_samples(path):
    size = 48 * 64
    count = 0
    first = None
    changed = False
    with path.open("rb") as stream:
        while frame := stream.read(size):
            if len(frame) != size:
                raise Problem("Incomplete motion probe", 422)
            count += 1
            if first is None:
                first = frame
            elif not changed:
                changed = sum(abs(x-y) >= 12 for x, y in zip(first, frame)) >= 3
    if not changed:
        raise Problem("The sampled app area stayed still. Use a screenshot for a hold or retake the visible action.", 422)
    return count


def timings(out, req):
    files = list(out.rglob("commands.json"))
    if len(files) != 1:
        raise Problem("Expected one Maestro command timeline", 422)
    rows = json.loads(files[0].read_text())
    rows.sort(key=lambda row: row["metadata"]["sequenceNumber"])
    rows = [r for r in rows if r["metadata"].get("depth", 0) == 0 and
            not ({"defineVariablesCommand", "applyConfigurationCommand"} & r["command"].keys())]
    if req["operation"] == "record":
        start = next((i for i,r in enumerate(rows) if "startRecordingCommand" in r["command"]), None)
        if start is None or not rows or "stopRecordingCommand" not in rows[-1]["command"]:
            raise Problem("Missing recording marks in the Maestro timeline", 422)
        mark = rows[start]["metadata"]
        origin = mark["timestamp"] + mark["duration"]
        rows = rows[start + 1:-1]
    else:
        rows = rows[len(req.get("setup", [])):]
        origin = rows[0]["metadata"]["timestamp"] if rows else 0
    if len(rows) != len(req["steps"]) or any(r["metadata"].get("status") != "COMPLETED" for r in rows):
        raise Problem("Maestro did not complete the expected shot steps", 422)
    return [{"step": i + 1, "command": step if isinstance(step, str) else next(iter(step)),
             "start_ms": max(0, row["metadata"]["timestamp"] - origin), "duration_ms": row["metadata"]["duration"]}
            for i, (step, row) in enumerate(zip(req["steps"], rows))]


class Studio:
    def __init__(self, worker):
        self.w = worker
        self.base = self.w.root / "Service/automation/studio"
        self.maestro = self.base / "maestro/bin/maestro"
        self.java = self.base / "jdk/Contents/Home"

    def doctor(self):
        self.w.guard()
        tools = {"maestro": os.access(self.maestro, os.X_OK), "java": os.access(self.java/"bin/java", os.X_OK),
                 **{k: bool(shutil.which(k, path=TOOLS_PATH)) for k in ("ffprobe", "ffmpeg", "xcrun")}}
        return {"ready": all(tools.values()), "tools": tools, "pinned_maestro": MAESTRO_VERSION,
                "modes": ["rehearse", "record"], "capture": "simctl/h264", "schema": 1}

    def existing(self, req):
        validate(req)
        for job in reversed(self.w.state["jobs"].values()):
            previous = job["request"]
            if previous.get("action") == "studio" and all(previous.get(k) == req.get(k) for k in ("session_id", "operation", "shot", "take")):
                if previous != req:
                    raise Problem("This take already has a different flow. Use a new take ID.", 409)
                return job
        self.w.development.session(req["session_id"])
        return None

    def run(self, jid, req, result):
        w = self.w
        s = w.development.session(req["session_id"])
        w.development.check_device({"session_id": s["id"]})
        w.simulator(s["simulator_id"])
        if not self.doctor()["ready"]:
            raise Problem("Prepare the studio toolchain on the Mac first", 503)
        if s.get("original_orientation"):
            # Closing a session must still be able to restore an orientation it changed.
            s["studio_restore_orientation"] = True
        w.development.launch(jid, s, {})
        tmp = w.managed_dir("temporary", jid)
        flow = tmp / "flow.yaml"
        text = flow_text(s["bundle_id"], req)
        flow.write_text(text, encoding="utf-8")
        java_home = self.base/"java-home"
        java_home.mkdir(exist_ok=True, mode=0o700)
        env = {"JAVA_HOME": str(self.java),
               "JAVA_TOOL_OPTIONS": f'-Duser.home="{java_home}" -Djava.io.tmpdir="{tmp}"',
               "MAESTRO_CLI_NO_ANALYTICS": "1", "MAESTRO_CLI_NO_UPDATE_CHECK": "1",
               "MAESTRO_CLI_ANALYSIS_NOTIFICATION_DISABLED": "true", "MAESTRO_DRIVER_STARTUP_TIMEOUT": "90000"}
        out = tmp/"maestro-output"
        w.run(jid, [str(self.maestro), "test", "--no-ansi", "--platform", "ios", "--device", s["simulator_id"],
                    "--test-output-dir", str(out), "--debug-output", str(tmp/"debug"), str(flow)],
              cwd=tmp, timeout=300, extra_env=env)
        manifest = {"schema": 1, "shot": req["shot"], "take": req["take"], "operation": req["operation"],
                    "bundle_id": s["bundle_id"], "build_job_id": s["build_job_id"], "maestro": MAESTRO_VERSION,
                    "flow_sha256": hashlib.sha256(text.encode()).hexdigest(), "events": timings(out, req)}
        if req["operation"] == "record":
            files = [p for p in out.rglob("*") if p.is_file() and p.stem == "take" and p.suffix.lower() in {".mov", ".mp4"}]
            if len(files) != 1:
                raise Problem("Maestro completed without exactly one take", 422)
            video = tmp/"footage.mp4"
            ffmpeg = shutil.which("ffmpeg", path=TOOLS_PATH)
            w.run(jid, [ffmpeg, "-v", "error", "-nostdin", "-i", str(files[0]), "-map", "0:v:0", "-c:v", "copy",
                        "-movflags", "+faststart", str(video)], timeout=120)
            data, _ = w.run(jid, [shutil.which("ffprobe", path=TOOLS_PATH), "-v", "error", "-count_frames",
                               "-show_streams", "-of", "json", str(video)], capture=True, timeout=150)
            media = media_details(json.loads(data))
            sample = tmp/"motion.gray"
            w.run(jid, [ffmpeg, "-v", "error", "-nostdin", "-i", str(video), "-vf",
                        "fps=5,crop=iw:ih*0.82:0:ih*0.10,scale=48:64:flags=area,format=gray",
                        "-f", "rawvideo", str(sample)], timeout=120)
            media["motion_samples"] = motion_samples(sample)
            manifest["video"] = media
            # Protect published media through disconnects and service restarts.
            atomic_json(result/".keep", {"studio_job": jid})
            video.replace(result/"footage.mp4")
            w.add_artifact(jid, result/"footage.mp4", "video")
        (result/"flow.yaml").write_text(text, encoding="utf-8")
        w.add_artifact(jid, result/"flow.yaml", "maestro-flow")
        atomic_json(result/"shot.json", manifest)
        w.add_artifact(jid, result/"shot.json", "shot-manifest")
        if req["operation"] == "record":
            files[0].unlink()
            sample.unlink()
        return manifest

    def acknowledge(self, jid, digests):
        with self.w.lock:
            self.w.guard()
            job = self.w.get_job(jid)
            if job["status"] != "succeeded" or job["request"].get("action") != "studio" or job["request"]["operation"] != "record":
                raise Problem("Only completed studio recordings accept receipts", 409)
            expected = {a["name"]: a["sha256"] for a in job["artifacts"]}
            if not expected or digests != expected:
                raise Problem("Receipt must match every published artifact", 409)
            if not job.get("studio_received_at"):
                self.w.state["jobs"][jid]["studio_received_at"] = time.time()
                self.w.save()
            directory = self.w.root/"Results"/ident(jid)
            if directory.is_dir() and not directory.is_symlink():
                marker = within(self.w.root/"Results", directory)/".keep"
                if marker.is_file() and not marker.is_symlink():
                    try:
                        owned = json.loads(marker.read_bytes()) == {"studio_job": jid}
                    except (ValueError, UnicodeDecodeError):
                        owned = False
                    if owned:
                        marker.unlink()
            return {"job_id": jid, "received": True, "files": len(expected)}
