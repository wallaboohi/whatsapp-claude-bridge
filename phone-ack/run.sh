#!/data/data/com.termux/files/usr/bin/sh
# phone-ack launcher (owner 20.11.2026): keeps the helper alive in Termux; started by Termux:Boot.
# owner 22.11: runs only when switched on (~/phone-ack/.enabled), and stops for good when the helper is not linked to WhatsApp
# (exit 2) instead of trying again every 5 seconds all night.
export SSL_CERT_FILE=/data/data/com.termux/files/usr/etc/tls/cert.pem
export PATH=$PATH:/data/data/com.termux/files/usr/bin
cd ~/phone-ack || exit 1
[ -f ~/phone-ack/.enabled ] || exit 0
termux-wake-lock 2>/dev/null
pgrep -f "phone-ack/phone-ack" >/dev/null && exit 0
while true; do
  ./phone-ack -dir ~/phone-ack >> ~/phone-ack/run.log 2>&1
  rc=$?
  tail -n 300 ~/phone-ack/run.log > ~/phone-ack/run.log.t && mv ~/phone-ack/run.log.t ~/phone-ack/run.log
  if [ "$rc" = "2" ]; then
    termux-notification --id 9101 --title "עזר הטלפון לא מקושר" --content "צריך לקשר אותו לווצאפ (PHONE-HELPER-PLAN.md)" 2>/dev/null
    exit 2
  fi
  [ -f ~/phone-ack/.enabled ] || exit 0
  sleep 5
done
