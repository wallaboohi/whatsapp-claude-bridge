#!/data/data/com.termux/files/usr/bin/sh
# Pause / resume of the narration, like a walkman: the button turns from stop to play and back (owner 30.11.2026).
. ~/bin/wa-notif.sh
case "$(termux-media-player info 2>/dev/null)" in
  *"Status: Playing"*) termux-media-player pause > /dev/null 2>&1; wa_notif paused;;
  *"Status: Paused"*)  termux-media-player play > /dev/null 2>&1; wa_notif playing;;
esac
