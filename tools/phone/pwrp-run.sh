#!/data/data/com.termux/files/usr/bin/sh
# Keeps the Portwarp daemon alive inside termux-chroot (DNS + proot fix) and connects tunnel 1. Idempotent: called at boot (Termux:Boot via
# start-listener.sh) and every few minutes by the Bosh Bot app's HealService. Retries for ~3 minutes so a boot without network yet still ends connected.
export SSL_CERT_FILE=$PREFIX/etc/tls/cert.pem
alive() { termux-chroot ~/bin/pwrp ps 2>&1 | grep -q "live"; }
pgrep -f "[p]wrp daemon" > /dev/null || (setsid nohup termux-chroot ~/bin/pwrp daemon run > ~/pwrp-daemon.log 2>&1 < /dev/null &)
sleep 3
for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
  alive && exit 0
  termux-chroot ~/bin/pwrp connect 1 -d > ~/pwrp-connect.log 2>&1
  sleep 15
done
echo "$(date '+%F %T') pwrp tunnel not live after retries" >> ~/bridge-phone.log
