#!/usr/bin/python3
# 以假的 sysfs 檔案與 FIFO 輸入裝置模擬 glowd，不需要 root。用法：python3 tests/simulate.py
import json, os, signal, struct, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
DAEMON = os.path.join(HERE, "..", "bin", "glowd")
W = tempfile.mkdtemp(prefix="glowd-test-")
EV = struct.Struct("llHHi")
KEY_A, KEY_UP, KBD_UP, KBD_DOWN = 30, 225, 230, 229
results = []


def w(p, v):
    with open(os.path.join(W, p), "w") as f:
        f.write(str(v))


def r(p):
    with open(os.path.join(W, p)) as f:
        return f.read().strip()


def state():
    try:
        return json.loads(r("state.json"))
    except (OSError, ValueError):
        return {}


def bright():
    return int(r("bl/brightness"))


def wait(desc, cond, timeout):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if cond():
                results.append((True, desc))
                return True
        except Exception:
            pass
        time.sleep(0.1)
    results.append((False, f"{desc}｜state={state()} brightness={bright()}"))
    return False


os.makedirs(os.path.join(W, "bl"))
os.makedirs(os.path.join(W, "kbd"))
w("kbd/brightness", 0); w("kbd/max_brightness", 255)
w("bl/brightness", 93); w("bl/max_brightness", 100); w("als", 200)
w("lid", "state:      open"); w("dpms", "On")
fifo = os.path.join(W, "ev")
os.mkfifo(fifo)
hold = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)


def key(code, value=1):
    os.write(hold, EV.pack(0, 0, 1, code, value) + EV.pack(0, 0, 0, 0, 0))


def conf(**extra):
    base = dict(DIM_AFTER=2, OFF_AFTER=4, BACKLIGHT=W + "/bl", ALS=W + "/als", LID=W + "/lid",
                PANEL=W + "/dpms", KBD_BACKLIGHT=W + "/kbd", INPUTS=fifo, STATE_FILE=W + "/state.json", SAVE_FILE=W + "/user.json",
                DM="glowd-test-nonexistent.service")
    base.update(extra)
    w("conf", "\n".join(f"{k}={v}" for k, v in base.items()))


def start():
    logf = open(os.path.join(W, "log"), "a")
    return subprocess.Popen([sys.executable, DAEMON, "-c", W + "/conf", "--dry-run"], stdout=logf, stderr=subprocess.STDOUT)


def logtext():
    return r("log")


# 1. 自動亮度、變暗、關螢幕、按鍵叫醒
conf()
p = start()
wait("啟動後依光感 200 lux 設成約 72%", lambda: 71 <= bright() <= 73 and state()["state"] == "on", 3)
wait("閒置 2 秒變暗成約 22%", lambda: state()["state"] == "dim" and 21 <= bright() <= 23, 4)
wait("閒置 4 秒關螢幕（setterm force）", lambda: state()["state"] == "off" and "--blank force" in logtext(), 4)
key(KEY_A); key(KEY_A, 0)
wait("按任意鍵亮回約 72%（setterm poke）", lambda: state()["state"] == "on" and 71 <= bright() <= 73 and "--blank poke" in logtext(), 2)
key(KEY_UP); key(KEY_UP, 0); time.sleep(0.2); key(KEY_UP); key(KEY_UP, 0)
wait("亮度鍵上兩下變約 84%", lambda: 83 <= bright() <= 85, 2)
wait("偏好已存檔（offset 約 +12）", lambda: 11 <= json.loads(r("user.json"))["offset"] <= 13, 2)
w("als", 5)
wait("環境變暗到 5 lux 後目標降到約 22%（10%＋偏好 12%）", lambda: 21 <= state()["target"] <= 23, 25)

# 2. 上蓋
w("lid", "state:      closed")
wait("闔蓋立刻關螢幕", lambda: state()["state"] == "off", 2)
key(KEY_A); key(KEY_A, 0)
wait("闔蓋時按鍵不會亮", lambda: (time.sleep(1.5) or True) and state()["state"] == "off", 3)
w("lid", "state:      open")
wait("開蓋就亮", lambda: state()["state"] == "on", 3)

# 3. 外部關掉面板（glow screen off）後，按鍵也能叫醒
w("dpms", "Off")
before = logtext().count("--blank poke")
key(KEY_A); key(KEY_A, 0)
wait("面板被外部關掉時按鍵重新點亮", lambda: logtext().count("--blank poke") > before, 2)
w("dpms", "On")

# 3b. 闔蓋時面板被別人點亮要關回去；未闔蓋時被點亮視同使用中
w("lid", "state:      closed")
wait("闔蓋後關螢幕", lambda: state()["state"] == "off", 2)
w("dpms", "On")
wait("闔蓋中面板被外部點亮，2 秒內重新關閉", lambda: r("dpms") == "Off" and "闔蓋中面板被點亮" in logtext(), 4)
w("lid", "state:      open")
wait("開蓋就亮", lambda: state()["state"] == "on", 3)
wait("閒置後再次關螢幕", lambda: state()["state"] == "off", 6)
w("dpms", "On")
wait("未闔蓋時面板被外部點亮，視同使用中", lambda: state()["state"] == "on" and "面板被外部點亮" in logtext(), 4)

