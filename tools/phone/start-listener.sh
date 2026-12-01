#!/data/data/com.termux/files/usr/bin/sh
# Starts sshd and the bridge listener if they are not running (called by the Bosh Bot app and by the PC watchdog).
# Kept as a separate file so the pgrep pattern does not match the caller's own command line.
pgrep -x sshd > /dev/null || sshd
pgrep -f "bin/[b]ridge-phone.sh" > /dev/null || setsid nohup sh ~/bin/bridge-phone.sh > /dev/null 2>&1 < /dev/null &
# 1.12 evening: the phone no longer hosts a Portwarp tunnel (the app calls out to the bridge); the daemon and its watcher are not started
# [ -f ~/bin/pwrp-run.sh ] && (sh ~/bin/pwrp-run.sh > /dev/null 2>&1 &)  # -f ולא -x: סנכרון הסקריפטים מחליף קבצים בלי הרשאת הרצה (תקלה 1.12)
# pgrep -f "bin/[p]wrp-watch.sh" > /dev/null || { [ -f ~/bin/pwrp-watch.sh ] && setsid nohup sh ~/bin/pwrp-watch.sh > /dev/null 2>&1 < /dev/null & }  # health every 30 s + reason log (1.12)
sleep 1
echo "started $(date +%T)" >> ~/bridge-phone.log
