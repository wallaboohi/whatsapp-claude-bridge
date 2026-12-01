#!/system/bin/sh
# Bridge relock watcher (runs ON the phone, pushed by tools/phone_access.py arm_relock). Owner 1.12: it must never lock the screen while the
# owner uses the phone or is in a call (before: a SLEEP key 75-90 s after the bridge's last action, whatever the owner was doing).
#   usage: sh /data/local/tmp/relock.sh [idle_seconds]
# Rules, checked every 15 s:
#   call active (telephony.registry mCallState 1 or 2)            -> never sleep; counts as "in use"
#   user activity newer than the bridge's last touch (+3 s grace)  -> someone else is using the phone; counts as "in use"
#   otherwise, idle_seconds since the last "use"                   -> input keyevent 223 (SLEEP), then exit
IDLE=${1:-75}
echo $$ > /data/local/tmp/_relock.pid
while :; do
  sleep 15
  l=$(cat /data/local/tmp/_lastuse 2>/dev/null || echo 0)
  n=$(date +%s)
  if dumpsys telephony.registry 2>/dev/null | grep -q "mCallState=[12]"; then
    date +%s > /data/local/tmp/_lastuse
    echo "$n call-active: not locking" >> /data/local/tmp/_relock.log
    continue
  fi
  ua=$(dumpsys power 2>/dev/null | grep -m1 "lastUserActivityTime=" | sed -n 's/.*(\([0-9]*\) ms ago).*/\1/p')
  ua=${ua:-999999999}
  if [ $((ua / 1000)) -lt $((n - l - 3)) ]; then
    date +%s > /data/local/tmp/_lastuse
    echo "$n user-active: not locking" >> /data/local/tmp/_relock.log
    continue
  fi
  if [ $((n - l)) -ge "$IDLE" ]; then
    echo "$n idle: sleeping the screen" >> /data/local/tmp/_relock.log
    input keyevent 223
    rm -f /data/local/tmp/_relock.pid
    exit
  fi
done
