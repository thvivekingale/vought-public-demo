import importlib.util
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "transcribe_local_media.py"
spec = importlib.util.spec_from_file_location("local_transcription", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(module)


class LocalTranscriptionToolTests(unittest.TestCase):
    def test_timestamp_formats(self):
        self.assertEqual(module.timestamp(61.234), "00:01:01.234")
        self.assertEqual(module.timestamp(61.234, srt=True), "00:01:01,234")

    def test_write_vtt_and_srt(self):
        segments = [
            SimpleNamespace(start=0.25, end=1.5, text=" Hello   local world "),
            SimpleNamespace(start=2, end=3, text="Second segment"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "lesson.transcript"
            vtt, srt = module.write_captions(segments, output, "both")
            self.assertIn("WEBVTT", vtt.read_text(encoding="utf-8"))
            self.assertIn("00:00:00.250 --> 00:00:01.500", vtt.read_text(encoding="utf-8"))
            self.assertIn("00:00:00,250 --> 00:00:01,500", srt.read_text(encoding="utf-8"))
            self.assertIn("Hello local world", vtt.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
