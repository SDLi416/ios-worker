import json
import unittest
import test_safety
from studio import flow_text, media_details, motion_samples, validate
from worker import Problem, atomic_json, tree_fingerprint


class StudioTests(unittest.TestCase):
    setUp = test_safety.SafetyTests.setUp
    tearDown = test_safety.SafetyTests.tearDown

    def request(self):
        return dict(action="studio", operation="record", session_id="owned", shot="counter",
                    take="one", setup=[{"assertVisible": {"id": "increment"}}],
                    steps=[{"tapOn": {"id": "increment"}}, {"assertVisible": "Count: 1"}])

    def test_runnable_subset_and_session_bound_retry(self):
        req = self.request()
        for step in [{"runScript": "path"}, {"launchApp": "another.app"}, {"inputText": "${COUNTER}"},
                     {"tapOn": {"point": "50%,50%"}}, {"startRecording": "../other"}, {"swipe": {"direction": []}}]:
            with self.subTest(step=step), self.assertRaises(Problem):
                validate(dict(req, steps=[step]))
        with self.assertRaises(Problem):
            self.worker.submit(req)
        self.worker.state["sessions"]["owned"] = {"id": "owned", "status": "active"}
        j = self.worker.submit(req)
        self.assertEqual(j["id"], self.worker.submit(req)["id"])
        with self.assertRaises(Problem):
            self.worker.submit(dict(req, steps=["scroll"]))
        steps = json.loads(flow_text("demo.app", req).split("---\n")[1])
        self.assertEqual(steps, req["setup"] + [{"startRecording": "take"}] + req["steps"] + ["stopRecording"])

    def test_receipt_releases_only_this_take_after_all_digests(self):
        req = self.request()
        self.worker.state["jobs"]["one"] = {"id": "one", "request": req, "status": "succeeded", "artifacts": [{"name": "footage.mp4", "sha256": "digest"}]}
        result = self.worker.managed_dir("results", "one")
        marker = result/".keep"
        atomic_json(marker, {"studio_job": "one"})
        with self.assertRaises(Problem):
            self.worker.studio.acknowledge("one", {})
        self.assertTrue(tree_fingerprint(result)["protected"])
        self.assertTrue(self.worker.studio.acknowledge("one", {"footage.mp4": "digest"})["received"])
        self.assertFalse(marker.exists())
        atomic_json(marker, {"operator": True})
        self.worker.studio.acknowledge("one", {"footage.mp4": "digest"})
        self.assertTrue(marker.exists())
        marker.write_text("Operator hold")
        self.worker.studio.acknowledge("one", {"footage.mp4": "digest"})
        self.assertEqual(marker.read_text(), "Operator hold")

    def test_one_frame_and_static_content_do_not_pass(self):
        stream = dict(codec_type="video", codec_name="h264", nb_read_frames="1", duration="3", width=100, height=200)
        with self.assertRaises(Problem):
            media_details({"streams": [stream]})
        path = self.root/"samples.gray"
        frame = bytes(48*64)
        path.write_bytes(frame*6)
        with self.assertRaises(Problem):
            motion_samples(path)
        path.write_bytes(frame + bytes([42]) * len(frame))
        self.assertEqual(motion_samples(path), 2)
