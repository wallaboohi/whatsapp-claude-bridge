#!/bin/sh
# Installs the phone helper's files on the phone over ssh (owner 22.11, PHONE-HELPER-PLAN.md) — WITHOUT switching it on:
# no ~/phone-ack/.enabled, no pairing, nothing started. Run from the bridge folder on the PC (Git Bash):
#   sh tools/phone/install_phone_helper.sh
# Shell scripts are sent with LF line ends (git may have given them CRLF on Windows, and Android's sh fails on CR).
set -e
H=${PHONE_HOST:-phone}
cd "$(dirname "$0")/../.."
[ -s phone-ack/phone-ack-arm64 ] || { echo "phone-ack/phone-ack-arm64 is missing: build it (GOOS=linux GOARCH=arm64)"; exit 1; }
[ -s phone-ack/config.json ] || { echo "phone-ack/config.json is missing"; exit 1; }
ssh -o ConnectTimeout=15 "$H" 'mkdir -p ~/phone-ack ~/bin ~/.termux/boot'
lf() { tr -d '\r' < "$1"; }
lf phone-ack/run.sh | ssh "$H" 'cat > ~/phone-ack/run.sh && chmod 700 ~/phone-ack/run.sh'
lf tools/phone/bridge-phone.sh | ssh "$H" 'cat > ~/bin/bridge-phone.sh && chmod 700 ~/bin/bridge-phone.sh'
lf tools/phone/termux-boot-start-sshd | ssh "$H" 'cat > ~/.termux/boot/start-sshd && chmod 700 ~/.termux/boot/start-sshd'
ssh "$H" 'cat > ~/phone-ack/config.json && chmod 600 ~/phone-ack/config.json' < phone-ack/config.json
ssh "$H" '[ -f ~/phone-ack/phone-ack ] && mv ~/phone-ack/phone-ack ~/phone-ack/phone-ack.old-$(date +%Y%m%d-%H%M) || true'
ssh "$H" 'cat > ~/phone-ack/phone-ack && chmod 700 ~/phone-ack/phone-ack' < phone-ack/phone-ack-arm64
ssh "$H" 'echo "--- installed:"; ls -la ~/phone-ack ~/bin/bridge-phone.sh ~/.termux/boot/start-sshd | awk "{print \$5, \$NF}";
  [ -f ~/phone-ack/.enabled ] && echo "!! .enabled exists" || echo "switched off (no .enabled) — nothing runs";
  ~/phone-ack/phone-ack -h 2>&1 | head -3'
