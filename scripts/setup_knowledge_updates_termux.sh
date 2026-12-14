#!/data/data/com.termux/files/usr/bin/bash
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
PROJECT_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"
JOB_ID=70514
PERIOD_MS=432000000  # Five days; Android may run periodic jobs later than this.

cd "$PROJECT_ROOT"
mkdir -p logs

if ! command -v termux-job-scheduler >/dev/null 2>&1; then
    if command -v pkg >/dev/null 2>&1; then
        pkg install -y termux-api
    fi
fi

if ! command -v termux-job-scheduler >/dev/null 2>&1; then
    echo "Termux:API is not ready. Install the Termux:API companion app from the same source as Termux, then run: pkg install termux-api"
    exit 2
fi

chmod +x "$SCRIPT_DIR/update_knowledge.sh"

# A persisted Android JobScheduler task runs when network is available.
# The five-day period is approximate and Android battery policy may delay it.
if ! termux-job-scheduler \
    --script "$SCRIPT_DIR/update_knowledge.sh" \
    --job-id "$JOB_ID" \
    --period-ms "$PERIOD_MS" \
    --network any \
    --battery-not-low true \
    --persisted true; then
    echo "Could not register the Android update job. Check the Termux:API companion app and permissions."
    exit 3
fi

# Perform the first refresh immediately after successful registration.
"$SCRIPT_DIR/update_knowledge.sh"

echo "Five-day JARVIS knowledge refresh is scheduled. Android may delay execution to respect battery and network constraints."
echo "Job status:"
termux-job-scheduler --pending || true
