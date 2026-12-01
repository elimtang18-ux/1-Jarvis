#!/bin/bash
# start_jarvis.sh — Start J.A.R.V.I.S. voice + visual overlay, kept alive
# This script is invoked by launchd and is resilient to crashes

JARVIS_DIR="/Users/linlin/.openclaw/workspace/voice-assistant/assistant-x-openclaw"
OVERLAY_APP="$JARVIS_DIR/assistant_overlay/build/macos/Build/Products/Debug/assistant_overlay.app"
LOG_FILE="/tmp/jarvis.log"
PID_FILE="/tmp/voice_assistant.pid"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG_FILE"
}

cleanup_jarvis() {
    pkill -9 -f "main.py" 2>/dev/null
    rm -f "$PID_FILE"
}

cleanup_overlay() {
    pkill -9 -f "assistant_overlay" 2>/dev/null
}

start_overlay() {
    if ! pgrep -f "assistant_overlay" >/dev/null; then
        log "Starting visual overlay..."
        open "$OVERLAY_APP"
        sleep 3
    fi
}

start_jarvis() {
    cleanup_jarvis
    log "Starting J.A.R.V.I.S. voice service..."
    cd "$JARVIS_DIR/src"
    nohup python main.py >> "$LOG_FILE" 2>&1 &
    sleep 5
}

activate_jarvis_visual() {
    if nc -z 127.0.0.1 17889 2>/dev/null; then
        python3 -c "
import socket, time
for cmd in ['agent:jarvis', 'wake']:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(2)
        s.connect(('127.0.0.1', 17889))
        s.send(f'{cmd}\n'.encode())
        s.close()
    except Exception as e:
        pass
    time.sleep(0.3)
"
    fi
}

main_loop() {
    log "J.A.R.V.I.S. service started by launchd"
    while true; do
        # Voice service
        if ! pgrep -f "main.py" >/dev/null; then
            log "Voice service down, restarting..."
            start_jarvis
        fi

        # Visual overlay
        if ! pgrep -f "assistant_overlay" >/dev/null; then
            log "Overlay down, restarting..."
            start_overlay
        fi

        # Periodically reactivate visual
        activate_jarvis_visual

        sleep 30
    done
}

trap 'cleanup_jarvis; cleanup_overlay; exit 0' INT TERM

main_loop
