"""Signal-level checks; these are not a substitute for listening."""
from __future__ import annotations

import array
import math
import sys
from typing import Any


def dbfs(value: float) -> float | None:
    return round(20.0 * math.log10(value), 2) if value > 0 else None


def analyze_pcm(data: bytes, channels: int, sample_rate: int) -> dict[str, Any]:
    """Analyze signed little-endian 16-bit PCM from one or two original channels."""
    if channels not in (1, 2):
        raise ValueError("Only mono and stereo are supported without downmixing.")
    if sample_rate <= 0 or len(data) % (2 * channels):
        raise ValueError("Invalid PCM sample format or incomplete frame.")
    samples = array.array("h")
    samples.frombytes(data)
    if sys.byteorder != "little":
        samples.byteswap()
    frames = len(samples) // channels
    if not frames:
        raise ValueError("No audio frames were decoded.")
    sums = [0.0] * channels
    squares = [0.0] * channels
    peaks = [0] * channels
    near_clip = [0] * channels
    cross = 0.0
    unequal = 0
    for i in range(0, len(samples), channels):
        for c in range(channels):
            sample = samples[i + c]
            sums[c] += sample
            squares[c] += sample * sample
            peaks[c] = max(peaks[c], abs(sample))
            near_clip[c] += abs(sample) >= 32400
        if channels == 2:
            l, r = samples[i], samples[i + 1]
            cross += l * r
            unequal += l != r
    rms = [dbfs(math.sqrt(s / frames) / 32768.0) for s in squares]
    peak = [dbfs(p / 32768.0) for p in peaks]
    result: dict[str, Any] = {
        "channels": channels,
        "sample_rate_hz": sample_rate,
        "decoded_seconds": round(frames / sample_rate, 4),
        "sample_peak_dbfs": peak,
        "rms_dbfs": rms,
        "near_full_scale_samples": near_clip,
        "silent_channels": [i + 1 for i, v in enumerate(rms) if v is None or v < -55.0],
    }
    if channels == 2:
        vx = max(0.0, squares[0] - sums[0] ** 2 / frames)
        vy = max(0.0, squares[1] - sums[1] ** 2 / frames)
        denom = math.sqrt(vx * vy)
        corr = (cross - sums[0] * sums[1] / frames) / denom if denom > 0 else None
        corr = min(1.0, max(-1.0, corr)) if corr is not None else None
        result.update(
            correlation=round(corr, 6) if corr is not None else None,
            unequal_sample_fraction=round(unequal / frames, 6),
            channel_imbalance_db=round(abs(rms[0] - rms[1]), 2) if None not in rms else None,
            stereo_class=(
                "silent_or_constant_channel" if corr is None else
                "identical_channels" if unequal == 0 else
                "strongly_correlated" if corr >= .99 else
                "strongly_anticorrelated" if corr <= -.99 else
                "channels_differ"
            ),
        )
    return result
