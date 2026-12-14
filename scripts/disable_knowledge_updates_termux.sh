#!/data/data/com.termux/files/usr/bin/bash
set -eu
JOB_ID=70514
if ! command -v termux-job-scheduler >/dev/null 2>&1; then
    echo "termux-job-scheduler is not installed."
    exit 2
fi
termux-job-scheduler --cancel --job-id "$JOB_ID"
echo "JARVIS automatic knowledge updates disabled. Existing local databases were not changed."