# 3c. 鍵盤背光：F5／F6 調整，螢幕關時一起關、亮回時恢復，手動關掉的不會被打開
kbd = lambda: int(r("kbd/brightness"))
key(KBD_UP); key(KBD_UP, 0); time.sleep(0.2); key(KBD_UP); key(KBD_UP, 0)
wait("鍵盤背光鍵上兩下變 20%（51/255）", lambda: kbd() == 51, 2)
key(KBD_DOWN); key(KBD_DOWN, 0)
wait("鍵盤背光鍵下一下變 10%（26/255）", lambda: kbd() == 26, 2)
wait("螢幕關掉時鍵盤背光一起關", lambda: state()["state"] == "off" and kbd() == 0, 6)
key(KEY_A); key(KEY_A, 0)
wait("螢幕亮回時鍵盤背光恢復 10%", lambda: state()["state"] == "on" and kbd() == 26, 2)
w("kbd/brightness", 0)
wait("手動關掉鍵盤背光後螢幕再次關掉", lambda: state()["state"] == "off", 6)
key(KEY_A); key(KEY_A, 0)
wait("螢幕亮回時不會打開手動關掉的鍵盤背光", lambda: state()["state"] == "on" and (time.sleep(0.5) or True) and kbd() == 0, 3)

# 4. SIGTERM 收尾
p.send_signal(signal.SIGTERM)
wait("SIGTERM 正常結束（exit 0）", lambda: p.poll() == 0, 3)
wait("結束時還原 kernel 熄屏計時（setterm --blank 5）", lambda: "--blank 5" in logtext(), 1)
wait("結束後刪掉狀態檔", lambda: not os.path.exists(os.path.join(W, "state.json")), 1)

# 5. 重啟後記得偏好
p = start()
wait("重啟後沿用偏好，目標約 22%", lambda: 21 <= state()["target"] <= 23 and 21 <= bright() <= 23, 4)
p.send_signal(signal.SIGTERM); p.wait(3)

# 6. GNOME 執行中要讓出：用一定在跑的 systemd-journald 冒充 DM
w("bl/brightness", 50)
conf(DM="systemd-journald.service")
p = start()
wait("DM 執行中時狀態為 paused", lambda: state()["state"] == "paused", 4)
time.sleep(5)
wait("paused 期間閒置也不動亮度、不關螢幕", lambda: bright() == 50 and state()["state"] == "paused", 1)
key(KEY_UP); key(KEY_UP, 0)
wait("paused 期間亮度鍵不處理", lambda: (time.sleep(0.5) or True) and bright() == 50, 2)
p.send_signal(signal.SIGTERM); p.wait(3)

# 7. 關掉自動亮度時亮度鍵調絕對值
os.remove(os.path.join(W, "user.json"))
w("bl/brightness", 40)
conf(AUTO_BRIGHTNESS=0, DIM_AFTER=0, OFF_AFTER=0)
p = start()
wait("手動模式沿用目前亮度 40%", lambda: state()["target"] == 40 and bright() == 40, 3)
key(KEY_UP); key(KEY_UP, 0)
wait("手動模式亮度鍵 +6 變 46%", lambda: bright() == 46, 2)
time.sleep(3)
wait("DIM_AFTER/OFF_AFTER = 0 時永不變暗", lambda: state()["state"] == "on", 1)
p.send_signal(signal.SIGTERM); p.wait(3)

# 8. 設定錯誤要以 78 結束（systemd 不會無限重啟）
conf(ALS_LUX_HIGH=5, ALS_LUX_LOW=5)
p = start()
wait("ALS_LUX_HIGH 等於 LOW 時以 78 結束", lambda: p.poll() == 78, 3)
conf(DIM_AFTER="abc")
p = start()
wait("DIM_AFTER 不是數字時以 78 結束", lambda: p.poll() == 78, 3)

# 9. 存檔內容損毀、背光寫不進去都不能讓 daemon 掛掉
w("user.json", "[1]")
os.chmod(os.path.join(W, "bl/brightness"), 0o444)
conf()
p = start()
time.sleep(3)
wait("存檔損毀＋背光唯讀時 daemon 仍在跑", lambda: p.poll() is None and "寫入背光失敗" in logtext(), 2)
os.chmod(os.path.join(W, "bl/brightness"), 0o644)
key(KEY_A); key(KEY_A, 0)
wait("背光恢復可寫後照常寫入", lambda: state()["applied"] is not None and bright() == round(state()["applied"]), 4)
p.send_signal(signal.SIGTERM); p.wait(3)

ok = sum(1 for good, _ in results if good)
for good, desc in results:
    print(("PASS " if good else "FAIL ") + desc)
print(f"{ok}/{len(results)} 通過；工作目錄 {W}")
sys.exit(0 if ok == len(results) else 1)
