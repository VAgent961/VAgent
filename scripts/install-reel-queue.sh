#!/bin/zsh
# Mac LaunchAgents (also run on wake): 09:00 voices at most one queued reel if the credit guard allows and stages it on
# city.vagent.online/marketing; 10:00 watchdog checks it is there, else retries once and alerts. Neither approves or
# posts. Every 10 min: runs the batch asked for with the button on /marketing. Remove: install-reel-queue.sh remove
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$HOME/Library/Logs/vagent" "$HOME/Library/LaunchAgents"
for job in reel-queue:run-queue:9 reel-watchdog:watchdog:10 reel-batch:batch:-; do
  name=${job%%:*} hour=${job##*:} cmd=${${job#*:}%:*}
  L=online.vagent.$name P="$HOME/Library/LaunchAgents/online.vagent.$name.plist"
  launchctl bootout gui/$(id -u)/$L 2>/dev/null || true
  [ "$1" = remove ] && { rm -f "$P"; echo "removed $name"; continue; }
  when="<key>StartCalendarInterval</key><dict><key>Hour</key><integer>$hour</integer><key>Minute</key><integer>0</integer></dict>"
  [ $hour = - ] && when="<key>StartInterval</key><integer>600</integer>"
  cat > "$P" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$L</string>
<key>ProgramArguments</key><array><string>$HOME/vagent-render/venv311/bin/python</string><string>-B</string><string>$ROOT/tools/reel-pipeline/pipeline.py</string><string>$cmd</string></array>
<key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/bin:/bin</string></dict>
$when
<key>StandardOutPath</key><string>$HOME/Library/Logs/vagent/reel-queue.log</string>
<key>StandardErrorPath</key><string>$HOME/Library/Logs/vagent/reel-queue.log</string>
</dict></plist>
PLIST
  launchctl bootstrap gui/$(id -u) "$P" && echo "installed $name (${hour/-/every 10 min}), log ~/Library/Logs/vagent/reel-queue.log"
done
