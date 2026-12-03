#!/bin/bash
# Remove glow and glowd, and drop the consoleblank parameter from GRUB.
set -euo pipefail
GRUB=/etc/default/grub
BAK="$GRUB.bak-glowd"
[ "$(id -u)" -eq 0 ] || { echo "Please run with sudo." >&2; exit 1; }

if [ -e /etc/systemd/system/glowd.service ]; then
  systemctl disable --now glowd >/dev/null 2>&1 || true
  rm -f /etc/systemd/system/glowd.service
  systemctl daemon-reload
fi
rm -f /usr/local/sbin/glowd /etc/glowd.conf /usr/local/bin/glow
rm -rf /var/lib/glowd

[ -e "$BAK" ] || cp "$GRUB" "$BAK"   # uninstalling without a prior install: back up the current state
sed -i '/^GRUB_CMDLINE_LINUX_DEFAULT=/ { s/ *consoleblank=[0-9]*//; s/=" /="/ }' "$GRUB"
grep '^GRUB_CMDLINE_LINUX_DEFAULT' "$GRUB" || true
update-grub >/dev/null
echo "Removed. After a reboot the console goes back to never blanking. GRUB backup is at $BAK"
