"""Command-line media preflight, using installed FFmpeg tools."""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

from . import __version__
from .audio import analyze_pcm

PRESETS = {
    "generic": {},
    "vertical": {"width": 1080, "height": 1920},
    "reel30": {"width": 1080, "height": 1920, "duration": 30.0, "stereo": True},
    "reel30-4k": {"width": 2160, "height": 3840, "duration": 30.0, "stereo": True},
}


def positive(value: str) -> float:
    x = float(value)
    if not math.isfinite(x) or x <= 0:
        raise argparse.ArgumentTypeError("must be a finite positive number")
    return x


def integer(value: str) -> int:
    x = int(value)
    if x <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return x


def number(value: Any) -> float | None:
    try:
        n = float(value)
        return n if math.isfinite(n) and n >= 0 else None
    except (ValueError, TypeError):
        return None


def fps_value(value: Any) -> float | None:
    try:
        f = float(Fraction(str(value)))
        return f if math.isfinite(f) and f > 0 else None
    except (ValueError, ZeroDivisionError, TypeError, OverflowError):
        return None


def invoke(args: list[str], timeout: int) -> bytes:
    try:
        p = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    except FileNotFoundError as e:
        raise RuntimeError(f"Required external tool is missing: {args[0]}") from e
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f"{args[0]} timed out") from e
    if p.returncode:
        # Keep a short diagnostic only. Never expose the user's directory in reports.
        raise RuntimeError(f"{Path(args[0]).name} exited with code {p.returncode}")
    return p.stdout


def probe(path: Path, ffprobe: str, timeout: int) -> dict[str, Any]:
    data = invoke([ffprobe, "-v", "error", "-protocol_whitelist", "file,pipe", "-show_streams", "-show_format",
                   "-of", "json", str(path.resolve())], timeout)
    obj = json.loads(data)
    if not isinstance(obj, dict) or not isinstance(obj.get("streams"), list):
        raise ValueError("ffprobe returned no stream listing")
    return obj


def check_item(items: list[dict[str, str]], name: str, status: str, detail: str) -> None:
    items.append({"id": name, "status": status, "detail": detail})


