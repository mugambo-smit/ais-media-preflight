import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from media_preflight.cli import main, fps_value, parser, audit
from contextlib import redirect_stdout
from io import StringIO


class ParsingTests(unittest.TestCase):
    def test_rational_fps(self):
        self.assertAlmostEqual(fps_value("30000/1001"), 29.97002997)
        self.assertIsNone(fps_value("0/0"))
        self.assertIsNone(fps_value("N/A"))

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as d:
            args = parser().parse_args([str(Path(d) / "missing.mp4")])
            self.assertEqual(audit(args.files[0], args)["verdict"], "INCOMPLETE")

    def test_video_duration_unknown_does_not_pass(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "file.mp4"
            f.touch()
            args = parser().parse_args([str(f), "--duration", "30"])
            p = {"streams": [{"codec_type": "video", "width": 1080, "height": 1920,
                              "avg_frame_rate": "30/1"}], "format": {"duration": "30"}}
            with patch("media_preflight.cli.probe", return_value=p):
                self.assertEqual(audit(f, args)["verdict"], "INCOMPLETE")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools not installed")
class IntegrationTests(unittest.TestCase):
    def create(self, path, audio):
        args = ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1",
                "-f", "lavfi", "-i", "color=c=black:s=64x96:r=24:d=1",
                "-f", "lavfi", "-i", audio, "-t", "1",
                "-c:v", "mpeg4", "-c:a", "pcm_s16le", str(path)]
        subprocess.run(args, check=True, timeout=20)

    def run_audit(self, f, *flags):
        out = StringIO()
        with redirect_stdout(out):
            code = main([str(f), "--json", "--width", "64", "--height", "96",
                         "--duration", "1", "--require-stereo", *flags])
        return code, json.loads(out.getvalue())["reports"][0]

    def test_real_decode_two_different_channels(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "stereo.mov"
            self.create(f, "aevalsrc=0.15*sin(2*PI*440*t)|0.10*sin(2*PI*733*t):s=48000:d=1")
            code, r = self.run_audit(f)
            self.assertEqual(r["audio"]["measurement"]["stereo_class"], "channels_differ")
            self.assertEqual(code, 0)
            self.assertEqual(r["verdict"], "PASS")

    def test_real_decode_dual_mono_fails(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "dual.mov"
            self.create(f, "aevalsrc=0.15*sin(2*PI*440*t)|0.15*sin(2*PI*440*t):s=48000:d=1")
            code, r = self.run_audit(f)
            self.assertEqual(r["verdict"], "FAIL")
            self.assertEqual(r["audio"]["measurement"]["stereo_class"], "identical_channels")
            self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
