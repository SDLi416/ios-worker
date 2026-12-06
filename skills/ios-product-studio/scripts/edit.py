"""Render verified source clips locally. All generated files use the editing volume."""
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

TEMPLATE = Path(__file__).resolve().parents[1]/"assets/remotion"
FPS = 30


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            digest.update(block)
    return digest.hexdigest()


def local_asset(source, destination):
    try:
        os.link(source, destination)
    except OSError:
        shutil.copyfile(source, destination)


def build_props(edit, assets):
    spec = read(edit)
    title, shots, accent = spec.get("title", ""), spec.get("shots"), spec.get("accent", "#66e2c0")
    if not isinstance(title, str) or len(title) > 100 or not isinstance(shots, list) or not 1 <= len(shots) <= 100:
        raise ValueError("Edit requires a title up to 100 characters and 1–100 shots")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
        raise ValueError("Accent must be a six-digit hex color")
    clips, copied = [], {}
    for item in shots:
        manifest = (edit.parent/item["manifest"]).resolve(strict=True)
        meta = read(manifest)
        receipt = read(manifest.with_name("receipt.json"))["sha256"]
        if file_hash(manifest) != receipt.get("shot.json") or meta.get("operation") != "record":
            raise ValueError("Use a verified recording manifest from fetch")
        source_video = manifest.with_name("footage.mp4")
        if source_video not in copied:
            if file_hash(source_video) != receipt.get("footage.mp4"):
                raise ValueError("Footage checksum differs from the download receipt")
            copied[source_video] = f"shot-{len(copied)+1}.mp4"
            local_asset(source_video, assets/copied[source_video])
        media = meta["video"]
        start = float(item.get("in", 0))
        end = float(item.get("out", media["seconds"]))
        if not 0 <= start < end <= media["seconds"] or math.floor((end-start)*FPS) < 1:
            raise ValueError("Trim points must cover at least one frame inside the source video")
        caption = item.get("caption", "")
        if not isinstance(caption, str) or len(caption) > 140:
            raise ValueError("Use a short shot caption (up to 140 characters)")
        clips.append(dict(file=copied[source_video], trim=math.floor(start*FPS), frames=math.floor((end-start)*FPS),
                          caption=caption, width=media["width"], height=media["height"]))
    voice = None
    if spec.get("voiceover"):
        source = (edit.parent/spec["voiceover"]).resolve(strict=True)
        if source.suffix.lower() not in {".mp3", ".wav", ".m4a", ".aac"}:
            raise ValueError("Voiceover must be a local MP3, WAV, M4A or AAC file")
        voice = "voice"+source.suffix.lower()
        local_asset(source, assets/voice)
    return dict(title=title, accent=accent, clips=clips, voiceover=voice)


@contextmanager
def install_lock(path):
    # OS-held lock releases automatically if a director process exits.
    with path.open("a+b") as stream:
        if not path.stat().st_size:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            until = time.monotonic() + 600
            while True:
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() > until:
                        raise TimeoutError("Another renderer is still installing dependencies")
                    time.sleep(1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def render(edit_path, layout, output, browser=None):
    edit = Path(edit_path).resolve(strict=True)
    dest = Path(output).resolve()
    if dest.suffix.lower() != ".mp4" or dest.exists():
        raise ValueError("Select a new .mp4 output path")
    node = shutil.which("node")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not node or not npm or int(subprocess.check_output([node, "-p", "process.versions.node.split('.')[0]"], text=True)) < 22:
        raise ValueError("Install Node.js 22 or later with npm on the editing computer")
    cache = edit.parent/".studio-render"
    version = hashlib.sha256(b"".join((TEMPLATE/k).read_bytes() for k in ("package-lock.json", "package.json", "index.jsx"))).hexdigest()[:16]
    project = cache/version
    project.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, CI="1", npm_config_cache=str(cache/"npm"), XDG_CACHE_HOME=str(cache/"cache"))
    with tempfile.TemporaryDirectory(dir=cache, prefix="render-") as scratch:
        tmp = Path(scratch)
        assets = tmp/"media"
        assets.mkdir()
        props = build_props(edit, assets)
        settings = tmp/"props.json"
        settings.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
        env.update(TMPDIR=str(tmp)+os.sep, TEMP=str(tmp), TMP=str(tmp))
        with install_lock(project/".install.lock"):
            if not (project/".ready").is_file():
                for name in ("index.jsx", "package.json", "package-lock.json"):
                    shutil.copyfile(TEMPLATE/name, project/name)
                subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=project, env=env, stdout=sys.stderr, check=True)
                (project/".ready").touch()
        pkg = project/"node_modules/@remotion/cli"
        entry = pkg/read(pkg/"package.json")["bin"]["remotion"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        partial = dest.with_name("." + dest.stem + "-" + uuid.uuid4().hex + ".mp4")
        args = [node, str(entry), "render", "index.jsx", layout.title(), str(partial), "--props="+str(settings),
                "--public-dir="+str(assets), "--codec=h264", "--pixel-format=yuv420p", "--concurrency=2", "--log=warn"]
        if browser:
            args.append("--browser-executable="+str(Path(browser).resolve(strict=True)))
        try:
            subprocess.run(args, cwd=project, env=env, stdout=sys.stderr, check=True)
            if dest.exists():
                raise ValueError("Another render has already created this output")
            os.replace(partial, dest)
        finally:
            partial.unlink(missing_ok=True)
    return {"output": str(dest), "layout": layout, "fps": FPS, "frames": sum(c["frames"] for c in props["clips"]),
            "bytes": dest.stat().st_size, "sha256": file_hash(dest)}