def audit(path: Path, args: argparse.Namespace) -> dict[str, Any]:
    items: list[dict[str, str]] = []
    report: dict[str, Any] = {"file": path.name, "checks": items, "video": None, "audio": None}
    preset = PRESETS[args.preset]
    width = args.width or preset.get("width")
    height = args.height or preset.get("height")
    goal = args.duration or preset.get("duration")
    require_stereo = args.require_stereo or preset.get("stereo", False)
    if not path.is_file():
        check_item(items, "input", "error", "File does not exist or is not a regular file.")
    else:
        try:
            p = probe(path, args.ffprobe, args.timeout)
        except (RuntimeError, ValueError, UnicodeError) as e:
            check_item(items, "probe", "error", str(e))
        else:
            streams = p["streams"]
            video = next((s for s in streams if s.get("codec_type") == "video"
                          and not s.get("disposition", {}).get("attached_pic", 0)), None)
            sound = next((s for s in streams if s.get("codec_type") == "audio"), None)
            fallback = number(p.get("format", {}).get("duration"))
            vduration = number(video.get("duration")) if video else None
            if video:
                rate = fps_value(video.get("avg_frame_rate"))
                if rate is None:
                    rate = fps_value(video.get("r_frame_rate"))
                report["video"] = {"width": video.get("width"), "height": video.get("height"),
                                   "fps": rate, "codec": video.get("codec_name"),
                                   "duration_seconds": vduration,
                                   "container_duration_seconds": fallback}
                if width is not None or height is not None:
                    match = (width is None or video.get("width") == width) and (
                        height is None or video.get("height") == height)
                    check_item(items, "resolution", "pass" if match else "fail",
                               f"{video.get('width')}×{video.get('height')}; expected "
                               f"{width or 'any'}×{height or 'any'}.")
                if goal is not None:
                    if vduration is None:
                        check_item(items, "duration", "error", "Video duration unavailable; container duration is not a guaranteed substitute.")
                    else:
                        ok = abs(vduration - goal) <= args.duration_tolerance
                        check_item(items, "duration", "pass" if ok else "fail",
                                   f"{vduration:.3f}s; expected {goal:g}s ±{args.duration_tolerance:g}s.")
                if rate is None:
                    check_item(items, "frame_rate", "warning", "Could not determine frame rate.")
                if args.fps is not None:
                    if rate is None:
                        check_item(items, "expected_fps", "error", "Frame rate unknown.")
                    else:
                        check_item(items, "expected_fps", "pass" if abs(rate - args.fps) <= .05 else "fail",
                                   f"{rate:.5f} fps; expected {args.fps:g} ±0.05.")
            else:
                check_item(items, "video_stream", "fail", "No video stream found.")
            if sound is None:
                check_item(items, "audio_stream", "fail" if args.require_audio or require_stereo else "warning",
                           "No audio stream found.")
            else:
                channels = sound.get("channels")
                aduration = number(sound.get("duration"))
                report["audio"] = {"channels": channels, "codec": sound.get("codec_name"),
                                   "duration_seconds": aduration, "measurement": None}
                if channels not in (1, 2):
                    check_item(items, "channels", "fail" if require_stereo else "error",
                               "Only original mono/stereo can be measured. No forced downmix.")
                else:
                    if require_stereo and channels != 2:
                        check_item(items, "channels", "fail", "Stereo required but audio is mono.")
                    try:
                        # Decode bounded original-channel PCM. The first audio stream is audited.
                        requested = min(args.max_audio_seconds, aduration) if aduration else args.max_audio_seconds
                        raw = invoke([args.ffmpeg, "-nostdin", "-v", "error", "-threads", "1",
                                      "-protocol_whitelist", "file,pipe", "-i", str(path.resolve()), "-map", "0:a:0", "-vn",
                                      "-t", str(requested), "-ar", "48000", "-ac", str(channels),
                                      "-c:a", "pcm_s16le", "-f", "s16le", "-"], args.timeout)
                        metrics = analyze_pcm(raw, channels, 48000)
                        report["audio"]["measurement"] = metrics
                    except (RuntimeError, ValueError) as e:
                        check_item(items, "audio_decode", "error", str(e))
                    else:
                        measured = metrics["decoded_seconds"]
                        if aduration is None or aduration > args.max_audio_seconds + .05:
                            check_item(items, "audio_coverage", "error",
                                       f"Only first {measured:g}s measured; whole-file coverage unproven.")
                        elif measured + .15 < aduration:
                            check_item(items, "audio_coverage", "error",
                                       f"Decoded {measured:g}s of declared {aduration:g}s.")
                        if metrics["silent_channels"]:
                            check_item(items, "sound_presence", "fail", f"Silent/very quiet channel(s): {metrics['silent_channels']}.")
                        else:
                            check_item(items, "sound_presence", "pass", "All original audio channels contain measurable signal.")
                        if any(metrics["near_full_scale_samples"]):
                            check_item(items, "sample_peak", "warning",
                                       "Samples approach full scale; sample peaks are not a true-peak clipping analysis.")
                        if channels == 2:
                            cls = metrics["stereo_class"]
                            if cls != "channels_differ":
                                check_item(items, "stereo_difference", "fail" if require_stereo else "warning",
                                           f"{cls}; two channels do not establish an independent stereo recording.")
                            else:
                                check_item(items, "stereo_difference", "pass",
                                           "Left/right differ and are not almost perfectly correlated; provenance still unknown.")
                            imbalance = metrics["channel_imbalance_db"]
                            if imbalance is not None and imbalance > args.balance_db:
                                check_item(items, "channel_balance", "fail" if require_stereo else "warning",
                                           f"{imbalance:g} dB RMS difference exceeds {args.balance_db:g} dB.")
                    if aduration is not None and vduration is not None and abs(aduration - vduration) > .15:
                        check_item(items, "av_duration", "warning",
                                   f"Audio/video durations differ by {abs(aduration-vduration):.3f}s.")
    statuses = {c["status"] for c in items}
    report["verdict"] = ("FAIL" if "fail" in statuses else "INCOMPLETE" if "error" in statuses
                         else "WARNING" if "warning" in statuses else "PASS")
    report["scope"] = "Signal and metadata preflight only; no listening, speech, rights, or full video decode certification."
    return report


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="media-preflight", description="Offline media metadata and stereo signal preflight.")
    p.add_argument("files", nargs="+", type=Path)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--preset", choices=PRESETS, default="generic")
    p.add_argument("--width", type=integer)
    p.add_argument("--height", type=integer)
    p.add_argument("--duration", type=positive)
    p.add_argument("--duration-tolerance", type=positive, default=.10)
    p.add_argument("--fps", type=positive)
    p.add_argument("--require-audio", action="store_true")
    p.add_argument("--require-stereo", action="store_true")
    p.add_argument("--balance-db", type=positive, default=6.)
    p.add_argument("--max-audio-seconds", type=integer, default=120)
    p.add_argument("--timeout", type=integer, default=90)
    p.add_argument("--ffmpeg", default="ffmpeg")
    p.add_argument("--ffprobe", default="ffprobe")
    p.add_argument("--json", action="store_true", dest="as_json")
    p.add_argument("--strict", action="store_true", help="Treat warnings as nonzero exit.")
    return p


def main(argv: list[str] | None = None) -> int:
    p = parser()
    args = p.parse_args(argv)
    if args.max_audio_seconds > 300:
        p.error("--max-audio-seconds is capped at 300 to bound memory")
    results = [audit(path, args) for path in args.files]
    if args.as_json:
        print(json.dumps({"schema_version": 1, "reports": results}, indent=2, ensure_ascii=False))
    else:
        for report in results:
            print(f"{report['verdict']}: {report['file']}")
            for item in report["checks"]:
                print(f"  {item['status'].upper():7} {item['id']}: {item['detail']}")
            print("  " + report["scope"])
    verdicts = {r["verdict"] for r in results}
    if "INCOMPLETE" in verdicts:
        return 2
    if "FAIL" in verdicts or (args.strict and "WARNING" in verdicts):
        return 1
    return 0
