#!/usr/bin/python3
# Simulates glowd with fake sysfs files and a FIFO input device; no root needed. Usage: python3 tests/simulate.py
import json, os, signal, struct, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
DAEMON = os.path.join(HERE, "..", "bin", "glowd")
W = tempfile.mkdtemp(prefix="glowd-test-")
EV = struct.Struct("llHHi")
KEY_A, KEY_DOWN, KEY_UP, KBD_UP, KBD_DOWN = 30, 224, 225, 230, 229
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
    results.append((False, f"{desc} | state={state()} brightness={bright()}"))
    return False


os.makedirs(os.path.join(W, "bl"))
os.makedirs(os.path.join(W, "kbd"))
w("kbd/brightness", 0); w("kbd/max_brightness", 255)
w("bl/brightness", 50); w("bl/max_brightness", 100)
w("lid", "state:      open"); w("dpms", "On")
fifo = os.path.join(W, "ev")
os.mkfifo(fifo)
hold = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)


def key(code, value=1):
    os.write(hold, EV.pack(0, 0, 1, code, value) + EV.pack(0, 0, 0, 0, 0))


def conf(**extra):
    base = dict(SCREEN_DIM_AFTER=2, SCREEN_OFF_AFTER=4, KEYBOARD_OFF_AFTER=4, SCREEN_BACKLIGHT=W + "/bl", LID=W + "/lid",
                PANEL=W + "/dpms", KEYBOARD_BACKLIGHT=W + "/kbd", INPUTS=fifo, STATE_FILE=W + "/state.json", SAVE_FILE=W + "/user.json",
                DM="glowd-test-nonexistent.service", CONTROL_SOCKET=W + "/control")
    base.update(extra)
    w("conf", "\n".join(f"{k}={v}" for k, v in base.items()))


def start():
    logf = open(os.path.join(W, "log"), "a")
    return subprocess.Popen([sys.executable, DAEMON, "-c", W + "/conf", "--dry-run"], stdout=logf, stderr=subprocess.STDOUT)


def logtext():
    return r("log")


def press(code):
    key(code); key(code, 0)


