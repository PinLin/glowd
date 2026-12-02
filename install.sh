#!/bin/bash
# 安裝 glow、glowd daemon，並把備援用的主控台熄屏寫進 GRUB。可重複執行。
set -euo pipefail
FALLBACK=300   # daemon 沒在跑時（開機早期、被停掉）kernel 自己的熄屏秒數
GRUB=/etc/default/grub
BAK="$GRUB.bak-glowd"
HERE=$(cd "$(dirname "$0")" && pwd)

[ "$(id -u)" -eq 0 ] || { echo "請用 sudo 執行。" >&2; exit 1; }
grep -q '^GRUB_CMDLINE_LINUX_DEFAULT="' "$GRUB" || { echo "找不到 GRUB_CMDLINE_LINUX_DEFAULT=\"...\" 這一行，請手動加 consoleblank=$FALLBACK" >&2; exit 1; }
command -v python3 >/dev/null || { echo "需要 python3：sudo apt install python3" >&2; exit 1; }

install -m 755 "$HERE/bin/glow" /usr/local/bin/glow
echo "已安裝 /usr/local/bin/glow"

# 只在第一次安裝時備份，保留安裝前的原始狀態
[ -e "$BAK" ] || cp "$GRUB" "$BAK"
if grep -q '^GRUB_CMDLINE_LINUX_DEFAULT=".*consoleblank=' "$GRUB"; then
  sed -i "/^GRUB_CMDLINE_LINUX_DEFAULT=/ s/consoleblank=[0-9]*/consoleblank=$FALLBACK/" "$GRUB"
else
  sed -i "s/^GRUB_CMDLINE_LINUX_DEFAULT=\"\(.*\)\"/GRUB_CMDLINE_LINUX_DEFAULT=\"\1 consoleblank=$FALLBACK\"/; /^GRUB_CMDLINE_LINUX_DEFAULT=/ s/=\" /=\"/" "$GRUB"
fi
grep -Eq "^GRUB_CMDLINE_LINUX_DEFAULT=\".*consoleblank=$FALLBACK([ \"]|$)" "$GRUB" \
  || { echo "改寫 $GRUB 失敗，請檢查該檔（備份在 $BAK）" >&2; exit 1; }
update-grub >/dev/null
grep -Eq "consoleblank=$FALLBACK([ \"]|$)" /boot/grub/grub.cfg \
  || { echo "update-grub 後 grub.cfg 沒有 consoleblank=$FALLBACK，請檢查" >&2; exit 1; }
echo "GRUB 已寫入備援 consoleblank=$FALLBACK"

install -m 755 "$HERE/bin/glowd" /usr/local/sbin/glowd
install -m 644 "$HERE/systemd/glowd.service" /etc/systemd/system/glowd.service
if [ -e /etc/glowd.conf ]; then
  echo "保留既有的 /etc/glowd.conf"
  # 新版多出的設定項補在檔尾，讓使用者看得到；既有的值一律不動
  added=""
  while IFS= read -r line; do
    key=${line%%=*}
    grep -q "^$key=" /etc/glowd.conf || added+="$line"$'\n'
  done < <(grep -E '^[A-Z_]+=' "$HERE/etc/glowd.conf")
  if [ -n "$added" ]; then
    printf '\n# 新版新增的設定項，說明見專案的 etc/glowd.conf\n%s' "$added" >> /etc/glowd.conf
    echo "已補上新設定項：$(printf '%s' "$added" | cut -d= -f1 | tr '\n' ' ')"
  fi
else
  install -m 644 "$HERE/etc/glowd.conf" /etc/glowd.conf
  echo "已安裝 /etc/glowd.conf"
fi
systemctl daemon-reload
systemctl enable glowd >/dev/null
systemctl restart glowd
sleep 2
if ! systemctl is-active --quiet glowd; then
  journalctl -u glowd -n 20 --no-pager >&2 || true
  echo "glowd 沒有成功啟動，見上方紀錄" >&2
  exit 1
fi
echo "glowd 已啟動並設為開機自動執行"
/usr/local/sbin/glowd --probe

if [ "$(systemctl get-default)" = graphical.target ]; then
  echo "提示：開機預設仍是 graphical.target。若平常都走文字模式，可執行："
  echo "  sudo systemctl set-default multi-user.target"
fi
