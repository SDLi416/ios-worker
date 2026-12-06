"""Install the pinned Maestro CLI and Temurin JDK on the Worker's external SSD."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"server"))
from worker import atomic_json, storage_guard, within

MAESTRO = "2.13.0"
MAESTRO_HASH = "ccc536679ed35e3a84b7e9e5c364f2371204c291fb331fec8c00e3e496dda5ff"
JDK_TAG = "jdk-21.0.13.1+2"
JDK_HASHES = {"aarch64": "48067f2b7c958ed104a9d8a5749be7d25220b0a356b4d2d1bcfaab3e16ad0b14",
              "x64": "1b5eff1741bb83d32e2e19aade71452bb42e40f047c01d3e178d438304c9a26d"}


def download(url, target, expected):
    subprocess.run(["/usr/bin/curl", "-fsSL", "--retry", "2", "--connect-timeout", "20", url, "-o", str(target)], check=True)
    with target.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError("Downloaded tool failed its pinned SHA-256 check")


def prepare(root):
    cfg = json.loads((root/"Service/config/config.json").read_text())
    storage_guard(cfg)
    if Path(cfg["root"]).resolve() != root:
        raise ValueError("Configuration points to a different Worker root")
    arch = {"arm64": "aarch64", "x86_64": "x64"}.get(platform.machine())
    if platform.system() != "Darwin" or not arch:
        raise ValueError("Prepare the studio on an Apple Silicon or Intel Mac")
    missing = [k for k in ("ffprobe", "ffmpeg") if not shutil.which(k, path="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")]
    if missing:
        raise ValueError("Install these Mac tools in the Worker search path: " + ", ".join(missing))
    base = within(root, root/"Service/automation/studio", must_exist=False)
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = base/"versions.json"
    pin = {"maestro": MAESTRO, "maestro_sha256": MAESTRO_HASH, "temurin": JDK_TAG, "jdk_sha256": JDK_HASHES[arch]}
    if marker.is_file() and json.loads(marker.read_text()) == pin and all(os.access(base/n, os.X_OK) for n in ("maestro/bin/maestro","jdk/Contents/Home/bin/java")):
        return pin
    if any((base/n).exists() for n in ("jdk", "maestro")):
        raise ValueError("Existing tool directories have no matching receipt. Preserve them before installing.")
    with tempfile.TemporaryDirectory(dir=base, prefix="install-") as location:
        stage = Path(location)
        download("https://github.com/mobile-dev-inc/Maestro/releases/download/cli-"+MAESTRO+"/maestro.zip",
                 stage/"maestro.zip", MAESTRO_HASH)
        name = "OpenJDK21U-jdk_"+arch+"_mac_hotspot_21.0.13.1_2.tar.gz"
        download("https://github.com/adoptium/temurin21-binaries/releases/download/"+quote(JDK_TAG, safe="")+"/"+name,
                 stage/"jdk.tar.gz", JDK_HASHES[arch])
        subprocess.run(["/usr/bin/unzip", "-q", str(stage/"maestro.zip"), "-d", str(stage)], check=True)
        (stage/"jdk").mkdir()
        subprocess.run(["/usr/bin/tar", "-xf", str(stage/"jdk.tar.gz"), "-C", str(stage/"jdk"), "--strip-components", "1"], check=True)
        if not all(os.access(stage/n, os.X_OK) for n in ("maestro/bin/maestro","jdk/Contents/Home/bin/java")):
            raise ValueError("Unexpected upstream tool layout")
        (stage/"maestro").rename(base/"maestro")
        try:
            (stage/"jdk").rename(base/"jdk")
            atomic_json(marker, pin)
        except BaseException:
            if (base/"jdk").exists():
                (base/"jdk").rename(stage/"jdk")
            (base/"maestro").rename(stage/"maestro")
            raise
    return pin


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    print(json.dumps(prepare(Path(parser.parse_args().root).expanduser().resolve()), indent=2))
