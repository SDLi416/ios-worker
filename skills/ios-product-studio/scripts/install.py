"""Install the camera director on a client without copying private connection files."""
import argparse
import json
import datetime
from pathlib import Path
import shutil
import tempfile
import uuid


def install(target):
    src = Path(__file__).resolve().parents[1]
    target = Path(target).expanduser().absolute()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target == src:
        return str(target)
    if target.is_symlink() or src in target.resolve().parents or target.resolve() in src.parents:
        raise ValueError("Choose an independent skill destination")
    paths = [Path("SKILL.md"), Path("agents/openai.yaml"), Path("references"), Path("scripts"), Path("assets")]
    if (src/"LICENSE").is_file():
        paths.append(Path("LICENSE"))
    if target.exists() and not (target/".studio-installed").is_file():
        raise ValueError("Destination already exists. Preserve it or choose another --destination.")
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".studio-install-") as stage:
        new = Path(stage)/"ios-product-studio"
        new.mkdir()
        for item in paths:
            source = src/item
            if source.is_dir():
                shutil.copytree(source, new/item, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules", ".DS_Store"))
            else:
                (new/item).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, new/item)
        (new/".studio-installed").write_text("ios-product-studio\n")
        backup = None
        if target.exists():
            # Keep old copies outside the agent's skill discovery directory.
            backups = target.parent.parent/"skill-backups"
            backups.mkdir(exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d")
            backup = backups/(target.name+"-"+stamp+"-"+uuid.uuid4().hex[:8])
            target.rename(backup)
        try:
            new.rename(target)
        except OSError:
            if backup:
                backup.rename(target)
            raise
    return str(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", default=str(Path.home()/".agents/skills/ios-product-studio"))
    print(json.dumps({"installed": install(parser.parse_args().destination)}, ensure_ascii=False))
