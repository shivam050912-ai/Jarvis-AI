#!/data/data/com.termux/files/usr/bin/bash
set -u

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
PROJECT_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"
LOG_DIR="$PROJECT_ROOT/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/knowledge_update.log"

cd "$PROJECT_ROOT" || exit 1

if "${PREFIX:-/data/data/com.termux/files/usr}/bin/python" -u -m tools.update_simple_wikipedia --scheduled >>"$LOG_FILE" 2>&1; then
    if command -v termux-notification >/dev/null 2>&1; then
        termux-notification \
            --id 70514 \
            --title "JARVIS" \
            --content "DB updated" \
            --priority low >/dev/null 2>&1 || true
    fi
    exit 0
fi

# Failures remain in the local log; no success notification is shown.
exit 1
