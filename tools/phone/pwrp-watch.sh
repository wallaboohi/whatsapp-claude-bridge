#!/data/data/com.termux/files/usr/bin/sh
# Portwarp health watcher (runs in Termux; started by start-listener.sh; one instance). Owner 1.12: the tunnel flapped (74% of checks) and
# the app's HealService only looks every 5 minutes. Every 30 s: is the daemon alive, is the tunnel live, is the network up. When the tunnel
# is not live it records WHY (network / daemon / tunnel) in ~/pwrp-health.log and reconnects at once.
export SSL_CERT_FILE=$PREFIX/etc/tls/cert.pem
L=~/pwrp-health.log
log() { echo "$(date '+%F %T') $*" >> $L; tail -n 2000 $L > $L.t && mv $L.t $L; }
live() { termux-chroot ~/bin/pwrp ps 2>&1 | grep -q "live"; }
last=1
while true; do
  if live; then
    [ "$last" = 0 ] && log "back: tunnel live again"
    last=1
  else
    last=0
    if pgrep -f "[p]wrp daemon" > /dev/null; then D=daemon-up; else D=daemon-DOWN; fi
    if ping -c1 -W3 1.1.1.1 > /dev/null 2>&1; then N=net-ok; else N=net-DOWN; fi
    log "tunnel NOT live: $D $N -> reconnect"
    [ "$D" = daemon-DOWN ] && (setsid nohup termux-chroot ~/bin/pwrp daemon run > ~/pwrp-daemon.log 2>&1 < /dev/null &) && sleep 3
    [ "$N" = net-ok ] && termux-chroot ~/bin/pwrp connect 1 -d > ~/pwrp-connect.log 2>&1
  fi
  sleep 30
done
