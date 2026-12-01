#!/data/data/com.termux/files/usr/bin/sh
# Creates the Termux:Widget shortcuts (home-screen widget buttons) for the narration controls (owner 30.11.2026).
# Scripts under ~/.shortcuts/tasks run in the background without opening a terminal window.
# Short names (the widget shows "tasks/" before each); invisible U+200B prefixes force the order: play/pause, stop, faster, slower.
TOPIC=$(cat ~/.bridge_topic)
Z=$(printf '\342\200\213')
mkdir -p ~/.shortcuts/tasks ~/.shortcuts_old
mv ~/.shortcuts/tasks/* ~/.shortcuts_old/ 2>/dev/null
mv ~/.shortcuts/* ~/.shortcuts_old/ 2>/dev/null
mkdir -p ~/.shortcuts/tasks
mk() { printf '#!/data/data/com.termux/files/usr/bin/sh\n%s\n' "$2" > ~/.shortcuts/tasks/"$1"; chmod 700 ~/.shortcuts/tasks/"$1"; }
mk "$Z$Z$Z⏯ עצור-המשך" 'sh ~/bin/pausewa.sh'
mk "$Z$Z⏹ בטל הכל" 'sh ~/bin/stopwa.sh'
mk "$Z⏩ מהר" "curl -s -m 15 -d 'speed up' https://ntfy.sh/$TOPIC-ack"
mk "⏪ לאט" "curl -s -m 15 -d 'speed down' https://ntfy.sh/$TOPIC-ack"
mk "↺ מהירות רגילה" "curl -s -m 15 -d 'speed reset' https://ntfy.sh/$TOPIC-ack"
printf '#!/data/data/com.termux/files/usr/bin/sh\ntermux-open-url "$(cat ~/.walkman_url)"\n' > ~/.shortcuts/"🎧 נגן"; chmod 700 ~/.shortcuts/"🎧 נגן"
