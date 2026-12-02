# glowd

讓跑 Debian 的老 MacBook 當文字模式伺服器時，螢幕行為像筆電該有的樣子：閒置先變暗再關、碰一下就亮、闔蓋就關、亮度鍵能用、亮度跟著環境光走。GNOME 開起來時自動讓出，交給桌面自己管。

## 背景

Debian 的文字主控台預設永不熄屏（kernel 參數 `consoleblank=0`）。裝了 GNOME 但停用 gdm 的機器，開機後停在 tty1 登入畫面，面板就一直亮著。上蓋闔起來時熱全悶在裡面，閒置 CPU 也能到 60°C 以上（該機已設成闔蓋不睡眠）；面板關掉後同一台機器閒置降到 48°C。

文字模式下也沒有任何程式在接亮度鍵、讀光感，這些原本都是 GNOME 在做。

## 內容

| 元件 | 作用 |
|---|---|
| `glowd` | 常駐 daemon，以 systemd 服務執行。負責閒置變暗與關螢幕、按鍵或開蓋叫醒、闔蓋關螢幕、亮度鍵、鍵盤背光鍵、光感自動亮度 |
| `glow` | 手動指令：立刻熄屏、鍵盤背光、看狀態、開關 GNOME、睡眠 |
| GRUB `consoleblank=300` | 備援。daemon 沒在跑時（開機早期、被停掉、當掉）由 kernel 在閒置 5 分鐘後熄屏 |

`glowd` 只用 Python 標準函式庫，直接讀 `/dev/input/event*` 與 sysfs，不需要額外套件。

在 MacBookPro11,4（2015 年 15 吋、Iris Pro）＋ Debian 13、kernel 6.12 開發。其他 Intel 內顯的 MacBook 應可直接用；有 NVIDIA／AMD 獨顯的機型未測。

## 安裝

```bash
git clone git@github.com:PinLin/glowd.git && cd glowd
sudo ./install.sh
```

`install.sh` 會：

- 把 `glow` 裝到 `/usr/local/bin`，`glowd` 裝到 `/usr/local/sbin`
- 第一次執行時把 `/etc/default/grub` 備份成 `grub.bak-glowd`，在 `GRUB_CMDLINE_LINUX_DEFAULT` 加上 `consoleblank=300`，再 `update-grub`
- 安裝 `/etc/glowd.conf`（已存在就保留你的版本）與 systemd 服務，設為開機自動執行並立刻啟動
- 最後印出 daemon 偵測到的背光、光感、上蓋、輸入裝置
- 任一步驟沒有真的成功就報錯中止

可重複執行；更新程式後再跑一次即可。

## daemon 的行為

| 情境 | 結果 |
|---|---|
| 閒置 `DIM_AFTER` 秒（預設 120） | 漸暗到目前亮度的 `DIM_PERCENT`%（預設 30%） |
| 閒置 `OFF_AFTER` 秒（預設 300） | 關螢幕（面板斷電，不只是畫面變黑） |
| 按任意鍵、碰觸控板、動滑鼠 | 立刻亮回原本亮度 |
| 闔上上蓋 | 立刻關螢幕，期間按外接鍵盤也不會亮 |
| 打開上蓋 | 視同有人在用，立刻亮 |
| 按亮度鍵（F1／F2） | 每下 `KEY_STEP`%（預設 6%），會記住 |
| 按鍵盤背光鍵（F5／F6） | 每下 `KBD_STEP`%（預設 10%） |
| 螢幕關掉／亮回 | 鍵盤背光跟著關掉／恢復；期間手動調過就照手動值 |
| 環境光改變 | 平滑地調到對應亮度；光線還在變動時差不到 3% 不動，穩定後補到位 |
| GNOME（gdm）在跑 | 全部暫停，亮度鍵與閒置都交給 GNOME；gdm 停掉後自動恢復 |
| 闔蓋時面板被別人點亮 | 2 秒內關回去 |
| 面板被別人點亮（未闔蓋） | 視同有人在用 |
| 從睡眠喚醒 | 視同有人在用，重新套用亮度 |
| 設定檔有錯 | 印出哪一項錯、不重啟，見 `journalctl -u glowd` |
| daemon 被停掉 | 點亮螢幕、還原亮度、把熄屏交還給 kernel |

自動亮度開著時，亮度鍵調的是「在目前光線下偏亮或偏暗多少」。例如在暗房按亮兩下，之後光線變亮變暗，都會維持比預設曲線亮 12% 的偏好，跟 macOS 一樣。

叫醒螢幕的那一下按鍵仍會送進主控台。停在登入畫面時，若按的是字母鍵，該字元會出現在帳號欄。用 Shift 或觸控板叫醒就不會有這個問題。

## 設定

編輯 `/etc/glowd.conf`，改完重啟服務：

```bash
sudo nano /etc/glowd.conf
sudo systemctl restart glowd
```

每個項目的說明都寫在檔案裡。常用的有：

