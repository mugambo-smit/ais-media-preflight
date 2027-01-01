# Security and privacy

The CLI does not upload media, invoke a shell, or contact any network service.
FFmpeg/ffprobe are external programs; network input protocols are disabled for
this tool. Process only files from sources you trust, keep FFmpeg updated, and
do not run the CLI with administrator privileges.

This is not a sandbox for hostile media. A malformed file can expose bugs in an
installed decoder. Never include confidential media, private paths or credentials
in a bug report. Use a generated or anonymized example. Do not publish a public
exploit or private personal data when reporting a possible security issue.
