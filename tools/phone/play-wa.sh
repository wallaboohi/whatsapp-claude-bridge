#!/data/data/com.termux/files/usr/bin/sh
# Plays a narration the bridge sent as a WhatsApp voice note to the bridge group (owner 30.11.2026).
# Called by the ntfy listener: play-wa.sh <file size in bytes> <item id> [speech speed, shown in the notification]. Only the file the bridge announced is played (size + fresh in the
# voice-notes folder), never other people's voice notes. Answers on the ack topic: "played <id>" | "nofile <id>".
SZ=$1; ID=$2; SP=${3:-1.0}
TOPIC=$(cat ~/.bridge_topic)
LOG=~/bridge-phone.log
DIR="/sdcard/Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Voice Notes"
reply() { curl -s -m 15 -d "$*" "https://ntfy.sh/$TOPIC-ack" > /dev/null 2>&1; }
log() { echo "$(date '+%F %T') playwa $*" >> $LOG; }
[ -n "$SZ" ] && [ -n "$ID" ] || exit 1
grep -qx "$ID" ~/.playwa_done 2>/dev/null && { reply "played $ID dup"; exit 0; }
F=""
for i in $(seq 1 45); do   # WhatsApp downloads the file a few seconds after the push
  F=$(find "$DIR" -name 'PTT-*.opus' -size ${SZ}c -mmin -10 -exec ls -t {} + 2>/dev/null | head -1)
  [ -n "$F" ] && break
  sleep 2
done
[ -n "$F" ] || { log "nofile $ID size=$SZ"; reply "nofile $ID"; exit 1; }
# one player at a time: wait for our turn (stale lock after 5 minutes)
for i in $(seq 1 150); do
  mkdir ~/.playwa.lock 2>/dev/null && break
  [ -n "$(find ~/.playwa.lock -mmin +5 2>/dev/null)" ] && rmdir ~/.playwa.lock 2>/dev/null
  sleep 2
done
# volume: below 11 raise to 11 for this message and put the old level back after it (owner 29.11)
VOL=$(termux-volume 2>/dev/null | tr -d '\n ' | sed 's/.*"stream":"music","volume":\([0-9]*\).*/\1/')
RAISED=""
if [ -n "$VOL" ] && [ "$VOL" -lt 11 ] 2>/dev/null; then termux-volume music 11 > /dev/null 2>&1; RAISED=1; echo "$VOL" > ~/.playwa_restore; fi
playwait() { termux-media-player play "$1" > /dev/null 2>&1; sleep 1; for i in $(seq 1 3600); do case "$(termux-media-player info 2>/dev/null)" in *"Status: Playing"*|*"Status: Paused"*) touch ~/.playwa.lock; sleep 1;; *) break;; esac; done; }
# the "volume is low" sentence is a recording the bridge keeps on the phone (~/lowvol.ogg, Gemini voice when available)
echo "$SP" > ~/.playwa_sp; . ~/bin/wa-notif.sh; wa_notif playing
[ -n "$RAISED" ] && [ -f ~/lowvol.ogg ] && playwait ~/lowvol.ogg
playwait "$F"
[ -n "$RAISED" ] && [ "$(termux-volume 2>/dev/null | tr -d '\n ' | sed 's/.*"stream":"music","volume":\([0-9]*\).*/\1/')" = "11" ] && termux-volume music "$VOL" > /dev/null 2>&1
termux-notification-remove playwa > /dev/null 2>&1; rm -f ~/.playwa_restore
echo "$ID" >> ~/.playwa_done; tail -n 200 ~/.playwa_done > ~/.playwa_done.t && mv ~/.playwa_done.t ~/.playwa_done
rmdir ~/.playwa.lock 2>/dev/null
log "played $ID vol=$VOL raised=${RAISED:-no}"
reply "played $ID $(date +%T)"
