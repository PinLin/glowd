#!/bin/bash
# Install glow and the glowd daemon, and add a fallback console blank timeout to GRUB. Safe to re-run.
set -euo pipefail
FALLBACK=300   # kernel's own blank timeout (seconds) while the daemon isn't running (early boot, stopped)
GRUB=/etc/default/grub
BAK="$GRUB.bak-glowd"
HERE=$(cd "$(dirname "$0")" && pwd)

[ "$(id -u)" -eq 0 ] || { echo "Please run with sudo." >&2; exit 1; }
grep -q '^GRUB_CMDLINE_LINUX_DEFAULT="' "$GRUB" || { echo "Could not find a GRUB_CMDLINE_LINUX_DEFAULT=\"...\" line; add consoleblank=$FALLBACK manually" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required: sudo apt install python3" >&2; exit 1; }

install -m 755 "$HERE/bin/glow" /usr/local/bin/glow
echo "Installed /usr/local/bin/glow"

# Back up only on the first install, to keep the original pre-install state
[ -e "$BAK" ] || cp "$GRUB" "$BAK"
if grep -q '^GRUB_CMDLINE_LINUX_DEFAULT=".*consoleblank=' "$GRUB"; then
  sed -i "/^GRUB_CMDLINE_LINUX_DEFAULT=/ s/consoleblank=[0-9]*/consoleblank=$FALLBACK/" "$GRUB"
else
  sed -i "s/^GRUB_CMDLINE_LINUX_DEFAULT=\"\(.*\)\"/GRUB_CMDLINE_LINUX_DEFAULT=\"\1 consoleblank=$FALLBACK\"/; /^GRUB_CMDLINE_LINUX_DEFAULT=/ s/=\" /=\"/" "$GRUB"
fi
grep -Eq "^GRUB_CMDLINE_LINUX_DEFAULT=\".*consoleblank=$FALLBACK([ \"]|$)" "$GRUB" \
  || { echo "Failed to rewrite $GRUB; please check it (backup at $BAK)" >&2; exit 1; }
update-grub >/dev/null
grep -Eq "consoleblank=$FALLBACK([ \"]|$)" /boot/grub/grub.cfg \
  || { echo "grub.cfg has no consoleblank=$FALLBACK after update-grub; please check" >&2; exit 1; }
echo "GRUB now has fallback consoleblank=$FALLBACK"

install -m 755 "$HERE/bin/glowd" /usr/local/sbin/glowd
install -m 644 "$HERE/systemd/glowd.service" /etc/systemd/system/glowd.service
if [ -e /etc/glowd.conf ]; then
  echo "Keeping existing /etc/glowd.conf"
  # Append settings new in this version at the end so the user sees them; existing values are never touched
  added=""
  while IFS= read -r line; do
    key=${line%%=*}
    grep -q "^$key=" /etc/glowd.conf || added+="$line"$'\n'
  done < <(grep -E '^[A-Z_]+=' "$HERE/etc/glowd.conf")
  if [ -n "$added" ]; then
    printf '\n# Settings added in a newer version; see etc/glowd.conf in the project for descriptions\n%s' "$added" >> /etc/glowd.conf
    echo "Added new settings: $(printf '%s' "$added" | cut -d= -f1 | tr '\n' ' ')"
  fi
  obsolete=""
  while IFS= read -r key; do
    grep -q "^$key=" "$HERE/etc/glowd.conf" || obsolete+="$key "
  done < <(grep -oE '^[A-Z_]+' /etc/glowd.conf)
  [ -z "$obsolete" ] || echo "Warning: these settings in /etc/glowd.conf are no longer used and are ignored: $obsolete"
else
  install -m 644 "$HERE/etc/glowd.conf" /etc/glowd.conf
  echo "Installed /etc/glowd.conf"
fi
systemctl daemon-reload
systemctl enable glowd >/dev/null
systemctl restart glowd
sleep 2
if ! systemctl is-active --quiet glowd; then
  journalctl -u glowd -n 20 --no-pager >&2 || true
  echo "glowd failed to start; see the log above" >&2
  exit 1
fi
echo "glowd is running and enabled at boot"
/usr/local/sbin/glowd --probe

if [ "$(systemctl get-default)" = graphical.target ]; then
  echo "Tip: the default boot target is still graphical.target. If you normally run in text mode, you can run:"
  echo "  sudo systemctl set-default multi-user.target"
fi
