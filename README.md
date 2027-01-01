# AIS Media Preflight

[Русская документация](README.ru.md)

A small, offline command-line tool that checks rendered video files before delivery. Built for independent creators and small production workflows where a video can look fine but arrive with one silent speaker, identical left/right channels, the wrong resolution, or a wrong duration.

**Early release (0.1.0).** It does not claim to replace listening or professional mastering. Everything runs locally; there is no account, upload, telemetry, paid API, or network request.

## What it checks

- Video stream presence, encoded dimensions, frame rate, expected duration.
- Original mono/stereo channel count; no forced downmix.
- Decoded left/right sample peak, RMS, very quiet or silent channels, correlation, channel imbalance.
- Identical / highly correlated channels, inverted mono, and strongly differing channels reported separately.
- Audio coverage and approximate audio/video duration mismatch.
- Batch checks with structured JSON or readable terminal output, optional strict warnings.

"Channels differ" means measured differences, not proof of a genuine stereo recording. Near-full-scale samples are **not** a true-peak clipping measurement. The tool does not verify copyright, natural speech, pronunciation, visual content, native capture resolution, or platform moderation. Long or undetermined-duration audio is marked incomplete rather than certified based on a small sample. It audits the first non-cover video and first audio stream only.

## Quick start

Requirements: Python 3.10+ and FFmpeg / ffprobe already installed and on PATH. The tool does not bundle FFmpeg.

From the project directory (no Python packages required):

```sh
python3 -m media_preflight example.mp4 --preset reel30
python3 -m media_preflight one.mp4 two.mp4 --preset vertical --require-stereo --json
python3 -m media_preflight example.mp4 --width 2160 --height 3840 --duration 30 --require-stereo
```

Presets are examples of **delivery specifications**, not claims about the current requirements of specific social platforms:

| Preset | Expected resolution | Duration | Stereo |
|---|---|---|---|
| generic | any | any | optional |
| vertical | 1080×1920 | any | optional |
| reel30 | 1080×1920 | 30 ± 0.10 s | required |
| reel30-4k | 2160×3840 | 30 ± 0.10 s | required |

Other settings: `--fps 30`, `--duration-tolerance 0.2`, `--balance-db 6`, `--max-audio-seconds 120` (maximum 300), `--require-audio`, `--strict`. Use `--help` for details.

Exit codes: 0 = pass or warnings (unless strict); 1 = a failed check or strict warning; 2 = incomplete check. If a batch contains both incomplete and failed files, 2 takes precedence so an automation will not mistake incomplete evidence for success.

## Development

```sh
python3 -m unittest discover -s tests -v
```

The tests use generated mathematical tones and small temporary FFmpeg fixtures, not third-party media. They cover silent channels, identical and inverted channels, different signals, gain imbalance, sample peaks, missing files, rational frame rates, and real local decoding. FFmpeg integration tests skip if the two executables are missing.

## Roadmap

- Configurable delivery profiles and machine-readable issue codes.
- Multiple audio streams, channel layouts and time-window reporting.
- Optional bounded full video decode and loudness / true-peak measurement.
- Accessible drag-and-drop front end and multilingual documentation.

Contributions and reproducible bug reports are welcome. Do not attach private client media; use a minimal synthetic fixture instead. This is a new project; usage/adoption statistics have not yet been established.

MIT license. FFmpeg is an independently installed external program with its own license.
