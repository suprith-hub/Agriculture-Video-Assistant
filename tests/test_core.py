"""Unit tests for the pure-logic parts (no TensorFlow / OpenAI / hardware needed).

Run:  python -m unittest discover -s tests -v
"""

import tempfile
import unittest
from pathlib import Path

from agri_assistant import rag, sensors
from agri_assistant.config import Settings


def modbus_crc(data: bytes) -> int:
    """Same algorithm as modbusCrc() in hardware/sensor_node/sensor_node.ino."""
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


class ModbusTests(unittest.TestCase):
    def test_known_npk_request_crc(self):
        # The widely published NPK request frame 01 03 00 1E 00 03 ends in 65 CD.
        crc = modbus_crc(bytes([0x01, 0x03, 0x00, 0x1E, 0x00, 0x03]))
        self.assertEqual((crc & 0xFF, crc >> 8), (0x65, 0xCD))


class SensorTests(unittest.TestCase):
    def test_parse_feed_and_flags(self):
        feed = {"created_at": "2030-01-01T10:00:00Z", "field1": "22", "field2": "41.5", "field3": "10", "field4": "30", "field5": "150"}
        r = sensors.parse_feed(feed, Settings())
        self.assertEqual((r.moisture_pct, r.temperature_c, r.nitrogen), (22.0, 41.5, 10.0))
        flags = r.flags()
        self.assertIn("soil is dry", flags)
        self.assertIn("soil is hot", flags)
        self.assertIn("low nitrogen", flags)
        self.assertNotIn("low potassium", flags)
        self.assertIn("Observations", r.describe())

    def test_missing_fields_are_none(self):
        r = sensors.parse_feed({"field1": "50", "field3": None}, Settings())
        self.assertIsNone(r.nitrogen)
        self.assertEqual(r.flags(), [])
        self.assertIn("n/a", r.summary())

    def test_unconfigured_returns_none(self):
        s = Settings()
        s.thingspeak_channel = ""
        self.assertIsNone(sensors.fetch_latest(s))


class RagMatchingTests(unittest.TestCase):
    def test_find_documents(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("Rice.pdf", "Apple_Black_rot.pdf", "apple_scab.pdf", "notes.txt"):
                (Path(d) / name).write_text("x")
            self.assertEqual([p.name for p in rag.find_documents("rice_plant_lacks_nutrients/Nitrogen(N)", Path(d))], ["Rice.pdf"])
            self.assertEqual([p.name for p in rag.find_documents("Apple___Black_rot", Path(d))], ["Apple_Black_rot.pdf"])
            self.assertEqual(rag.find_documents("tomato_blight", Path(d)), [])
            self.assertEqual(rag.find_documents("rice", Path(d) / "missing"), [])


class VideoTests(unittest.TestCase):
    def test_select_sharpest_keeps_order(self):
        try:
            import numpy as np
            from agri_assistant import video
        except ImportError:
            self.skipTest("numpy/opencv not installed")
        rng = np.random.default_rng(0)
        blurry = np.full((64, 64, 3), 120, dtype=np.uint8)
        sharp = rng.integers(0, 255, (64, 64, 3), dtype=np.uint8)
        frames = [blurry, sharp, blurry.copy(), sharp.copy()]
        kept = video.select_sharpest(frames, 2)
        self.assertEqual(len(kept), 2)
        self.assertTrue(all(video.sharpness(f) > 100 for f in kept))


if __name__ == "__main__":
    unittest.main()
