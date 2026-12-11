# glowd

Makes an old MacBook that runs Debian as a text-mode server treat its screen the way a laptop should: dim when idle, then turn off; wake on any key; turn off when the lid closes; working brightness and keyboard backlight keys. If a GNOME desktop is running, glowd steps aside and lets it manage the screen.

## Background

Debian's text console never blanks by default (kernel parameter `consoleblank=0`). On a machine with no desktop running, it sits at the tty1 login prompt with the panel lit indefinitely. With the lid closed, the heat stays trapped inside, and even an idle CPU can run above 60°C (the machine this was built on is set not to suspend when the lid closes); with the panel off, the same machine idles around 48°C.

In text mode, nothing handles the brightness or keyboard backlight keys either.

## Components

| Component | Purpose |
|---|---|
| `glowd` | Daemon, run as a systemd service. Dims and turns off the screen when idle, wakes it on input or when the lid opens, turns it off when the lid closes, and handles the brightness and keyboard backlight keys |
| `glow` | Manual commands: screen on/off and brightness, keyboard backlight, status, suspend |
| GRUB `consoleblank=300` | Fallback. While glowd isn't running (early boot, stopped, crashed), the kernel blanks the console after 5 minutes of inactivity |

`glowd` uses only the Python standard library and reads `/dev/input/event*` and sysfs directly; no extra packages are needed.

Developed on a MacBookPro11,4 (mid-2015 15-inch, Iris Pro) running Debian 13 with kernel 6.12. Other MacBooks with Intel graphics should work as is; models with NVIDIA or AMD discrete graphics are untested.

## Install

```bash
git clone git@github.com:PinLin/glowd.git && cd glowd
sudo ./install.sh
```

`install.sh`:

- Installs `glow` to `/usr/local/bin` and `glowd` to `/usr/local/sbin`
- On the first run, backs up `/etc/default/grub` as `grub.bak-glowd`, adds `consoleblank=300` to `GRUB_CMDLINE_LINUX_DEFAULT`, and runs `update-grub`
- Installs `/etc/glowd.conf` (an existing one is kept, and any settings new in this version are appended to it) and the systemd service, enables it at boot and starts it
- Finally, prints the backlight, lid, keyboard backlight and input devices glowd detected
- Stops with an error if any step doesn't actually succeed

Safe to re-run; to update, pull and run it again.

## What glowd does

| Situation | Result |
|---|---|
| Idle for `DIM_AFTER` seconds (default 120) | Fades to `DIM_PERCENT`% of the current brightness (default 30%) |
| Idle for `OFF_AFTER` seconds (default 300) | Turns the screen off (the panel is powered down, not just blacked out) |
| Any key, trackpad or mouse input | Turns the screen back on at its previous brightness |
| Lid closed | Turns the screen off immediately; while it is closed, keys on an external keyboard won't wake it |
| Lid opened | Counts as activity and turns the screen on |
| Brightness keys (F1/F2) | `SCREEN_STEP`% per press (default 6%), never below `SCREEN_MIN`% (default 3%) |
| Keyboard backlight keys (F5/F6) | `KEYBOARD_STEP`% per press (default 6%), never below `KEYBOARD_MIN`% (default 0%) |
| Screen turns off / back on | The keyboard backlight turns off / comes back at its remembered level |
| Panel turned on by something else while the lid is closed | Turned off again within 2 seconds |
| Panel turned on by something else with the lid open | Counts as activity |
| Resume from suspend | Counts as activity; brightness is reapplied |
| Invalid configuration | Logs which setting is wrong and does not restart; see `journalctl -u glowd` |
| GNOME (gdm) running | glowd pauses entirely and leaves idle handling and the keys to GNOME; it resumes when gdm stops |
| glowd stopped | Turns the screen on, restores brightness and hands blanking back to the kernel |

The key press that wakes the screen is still delivered to the console. At a login prompt, a letter key will show up in the username field; waking it with Shift or the trackpad avoids that.

## Configuration

Edit `/etc/glowd.conf`, then restart the service:

```bash
sudo nano /etc/glowd.conf
sudo systemctl restart glowd
```

Every setting in the file is documented there. The most useful ones:

- `DIM_AFTER`, `OFF_AFTER`: set to 0 to never dim or never turn off
- `SCREEN_STEP`, `KEYBOARD_STEP`: how much each key press or `up`/`down` changes the screen or keyboard level
- `SCREEN_MIN`: set to 0 to let the screen reach the hardware minimum (check by eye whether 0 turns the backlight off completely on your machine)
- `KEYBOARD_FOLLOW_SCREEN=0`: keep the keyboard backlight at its remembered level while the screen is off

## Manual commands

```bash
glow status                  # panel, glowd state, brightness, keyboard backlight, lid, temperatures, fans
glow screen                  # screen state and brightness
sudo glow screen 70          # screen brightness to 70%; also up or down
sudo glow screen off         # turn the screen off now (ssh is unaffected; any key wakes it while glowd is running)
sudo glow screen on          # turn it on
sudo glow keyboard 30        # keyboard backlight to 30%; also up, down, on (the last level) or off
sudo glow suspend            # suspend (S3); wake it by opening the lid or pressing a key
sudo glow nap 30             # suspend and wake automatically after 30 minutes
sudo glowd --probe           # list the hardware glowd detects
journalctl -u glowd -f       # follow glowd's state changes
```

The screen and the keyboard backlight work the same way. The keys and `glow screen <level>`/`glow keyboard <level>` all change a level that glowd remembers across reboots; glowd applies it whenever the screen is on. Run without a value, `glow screen` and `glow keyboard` just show the current state, which doesn't need root; neither does `glow status`.

The one difference is `off`: `glow screen off` turns the screen off for now (any input brings it back at the remembered brightness), while `glow keyboard off` sets the keyboard level to 0 until you change it.

If glowd isn't running, a number given to `glow screen` or `glow keyboard` (or `on`/`off` for the keyboard) is written to the hardware directly, with a note that it won't be remembered.

`glow blank <seconds>` only works while glowd isn't running; while it is, change `OFF_AFTER` in the configuration file instead.

After `screen off`, `status` shows `DPMS: Off`. The backlight value in sysfs may not change; that is just the ACPI layer not updating, and the panel is in fact powered down.

Suspending drops ssh and any VPN connections. The machine wakes only when you open the lid or press a key, or when the RTC alarm set by `nap` fires.

## Tests

```bash
python3 tests/simulate.py
```

Runs glowd against fake sysfs files with a FIFO standing in for the input devices; it needs no root and never touches the real screen. It covers dimming, turning off, waking on input, the brightness and keyboard backlight keys and their lower limits, `glow screen`/`glow keyboard` through the control socket, saving and restoring both levels across restarts, the lid, panels turned off or on by something else, stepping aside for GNOME, SIGTERM cleanup, and error handling.

## Uninstall

```bash
sudo ./uninstall.sh
```

Disables and removes the daemon, its configuration, the saved brightness and keyboard levels, and `glow`, and removes `consoleblank` from GRUB; after a reboot the console goes back to never blanking.

## Implementation notes

- On a MacBook, the brightness keys come from the built-in keyboard (hid-apple) as `KEY_BRIGHTNESSUP`/`KEY_BRIGHTNESSDOWN`, and the ACPI Video Bus device advertises the same two keys. glowd listens to both and counts a press that arrives from both devices within 0.15 seconds only once.
- glowd only reads the input devices and never grabs them (no `EVIOCGRAB`), so the console and GNOME still receive every key.
- `setterm --blank force|poke` uses the TIOCLINUX ioctl, which acts on **stdin**. Run directly from ssh or tmux it fails with `terminal tmux-256color does not support --blank`, and even with `--term linux` and only stdout redirected to tty1 it returns `Inappropriate ioctl for device`. Both stdin and stdout have to point at `/dev/tty1`. (This was found by testing; the setterm man page only says vaguely that some options act on stdin.)
- After a `force` blank the kernel won't unblank on a key press, so glowd issues `poke` when it sees input. While running, glowd sets the kernel's own blank timer to 0 so the two don't fight, and restores it on exit.
- When fbcon blanks, i915 also puts the eDP output into DPMS Off and powers the panel down, so the power saving is the same as turning the screen off.
- `glow screen <level>`/`glow keyboard` talk to glowd through a Unix socket at `/run/glowd/control` (mode 0600, so only root can change settings) via `glowd --ctl`. glowd owns both levels; writing the backlight directly while it runs would be undone the next time it dims or wakes the screen. The exception is GNOME: when glowd takes over again after the desktop stops, it keeps the keyboard backlight level the desktop left.