def ctl(what, value):
    """Run the glow-side client (glowd --ctl) and return (exit code, output)."""
    p = subprocess.run([sys.executable, DAEMON, "-c", W + "/conf", "--ctl", what, str(value)], capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()


kbd = lambda: int(r("kbd/brightness"))
saved = lambda: json.loads(r("user.json"))

# 1. Starting brightness, dimming, turning off, waking on key press
conf()
p = start()
wait("Starts at the current backlight level (50%)", lambda: bright() == 50 and state()["state"] == "on", 3)
wait("Dims to 30% of that (15) after 2 s idle", lambda: state()["state"] == "dim" and bright() == 15, 4)
wait("Turns the screen off after 4 s idle (setterm force)", lambda: state()["state"] == "off" and "--blank force" in logtext(), 4)
press(KEY_A)
wait("Any key turns it back on at 50% (setterm poke)", lambda: state()["state"] == "on" and bright() == 50 and "--blank poke" in logtext(), 2)

# 2. Brightness keys
press(KEY_UP); time.sleep(0.2); press(KEY_UP)
wait("Brightness up twice gives 62%", lambda: bright() == 62, 2)
press(KEY_DOWN)
wait("Brightness down once gives 56%", lambda: bright() == 56, 2)
wait("The brightness is saved", lambda: saved()["screen"] == 56, 2)

# 3. Level 0 is no light at all, the same kind of level as any other
wait("glow screen 8 sets 8%", lambda: ctl("screen", 8) == (0, "8") and bright() == 8, 3)
press(KEY_DOWN)
wait("Brightness down from 8% gives 2%", lambda: bright() == 2 and state()["state"] == "on", 2)
press(KEY_UP); time.sleep(0.2)
key(KEY_DOWN); key(KEY_DOWN, 2); key(KEY_DOWN, 0)
wait("Holding F1 goes all the way to 0, which powers the panel off",
     lambda: state()["state"] == "off" and r("dpms") == "Off" and saved()["screen"] == 0, 3)
press(KEY_A)
wait("Other keys don't light a screen at level 0", lambda: (time.sleep(1) or True) and state()["state"] == "off", 3)
press(KEY_DOWN)
wait("Brightness down at 0 stays at 0", lambda: (time.sleep(0.5) or True) and state()["state"] == "off" and saved()["screen"] == 0, 2)
w("dpms", "On")
wait("A panel turned on while the level is 0 is turned off again",
     lambda: r("dpms") == "Off" and "while the brightness is 0" in logtext(), 4)
press(KEY_UP)
wait("Brightness up from 0 gives 6% and lights the screen", lambda: state()["state"] == "on" and bright() == 6, 2)
press(KEY_A)  # reset idle so the keyboard backlight isn't turned off for inactivity in the middle of this check
ctl("keyboard", 30)
wait("glow screen 0 does the same as F1 down to 0", lambda: ctl("screen", 0) == (0, "0") and state()["state"] == "off" and saved()["screen"] == 0, 3)
wait("...and leaves the keyboard backlight at its 30% (77/255)", lambda: (time.sleep(0.5) or True) and kbd() == 77, 2)
ctl("keyboard", 0)
press(KEY_A)
wait("...and other keys don't light it either", lambda: (time.sleep(1) or True) and state()["state"] == "off", 3)
wait("glow screen 40 lights it at 40%", lambda: ctl("screen", 40) == (0, "40") and state()["state"] == "on" and bright() == 40, 3)
ctl("screen", 56)

# 4. Lid
w("lid", "state:      closed")
wait("Closing the lid turns the screen off immediately", lambda: state()["state"] == "off", 2)
press(KEY_A)
wait("Key presses don't turn it on while the lid is closed", lambda: (time.sleep(1.5) or True) and state()["state"] == "off", 3)
w("lid", "state:      open")
wait("Opening the lid turns it on", lambda: state()["state"] == "on", 3)

# 5. Panel turned off or on by something else
w("dpms", "Off")
before = logtext().count("--blank poke")
press(KEY_A)
wait("A key press turns on a panel that was turned off externally", lambda: logtext().count("--blank poke") > before, 2)
w("dpms", "On")
w("lid", "state:      closed")
wait("Closing the lid again turns the screen off", lambda: state()["state"] == "off", 2)
w("dpms", "On")
wait("A panel turned on while the lid is closed is turned off again within 2 s",
     lambda: r("dpms") == "Off" and "Panel turned on while the lid is closed" in logtext(), 4)
w("lid", "state:      open")
wait("Opening the lid turns it on", lambda: state()["state"] == "on", 3)
wait("Idle turns the screen off again", lambda: state()["state"] == "off", 6)
w("dpms", "On")
wait("A panel turned on externally with the lid open counts as activity",
     lambda: state()["state"] == "on" and "Panel turned on externally" in logtext(), 4)

# 6. Keyboard backlight keys: F5/F6 adjust a remembered level that follows the screen
press(KBD_UP); time.sleep(0.2); press(KBD_UP)
wait("Keyboard backlight up twice gives 12% (31/255)", lambda: kbd() == 31, 2)
press(KBD_DOWN)
wait("Keyboard backlight down once gives 6% (15/255)", lambda: kbd() == 15, 2)
wait("The keyboard level is saved", lambda: saved()["keyboard"] == 6, 2)
wait("Keyboard backlight goes off with the screen", lambda: state()["state"] == "off" and kbd() == 0, 6)
press(KEY_A)
wait("Keyboard backlight comes back at 6% with the screen", lambda: state()["state"] == "on" and kbd() == 15, 2)
press(KBD_DOWN)
wait("Keyboard backlight down from 6% reaches 0 (off)", lambda: kbd() == 0 and saved()["keyboard"] == 0, 2)

# 7. glow screen / glow keyboard go through the control socket and take only numbers
wait("glow screen 70 sets and reports 70%", lambda: ctl("screen", 70) == (0, "70") and bright() == 70, 3)
wait("The new brightness is saved", lambda: saved()["screen"] == 70, 2)
wait("glow screen 2 sets 2%", lambda: ctl("screen", 2) == (0, "2") and bright() == 2, 3)
ctl("screen", 70)
wait("glow screen 101 is rejected", lambda: ctl("screen", 101)[0] == 1 and bright() == 70, 3)
wait("glow screen up is rejected (numbers only)", lambda: ctl("screen", "up")[0] == 1, 3)
wait("glow keyboard on is rejected (numbers only)", lambda: ctl("keyboard", "on")[0] == 1, 3)
wait("glow keyboard 40 sets 40% (102/255)", lambda: ctl("keyboard", 40) == (0, "40") and kbd() == 102, 3)
wait("glow keyboard 0 turns it off", lambda: ctl("keyboard", 0) == (0, "0") and kbd() == 0, 3)
wait("Screen turns off while the keyboard backlight is off", lambda: state()["state"] == "off", 6)
press(KEY_A)
wait("A keyboard backlight set to 0 stays off when the screen comes back",
     lambda: state()["state"] == "on" and (time.sleep(0.5) or True) and kbd() == 0, 3)
wait("Screen is off again", lambda: state()["state"] == "off", 6)
wait("glow screen 40 while the screen is off turns it on at 40%",
     lambda: ctl("screen", 40) == (0, "40") and state()["state"] == "on" and bright() == 40, 3)
ctl("keyboard", 40)

# 8. SIGTERM cleanup
p.send_signal(signal.SIGTERM)
wait("SIGTERM exits cleanly (exit 0)", lambda: p.poll() == 0, 3)
wait("Hands the blank timer back to the kernel (setterm --blank 5)", lambda: "--blank 5" in logtext(), 1)
wait("Removes the state file and control socket on exit",
     lambda: not os.path.exists(os.path.join(W, "state.json")) and not os.path.exists(os.path.join(W, "control")), 1)
wait("glow commands report that glowd is not reachable (exit 3)", lambda: ctl("screen", 50)[0] == 3, 3)

# 9. Both levels survive a restart
w("bl/brightness", 20); w("kbd/brightness", 0)
p = start()
wait("Restores the saved 40% brightness after a restart", lambda: state()["screen"] == 40 and bright() == 40, 4)
wait("Restores the saved 40% keyboard backlight after a restart", lambda: kbd() == 102, 4)
p.send_signal(signal.SIGTERM); p.wait(3)
w("user.json", json.dumps({"screen": 0, "keyboard": 40})); w("dpms", "On")
p = start()
wait("A saved level of 0 keeps the screen dark after a restart", lambda: state()["state"] == "off" and r("dpms") == "Off", 4)
wait("...while the keyboard backlight stays at its own 40% level", lambda: kbd() == 102, 2)
wait("...until idle turns the keyboard backlight off too", lambda: kbd() == 0, 6)
press(KEY_A)
wait("Input brings the keyboard backlight back while the screen stays dark at level 0",
     lambda: kbd() == 102 and state()["state"] == "off" and r("dpms") == "Off", 3)
press(KBD_DOWN)
wait("F5 adjusts the keyboard backlight while the screen is at level 0 (40% -> 34%)", lambda: kbd() == 87, 2)
p.send_signal(signal.SIGTERM); p.wait(3)
wait("Exiting at level 0 leaves the screen dark", lambda: r("dpms") == "Off", 2)
w("user.json", json.dumps({"screen": 40, "keyboard": 40}))

# 10. Step aside while GNOME is running: systemd-journald, which is always running, stands in for the DM
w("bl/brightness", 50)
w("user.json", json.dumps({"screen": 50, "keyboard": 0}))
conf(DM="systemd-journald.service")
p = start()
wait("State is paused while the DM is running", lambda: state()["state"] == "paused", 4)
time.sleep(5)
wait("While paused, idle time changes neither brightness nor screen", lambda: bright() == 50 and state()["state"] == "paused", 1)
press(KEY_UP)
wait("While paused, brightness keys are ignored", lambda: (time.sleep(0.5) or True) and bright() == 50, 2)
wait("While paused, glow screen is rejected", lambda: ctl("screen", 80)[0] == 1 and bright() == 50, 3)
p.send_signal(signal.SIGTERM); p.wait(3)

# 11. SCREEN_DIM_AFTER/SCREEN_OFF_AFTER = 0 disable dimming and turning off
conf(SCREEN_DIM_AFTER=0, SCREEN_OFF_AFTER=0)
p = start()
time.sleep(3)
wait("With SCREEN_DIM_AFTER/SCREEN_OFF_AFTER = 0 the screen never dims", lambda: state()["state"] == "on", 1)
p.send_signal(signal.SIGTERM); p.wait(3)

# 11b. The keyboard backlight has its own inactivity timeout, like macOS
w("user.json", json.dumps({"screen": 50, "keyboard": 40})); w("kbd/brightness", 0)
conf(SCREEN_DIM_AFTER=0, SCREEN_OFF_AFTER=0, KEYBOARD_OFF_AFTER=1)
p = start()
wait("Keyboard backlight starts at its saved 40% (102/255)", lambda: kbd() == 102, 3)
wait("...and turns off after 1 s idle while the screen stays on", lambda: kbd() == 0 and state()["state"] == "on", 4)
press(KBD_UP)
wait("The first F6 press only brings it back at 40%", lambda: kbd() == 102 and saved()["keyboard"] == 40, 2)
press(KBD_UP)
wait("The next press adjusts it (46%, 117/255)", lambda: kbd() == 117, 2)
p.send_signal(signal.SIGTERM); p.wait(3)
conf(SCREEN_DIM_AFTER=0, SCREEN_OFF_AFTER=0, KEYBOARD_OFF_AFTER=0)
p = start()
time.sleep(3)
wait("With KEYBOARD_OFF_AFTER = 0 it never turns off for inactivity", lambda: kbd() == 117, 1)
w("lid", "state:      closed")
wait("...but it still turns off when the lid closes", lambda: kbd() == 0, 3)
w("lid", "state:      open")
wait("...and comes back when the lid opens", lambda: kbd() == 117, 3)
p.send_signal(signal.SIGTERM); p.wait(3)

# 11c. Reloading (SIGHUP, which systemctl reload sends) applies new settings without a restart
w("user.json", json.dumps({"screen": 50, "keyboard": 40}))
conf(SCREEN_DIM_AFTER=0, SCREEN_OFF_AFTER=60, KEYBOARD_OFF_AFTER=0)
p = start()
wait("Screen is on with a 60 s timeout", lambda: state()["state"] == "on", 3)
conf(SCREEN_DIM_AFTER=0, SCREEN_OFF_AFTER=2, KEYBOARD_OFF_AFTER=0)
p.send_signal(signal.SIGHUP)
wait("After a reload the new 2 s SCREEN_OFF_AFTER turns the screen off",
     lambda: state()["state"] == "off" and "Reloaded configuration" in logtext(), 6)
conf(SCREEN_DIM_AFTER=0, SCREEN_OFF_AFTER=2, KEYBOARD_OFF_AFTER=0, SCREEN_STEP="abc")
p.send_signal(signal.SIGHUP)
wait("A reload with an invalid file is logged and glowd keeps running",
     lambda: "Not reloading" in logtext() and p.poll() is None, 4)
p.send_signal(signal.SIGTERM); p.wait(3)


def get(key):
    return subprocess.run([sys.executable, DAEMON, "-c", W + "/conf", "--get", key], capture_output=True, text=True).stdout.strip()


conf(KEYBOARD_OFF_AFTER=7)
wait("glowd --get prints a value from the file", lambda: get("KEYBOARD_OFF_AFTER") == "7", 3)
wait("glowd --get prints the default for a setting not in the file", lambda: get("SCREEN_DIM_PERCENT") == "30", 3)

# 12. A configuration error must exit with 78 (so systemd doesn't restart it endlessly)
for bad, desc in ((dict(SCREEN_DIM_AFTER="abc"), "SCREEN_DIM_AFTER that isn't a number"), (dict(SCREEN_STEP="nan"), "SCREEN_STEP = nan"),
                  (dict(SCREEN_STEP=0), "SCREEN_STEP = 0"), (dict(KEYBOARD_STEP=-1), "A negative KEYBOARD_STEP"),
                  (dict(SCREEN_STEP=150), "SCREEN_STEP above 100")):
    conf(**bad)
    p = start()
    wait(f"{desc} exits with 78", lambda: p.poll() == 78, 3)

# 13. A corrupt preferences file or an unwritable backlight must not crash the daemon
w("user.json", "[1]")
os.chmod(os.path.join(W, "bl/brightness"), 0o444)
conf()
p = start()
time.sleep(3)
wait("Keeps running with a corrupt preferences file and a read-only backlight",
     lambda: p.poll() is None and "Failed to write backlight" in logtext(), 2)
os.chmod(os.path.join(W, "bl/brightness"), 0o644)
press(KEY_A)
wait("Writes the backlight again once it is writable",
     lambda: state()["applied"] is not None and bright() == round(state()["applied"]), 4)
p.send_signal(signal.SIGTERM); p.wait(3)

ok = sum(1 for good, _ in results if good)
for good, desc in results:
    print(("PASS " if good else "FAIL ") + desc)
print(f"{ok}/{len(results)} passed; work dir {W}")
sys.exit(0 if ok == len(results) else 1)
