import math
import struct
import unittest

from media_preflight.audio import analyze_pcm


def tone(i, rate=48000, freq=440):
    return int(10000 * math.sin(2 * math.pi * freq * i / rate))


def pcm(rows):
    return b"".join(struct.pack("<" + "h" * len(row), *row) for row in rows)


class AudioTests(unittest.TestCase):
    def test_identical_stereo(self):
        r = analyze_pcm(pcm([(tone(i), tone(i)) for i in range(4800)]), 2, 48000)
        self.assertEqual(r["stereo_class"], "identical_channels")
        self.assertEqual(r["correlation"], 1.)
        self.assertEqual(r["unequal_sample_fraction"], 0.)

    def test_independent_channels(self):
        r = analyze_pcm(pcm([(tone(i), tone(i, freq=757)) for i in range(4800)]), 2, 48000)
        self.assertEqual(r["stereo_class"], "channels_differ")
        self.assertLess(abs(r["correlation"]), .2)

    def test_inverted_mono(self):
        r = analyze_pcm(pcm([(tone(i), -tone(i)) for i in range(4800)]), 2, 48000)
        self.assertEqual(r["stereo_class"], "strongly_anticorrelated")

    def test_silent_channel(self):
        r = analyze_pcm(pcm([(tone(i), 0) for i in range(4800)]), 2, 48000)
        self.assertEqual(r["silent_channels"], [2])
        self.assertIsNone(r["rms_dbfs"][1])

    def test_scaled_mono(self):
        r = analyze_pcm(pcm([(tone(i), tone(i)//4) for i in range(4800)]), 2, 48000)
        self.assertEqual(r["stereo_class"], "strongly_correlated")
        self.assertGreater(r["channel_imbalance_db"], 11.)

    def test_mono(self):
        r = analyze_pcm(pcm([(tone(i),) for i in range(4800)]), 1, 48000)
        self.assertNotIn("stereo_class", r)
        self.assertEqual(r["silent_channels"], [])

    def test_near_clip(self):
        r = analyze_pcm(pcm([(32767,), (-32768,), (0,)]), 1, 48000)
        self.assertEqual(r["near_full_scale_samples"], [2])
        self.assertEqual(r["sample_peak_dbfs"], [0.0])

    def test_invalid_input(self):
        for data, ch in [(b"", 2), (b"x", 1), (b"\x00\x00", 3)]:
            with self.assertRaises(ValueError):
                analyze_pcm(data, ch, 48000)


if __name__ == "__main__":
    unittest.main()