- `DIM_AFTER`、`OFF_AFTER`：設成 0 就不變暗或不關螢幕
- `AUTO_BRIGHTNESS=0`：關掉光感，亮度鍵改成直接調絕對亮度
- `KBD_FOLLOW_SCREEN=0`：螢幕關掉時不動鍵盤背光
- `ALS_LUX_LOW`／`ALS_LUX_HIGH`／`BRIGHTNESS_LOW`／`BRIGHTNESS_HIGH`：光線對亮度的曲線

### 光感曲線要自己校

預設曲線是通用值，沒有針對 MacBook 的光感實測過。光感在螢幕上緣的鏡頭旁，闔蓋時 daemon 不讀它，`glow status` 的光感欄會顯示「無」。開蓋後在幾種光線下看讀值：

```bash
glow status                  # 「光感」欄位就是平滑後的 lux
```

再依實際讀值調整曲線兩端。讀值一直是 0 或不會變，代表這台的光感驅動沒有作用，請設 `AUTO_BRIGHTNESS=0`。

## 手動指令

```bash
glow status                  # 面板、daemon 狀態、GNOME、上蓋、溫度、風扇
sudo glow screen off         # 立刻熄屏（ssh 不受影響；daemon 在跑時任何按鍵都能叫醒）
sudo glow screen on          # 點亮
sudo glow kbd off            # 關鍵盤背光；on = 50%，也可給 0–100
sudo glow gui on             # 需要桌面時啟動 gdm，daemon 會自動讓出
sudo glow gui off            # 用完停掉，並切回 tty1
sudo glow suspend            # 睡眠（S3），開蓋或按鍵喚醒
sudo glow nap 30             # 睡眠 30 分鐘後自動醒來
sudo glowd --probe           # 列出 daemon 偵測到的硬體
journalctl -u glowd -f       # 看 daemon 的狀態變化紀錄
```

`status`、`screen status`、`kbd status`、`gui status` 不需要 root。

`glow blank <秒>` 只在 daemon 沒在跑時有用；daemon 執行中請改設定檔的 `OFF_AFTER`。

`screen off` 之後 `status` 會顯示 `DPMS：Off`。背光的 sysfs 數值可能不會跟著變，那是 ACPI 那層沒更新，面板實際上已經斷電。

## 睡眠的限制

- 睡眠後 ssh、NetBird 之類的連線全部斷掉，只能開蓋、按鍵，或靠 `nap` 的 RTC 鬧鐘醒來。
- 這類 MacBook 沒有有線網路，Wi-Fi 遠端喚醒（WoWLAN）在 brcmfmac 驅動上能不能用未查證，本專案不依賴它。
- 接電時闔蓋要不要睡眠由 logind 決定，Debian 預設是睡眠。若你希望闔蓋繼續跑，要自己在 `/etc/systemd/logind.conf.d/` 放一個 drop-in 設 `HandleLidSwitchExternalPower=ignore`，本專案不碰。查目前生效值：

```bash
systemd-analyze cat-config systemd/logind.conf | grep -i lid
```

## 測試

```bash
python3 tests/simulate.py
```

用假的 sysfs 檔案與 FIFO 冒充輸入裝置跑 daemon，不需要 root、不碰真的螢幕。涵蓋自動亮度、變暗、關螢幕、按鍵叫醒、亮度鍵、鍵盤背光、偏好存檔與重啟沿用、上蓋、外部關螢幕後叫醒、GNOME 讓出、手動亮度模式、SIGTERM 收尾。

## 移除

```bash
sudo ./uninstall.sh
```

停用並刪除 daemon、設定檔、亮度偏好與 `glow`，拿掉 GRUB 的 `consoleblank` 參數；重開機後主控台恢復永不熄屏。

## 原理備忘

- 亮度鍵在 MacBook 上由內建鍵盤（hid-apple）送出 `KEY_BRIGHTNESSUP`／`KEY_BRIGHTNESSDOWN`；ACPI 的 Video Bus 裝置也宣告這兩個鍵。daemon 兩邊都聽，同一次按鍵 0.15 秒內從不同裝置重複送來只算一次。
- daemon 只讀輸入裝置、不獨占（不做 EVIOCGRAB），所以主控台與 GNOME 照樣收得到按鍵。
- `setterm --blank force|poke` 走的是 TIOCLINUX ioctl，作用對象是 **stdin**。從 ssh 或 tmux 裡直接下會得到 `terminal tmux-256color does not support --blank`，就算加 `--term linux` 只把 stdout 導到 tty1 也會回 `Inappropriate ioctl for device`。正確寫法是 stdin 與 stdout 都接到 `/dev/tty1`（實測結論，setterm 手冊只泛稱「部分選項作用於 stdin」）。
- `force` 熄屏後 kernel 不會因按鍵自動點亮，所以由 daemon 偵測到輸入後下 `poke`。daemon 執行期間會把 kernel 自己的熄屏計時設成 0，避免兩邊打架；結束時還原。
- fbcon 熄屏時 i915 會把 eDP 一起 DPMS Off 並切斷面板電源，所以省電效果等同關螢幕。
