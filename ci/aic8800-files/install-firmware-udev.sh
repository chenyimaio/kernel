#!/bin/sh
set -e
BASE=$(cd "$(dirname "$0")" && pwd)
FW_SRC="$BASE/fw"
if [ ! -d "$FW_SRC/aic8800D80" ]; then
    echo "Missing firmware under $FW_SRC" >&2
    exit 1
fi
BK="/lib/firmware/.aic8800-backup-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BK"
for d in aic8800 aic8800D80 aic8800D80N aic8800D80X2 aic8800DC aic8800DLN; do
    if [ -e "/lib/firmware/$d" ]; then
        mv "/lib/firmware/$d" "$BK/$d"
    fi
done
cp -a "$FW_SRC/aic8800" "$FW_SRC/aic8800D80" /lib/firmware/
install -D -m 644 "$BASE/aic.rules" /etc/udev/rules.d/aic.rules
install -D -m 644 "$BASE/usb_modeswitch/1111_1111" /etc/usb_modeswitch.d/1111:1111
udevadm control --reload-rules 2>/dev/null || true
echo "Installed AIC8800 firmware and udev/modeswitch rules; old firmware backed up to $BK"
