#!/data/data/com.termux/files/usr/bin/sh
# Stops every narration the bridge is playing or has waiting on the phone (owner 30.11.2026: "a narration that can't be stopped is a disaster").
# Called from the notification button, the ntfy verb "stopwa" and the walkman page. Puts the volume back if the bridge raised it.
TOPIC=$(cat ~/.bridge_topic)
reply() { curl -s -m 15 -d "$*" "https://ntfy.sh/$TOPIC-ack" > /dev/null 2>&1; }
for p in $(pgrep -f "play-wa.sh"); do
  [ "$p" = "$$" ] && continue
  ID=$(ps -o args= -p "$p" 2>/dev/null | awk '{print $NF}')
  kill "$p" 2>/dev/null
  [ -n "$ID" ] && reply "stopped $ID"
done
termux-media-player stop > /dev/null 2>&1
rmdir ~/.playwa.lock 2>/dev/null
termux-notification-remove playwa > /dev/null 2>&1
if [ -f ~/.playwa_restore ]; then termux-volume music "$(cat ~/.playwa_restore)" > /dev/null 2>&1; rm -f ~/.playwa_restore; fi
echo "$(date '+%F %T') stopwa" >> ~/bridge-phone.log
