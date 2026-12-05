import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from batch import run_batch
from detector import Detection
from nutrition import calculate_nutrition
from scene import analyze_scene
from storage import SceneStore


class ExampleDetector:
    def predict(self, image):
        return [
            Detection(0, 0.9, (1, 1, 12, 12)),
            Detection(0, 0.8, (14, 1, 25, 12)),
        ]


class CoreTest(unittest.TestCase):
    def test_batch_and_saved_history_use_the_same_detections(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            photo = root / "photo.JPG"
            Image.new("RGB", (30, 20), "white").save(photo)
            detector = ExampleDetector()
            scene = analyze_scene(photo, detector)
            result_file = root / "predictions.json"
            self.assertEqual(run_batch(root, result_file, detector), 1)
            prediction, = json.loads(result_file.read_text(encoding="utf-8"))
            self.assertEqual(prediction["counts"], scene["result"]["counts"])
            self.assertEqual(prediction["detections"], scene["result"]["detections"])

            scene["result"]["nutrition"] = calculate_nutrition({"apple": 240, "banana": None})
            store = SceneStore(root / "history")
            scene_id = store.save(scene)
            reopened = SceneStore(root / "history")
            _, record = reopened.get(scene_id)
            self.assertEqual(record["nutrition"]["total"]["kcal"], 124.8)
            self.assertEqual(record["detections"], prediction["detections"])
            exported = Path(reopened.export(scene_id)).read_text(encoding="utf-8")
            self.assertEqual(json.loads(exported), record)

    def test_nutrition_rejects_negative_mass_and_skips_empty_fields(self):
        self.assertIsNone(calculate_nutrition({"apple": None}))
        with self.assertRaises(ValueError):
            calculate_nutrition({"apple": -1})


if __name__ == "__main__":
    unittest.main()
