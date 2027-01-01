# Contributing

Please describe the use case, expected result and actual result. Include the
version, operating system, FFmpeg version, a minimal command, and a synthetic
fixture if possible. Do not include private media, secrets or client identifiers.

Run the unit and integration suite before requesting a review:

```sh
python3 -m unittest discover -s tests -v
```

Changes should maintain local-only operation, bounded analysis, explicit
incomplete statuses, and clear language about the limits of diagnostics.
