#!/bin/zsh
# Mac LaunchAgent, daily 09:00 (or on wake): voices at most one queued reel if the credit guard allows, stages it on
# city.vagent.online/marketing and sends the Telegram note. It never approves or publishes. Remove: install-reel-queue.sh remove
set -e
L=online.vagent.reel-queue P="$HOME/Library/LaunchAgents/online.vagent.reel-queue.plist" ROOT="$(cd "$(dirname "$0")/.." && pwd)"
launchctl bootout gui/$(id -u)/$L 2>/dev/null || true
[ "$1" = remove ] && { rm -f "$P"; echo removed; exit 0; }
mkdir -p "$HOME/Library/Logs/vagent" "$HOME/Library/LaunchAgents"
cat > "$P" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$L</string>
<key>ProgramArguments</key><array><string>$HOME/vagent-render/venv311/bin/python</string><string>-B</string><string>$ROOT/tools/reel-pipeline/pipeline.py</string><string>run-queue</string></array>
<key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/bin:/bin</string></dict>
<key>StartCalendarInterval</key><dict><key>Hour</key><integer>9</integer><key>Minute</key><integer>0</integer></dict>
<key>StandardOutPath</key><string>$HOME/Library/Logs/vagent/reel-queue.log</string>
<key>StandardErrorPath</key><string>$HOME/Library/Logs/vagent/reel-queue.log</string>
</dict></plist>
PLIST
launchctl bootstrap gui/$(id -u) "$P" && echo "installed: daily 09:00, log ~/Library/Logs/vagent/reel-queue.log"
