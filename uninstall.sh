#!/bin/bash
# 移除 glow、glowd，並把 GRUB 的 consoleblank 參數拿掉。
set -euo pipefail
GRUB=/etc/default/grub
BAK="$GRUB.bak-glowd"
[ "$(id -u)" -eq 0 ] || { echo "請用 sudo 執行。" >&2; exit 1; }

if [ -e /etc/systemd/system/glowd.service ]; then
  systemctl disable --now glowd >/dev/null 2>&1 || true
  rm -f /etc/systemd/system/glowd.service
  systemctl daemon-reload
fi
rm -f /usr/local/sbin/glowd /etc/glowd.conf /usr/local/bin/glow
rm -rf /var/lib/glowd

[ -e "$BAK" ] || cp "$GRUB" "$BAK"   # 沒裝過就直接 uninstall 時，備份的是現況
sed -i '/^GRUB_CMDLINE_LINUX_DEFAULT=/ { s/ *consoleblank=[0-9]*//; s/=" /="/ }' "$GRUB"
grep '^GRUB_CMDLINE_LINUX_DEFAULT' "$GRUB" || true
update-grub >/dev/null
echo "已移除；重開機後主控台恢復永不熄屏。GRUB 備份在 $BAK"
