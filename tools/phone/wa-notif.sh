# Notification of a narration (sourced by play-wa.sh and pausewa.sh). wa_notif playing|paused
# A media-style notification: the buttons are always visible on the card (like a walkman): slower | pause/play | faster. Tapping the card cancels everything and opens the player page.
TOPIC=$(cat ~/.bridge_topic)
wa_notif() {
  SP=$(cat ~/.playwa_sp 2>/dev/null || echo 1.0)
  if [ "$1" = paused ]; then T="מושהה"; M="--media-play"; else T="מקריא"; M="--media-pause"; fi
  termux-notification --id playwa --type media --title "הגשר $T" --content "מהירות דיבור ${SP}x · הקשה על ההתראה עוצרת ופותחת את הנגן" --ongoing --priority high --alert-once \
    --action "sh ~/bin/stopwa.sh; termux-open-url \"\$(cat ~/.walkman_url)\"" \
    --media-previous "curl -s -m 15 -d 'speed down' https://ntfy.sh/$TOPIC-ack" \
    $M "sh ~/bin/pausewa.sh" \
    --media-next "curl -s -m 15 -d 'speed up' https://ntfy.sh/$TOPIC-ack" > /dev/null 2>&1
}
