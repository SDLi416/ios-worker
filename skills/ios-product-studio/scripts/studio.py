"""Portable director for the iOS Worker. Python 3.9+; credentials stay on the client."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import subprocess
import time
import uuid

sys.dont_write_bytecode = True
from transport import Client

SKILL = Path(__file__).resolve().parents[1]
ARTIFACTS = {"flow.yaml", "footage.mp4", "shot.json"}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def ident(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value):
        raise ValueError("Expected a Worker identifier")
    return value


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def profile(explicit):
    if explicit or os.environ.get("IOS_WORKER_CONFIG"):
        return Path(explicit or os.environ["IOS_WORKER_CONFIG"])
    for folder in [SKILL.parent, Path.home()/".agents/skills", Path.home()/".codex/skills", Path.home()/".claude/skills"]:
        candidate = folder/"ios-worker/private/connection.json"
        if candidate.is_file():
            return candidate
    raise ValueError("Set IOS_WORKER_CONFIG to your existing build connection.json, with its CA alongside it.")


def wait(client, job):
    print("Worker job " + job["id"], file=sys.stderr, flush=True)
    deadline = time.monotonic() + 600
    while job["status"] in {"running", "queued"} and time.monotonic() < deadline:
        time.sleep(2)
        job = client.request("GET", "/v1/jobs/" + ident(job["id"]) + "/summary")
    if job["status"] != "succeeded":
        raise RuntimeError(f"Job {job['id']} is {job['status']}. {job.get('error', '')} Inspect its log or retry the same take to find it.")
    return {"job_id": job["id"], "status": job["status"], "result": job.get("result", {})}


def submit(client, body):
    return wait(client, client.request("POST", "/v1/jobs", body))


def take(client, session, shot_path, take_id, operation):
    shot = read(shot_path)
    if not isinstance(shot, dict) or set(shot) - {"shot", "setup", "steps"}:
        raise ValueError("A shot file accepts shot, setup, and steps")
    return submit(client, {**shot, "action": "studio", "session_id": ident(session),
                           "operation": operation, "take": ident(take_id)})


def fetch(client, jid, workspace):
    jid = ident(jid)
    route = "/v1/jobs/" + jid
    job = client.request("GET", route)
    req = job["request"]
    if job["status"] != "succeeded" or (req.get("action"), req.get("operation")) != ("studio", "record"):
        raise ValueError("Choose a completed studio recording")
    items = job["artifacts"]
    if len(items) != len(ARTIFACTS) or {a["name"] for a in items} != ARTIFACTS:
        raise ValueError("Incomplete or unknown recording artifact set")
    folder = Path(workspace).resolve()/"shots"/ident(req["shot"])/(ident(req["take"]) + "-" + jid)
    folder.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for item in items:
        path = folder/item["name"]
        if not path.exists():
            part = folder/(path.name + "." + uuid.uuid4().hex + ".part")
            try:
                client.request("GET", route + "/artifacts/" + item["name"], output=part)
                if part.stat().st_size != item["bytes"] or digest(part) != item["sha256"]:
                    raise ValueError("Incomplete download or wrong checksum for " + path.name)
                os.replace(part, path)
            finally:
                part.unlink(missing_ok=True)
        if path.is_symlink() or path.stat().st_size != item["bytes"] or digest(path) != item["sha256"]:
            raise ValueError("Local copy differs: " + str(path) + ". Preserve it and select another workspace.")
        hashes[path.name] = item["sha256"]
    receipt = {"job_id": jid, "sha256": hashes}
    temp = folder/("receipt." + uuid.uuid4().hex + ".tmp")
    temp.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    os.replace(temp, folder/"receipt.json")
    confirmed = client.request("POST", "/v1/studio/" + jid + "/receipt", {"sha256": hashes})
    return {"folder": str(folder), "manifest": str(folder/"shot.json"), "received": confirmed["received"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", help="Build connection profile")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    op = sub.add_parser("open")
    op.add_argument("--project", required=True)
    op.add_argument("--build", required=True)
    op.add_argument("--device", help="An existing managed idle device ID")
    op.add_argument("--fixture", help="JSON containing app arguments and environment")
    for name in ("rehearse", "record"):
        op = sub.add_parser(name)
        for arg in ("session", "shot", "take"):
            op.add_argument("--"+arg, required=True)
    op = sub.add_parser("fetch")
    op.add_argument("--job", required=True)
    op.add_argument("--workspace", required=True)
    sub.add_parser("close").add_argument("--session", required=True)
    op = sub.add_parser("render")
    op.add_argument("--edit", required=True)
    op.add_argument("--layout", required=True, choices=["portrait", "landscape"])
    op.add_argument("--out", required=True)
    op.add_argument("--browser-executable", help="Optional installed Chrome executable")
    args = p.parse_args()
    if args.command == "render":
        from edit import render
        return render(args.edit, args.layout, args.out, args.browser_executable)
    client = Client(profile(args.config))
    if args.command == "doctor":
        return {"worker": client.request("GET", "/v1/studio"), "node": shutil.which("node"),
                "npm": shutil.which("npm"), "python": sys.version.split()[0]}
    if args.command == "open":
        fixture = read(args.fixture) if args.fixture else {}
        if not isinstance(fixture, dict) or set(fixture) - {"arguments", "environment"}:
            raise ValueError("Use arguments and environment for this app's fixture")
        req = dict(action="session", operation="open", project_id=ident(args.project),
                   build_job_id=ident(args.build), label="product studio", ui=False, **fixture)
        if args.device:
            req["simulator_id"] = args.device
        return submit(client, req)
    if args.command in {"rehearse", "record"}:
        return take(client, args.session, args.shot, args.take, args.command)
    if args.command == "fetch":
        return fetch(client, args.job, args.workspace)
    return submit(client, {"action": "session", "operation": "close", "session_id": ident(args.session)})


if __name__ == "__main__":
    try:
        print(json.dumps(main(), ensure_ascii=False, indent=2))
    except (KeyError, ValueError, OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
