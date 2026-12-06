"""Build a small synthetic clip and verify a full director render on a Windows runner."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import struct
import zlib
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT/"skills/ios-product-studio"
sys.path.insert(0, str(SKILL/"scripts"))
from edit import file_hash


def png_frame(index):
    def chunk(kind, data):
        return struct.pack(">I",len(data)) + kind + data + struct.pack(">I",zlib.crc32(kind+data))
    row = bytes([8+index*10, 70, 180-index*6])*64
    return (bytes.fromhex("89504e470d0a1a0a")
            + chunk(b"IHDR",struct.pack(">IIBBBBB",64,128,8,2,0,0,0))
            + chunk(b"IDAT",zlib.compress((b"\0"+row)*128)) + chunk(b"IEND",b""))


def check():
    with tempfile.TemporaryDirectory(prefix="studio render with spaces ") as directory:
        base = Path(directory)
        # Use the pinned compositor's own FFmpeg and FFprobe on the hosted runner.
        tools = base/"tools"
        tools.mkdir()
        for name in ("package.json", "package-lock.json"):
            shutil.copyfile(SKILL/"assets/remotion"/name, tools/name)
        subprocess.run([shutil.which("npm.cmd" if os.name == "nt" else "npm"), "ci", "--no-audit", "--no-fund"], cwd=tools, check=True)
        suffix = ".exe" if os.name == "nt" else ""
        binaries = next((tools/"node_modules/@remotion").glob("compositor-*/ffmpeg"+suffix)).parent
        movie = base/"footage.mp4"
        pixels = b"".join(png_frame(n) for n in range(18))
        subprocess.run([str(binaries/("ffmpeg"+suffix)), "-v", "error", "-f", "image2pipe", "-vcodec", "png", "-framerate", "12", "-i", "pipe:0", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(movie)],
                       input=pixels, cwd=binaries, check=True)
        manifest = base/"shot.json"
        manifest.write_text(json.dumps({"operation":"record","video":{"width":64,"height":128,"seconds":1.5}}))
        (base/"receipt.json").write_text(json.dumps({"sha256":{"shot.json":file_hash(manifest),"footage.mp4":file_hash(movie)}}))
        edit = base/"edit.json"
        edit.write_text(json.dumps({"title":"Counter Demo","shots":[{"manifest":"shot.json","caption":"Count up","out":0.8}]}))
        candidates = [Path(os.environ.get(key, "."))/"Google/Chrome/Application/chrome.exe" for key in ("ProgramFiles", "ProgramFiles(x86)")]
        browser = next((str(p) for p in candidates if p.is_file()), None)
        if sys.platform == "darwin":
            chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
            browser = str(chrome) if chrome.is_file() else None
        output = base/"wide.mp4"
        installed = base/"agent skills/ios-product-studio"
        subprocess.run([sys.executable, "-B", str(SKILL/"scripts/install.py"), "--destination", str(installed)], check=True)
        command = [sys.executable, "-B", str(installed/"scripts/studio.py"), "render", "--edit", str(edit),
                   "--layout", "landscape", "--out", str(output)]
        if browser:
            command.extend(["--browser-executable", browser])
        result = json.loads(subprocess.check_output(command))
        assert result["sha256"] == file_hash(output) and result["frames"] == 24
        command = [str(binaries/("ffprobe"+suffix)), "-v", "error", "-select_streams", "v:0", "-count_frames",
                   "-show_entries", "stream=width,height,codec_name,nb_read_frames", "-of", "json", str(output)]
        video = json.loads(subprocess.check_output(command, cwd=binaries))["streams"][0]
        assert (video["width"], video["height"], video["codec_name"], int(video["nb_read_frames"])) == (1920,1080,"h264",24), video
        print("Encoded and decoded 24 H.264 frames at 1920x1080")


if __name__ == "__main__":
    check()
