import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT/"skills/ios-product-studio/scripts"
sys.path.insert(0, str(SCRIPTS))
from studio import fetch
from edit import build_props


class FixtureClient:
    def __init__(self):
        self.files = {"footage.mp4": b"test footage", "flow.yaml": b"flow",
                      "shot.json": json.dumps({"operation": "record", "video": {"width": 10, "height": 20, "seconds": 2}}).encode()}
        self.hashes = {k: hashlib.sha256(v).hexdigest() for k,v in self.files.items()}
        self.receipts = []
        self.downloads = 0
        self.corrupt = False

    def request(self, method, route, data=None, output=None):
        if output:
            self.downloads += 1
            value = self.files[route.rsplit("/",1)[-1]]
            Path(output).write_bytes(value+b"wrong" if self.corrupt else value)
            return {}
        if method == "POST":
            self.receipts.append(data)
            return {"received": data.get("sha256") == self.hashes}
        return {"request": {"action":"studio","operation":"record","shot":"opening","take":"one"}, "status":"succeeded",
                "artifacts":[{"name":k,"bytes":len(v),"sha256":self.hashes[k]} for k,v in self.files.items()]}


class StudioClientTests(unittest.TestCase):
    def test_portable_tls_transport_stays_in_sync(self):
        self.assertEqual((SCRIPTS/"transport.py").read_bytes(), (ROOT/"skills/ios-worker/scripts/transport.py").read_bytes())

    def test_interrupted_fetch_retries_and_render_requires_verified_source(self):
        with tempfile.TemporaryDirectory(prefix="studio with spaces ") as folder:
            root = Path(folder)
            client = FixtureClient()
            client.corrupt = True
            with self.assertRaises(ValueError):
                fetch(client,"job",root)
            self.assertFalse(client.receipts)
            client.corrupt = False
            result = fetch(client,"job",root)
            count = client.downloads
            fetch(client,"job",root)
            self.assertEqual(count, client.downloads)
            self.assertEqual(client.receipts[-1], {"sha256":client.hashes})
            edit = root/"edit.json"
            edit.write_text(json.dumps({"title":"Demo","shots":[{"manifest":result["manifest"],"in":0.5,"out":1.5}]}))
            assets = root/"assets"
            assets.mkdir()
            self.assertEqual(build_props(edit,assets)["clips"][0]["frames"], 30)
            Path(result["folder"],"footage.mp4").write_bytes(b"different")
            with self.assertRaisesRegex(ValueError, "checksum"):
                build_props(edit,assets)
