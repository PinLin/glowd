# glowd

Makes an old MacBook that runs Debian as a text-mode server treat its screen the way a laptop should: dim when idle, then turn off; wake on any key; turn off when the lid closes; working brightness and keyboard backlight keys. If a GNOME desktop is running, glowd steps aside and lets it manage the screen.

## Background

Debian's text console never blanks by default (kernel parameter `consoleblank=0`). On a machine with no desktop running, it sits at the tty1 login prompt with the panel lit indefinitely. With the lid closed, the heat stays trapped inside, and even an idle CPU can run above 60°C (the machine this was built on is set not to suspend when the lid closes); with the panel off, the same machine idles around 48°C.

In text mode, nothing handles the brightness or keyboard backlight keys either.

## Components

| Component | Purpose |
|---|---|
| `glowd` | Daemon, run as a systemd service. Dims and turns off the screen when idle, wakes it on input or when the lid opens, turns it off when the lid closes, and handles the brightness and keyboard backlight keys |
| `glow` | Manual commands: turn the screen off or on, set the keyboard backlight, show status, suspend |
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
| Brightness keys (F1/F2) | `KEY_STEP`% per press (default 6%), never below `MIN_BRIGHTNESS`%; the level is remembered |
| Keyboard backlight keys (F5/F6) | `KBD_STEP`% per press (default 10%) |
| Screen turns off / back on | The keyboard backlight turns off / is restored with it; if you change it in between, your setting wins |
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
- `MIN_BRIGHTNESS`: set to 0 to let the keys reach the hardware minimum (check by eye whether 0 turns the backlight off completely on your machine)
- `KBD_FOLLOW_SCREEN=0`: leave the keyboard backlight alone when the screen turns off

## Manual commands

```bash
glow status                  # panel, glowd state, keyboard backlight, lid, temperatures, fans
sudo glow screen off         # turn the screen off now (ssh is unaffected; any key wakes it while glowd is running)
sudo glow screen on          # turn it on
sudo glow kbd off            # keyboard backlight off; on = 50%, or give 0-100
sudo glow suspend            # suspend (S3); wake it by opening the lid or pressing a key
sudo glow nap 30             # suspend and wake automatically after 30 minutes
sudo glowd --probe           # list the hardware glowd detects
journalctl -u glowd -f       # follow glowd's state changes
```

`status`, `screen status` and `kbd status` don't need root.

`glow blank <seconds>` only works while glowd isn't running; while it is, change `OFF_AFTER` in the configuration file instead.

After `screen off`, `status` shows `DPMS: Off`. The backlight value in sysfs may not change; that is just the ACPI layer not updating, and the panel is in fact powered down.

Suspending drops ssh and any VPN connections. The machine wakes only when you open the lid or press a key, or when the RTC alarm set by `nap` fires.

## Tests

```bash
python3 tests/simulate.py
```

Runs glowd against fake sysfs files with a FIFO standing in for the input devices; it needs no root and never touches the real screen. It covers dimming, turning off, waking on input, brightness keys and their lower limit, keyboard backlight, saving and restoring the brightness across restarts, the lid, panels turned off or on by something else, stepping aside for GNOME, SIGTERM cleanup, and error handling.

## Uninstall

```bash
sudo ./uninstall.sh
```

Disables and removes the daemon, its configuration, the saved brightness and `glow`, and removes `consoleblank` from GRUB; after a reboot the console goes back to never blanking.

## Implementation notes

- On a MacBook, the brightness keys come from the built-in keyboard (hid-apple) as `KEY_BRIGHTNESSUP`/`KEY_BRIGHTNESSDOWN`, and the ACPI Video Bus device advertises the same two keys. glowd listens to both and counts a press that arrives from both devices within 0.15 seconds only once.
- glowd only reads the input devices and never grabs them (no `EVIOCGRAB`), so the console and GNOME still receive every key.
- `setterm --blank force|poke` uses the TIOCLINUX ioctl, which acts on **stdin**. Run directly from ssh or tmux it fails with `terminal tmux-256color does not support --blank`, and even with `--term linux` and only stdout redirected to tty1 it returns `Inappropriate ioctl for device`. Both stdin and stdout have to point at `/dev/tty1`. (This was found by testing; the setterm man page only says vaguely that some options act on stdin.)
- After a `force` blank the kernel won't unblank on a key press, so glowd issues `poke` when it sees input. While running, glowd sets the kernel's own blank timer to 0 so the two don't fight, and restores it on exit.
- When fbcon blanks, i915 also puts the eDP output into DPMS Off and powers the panel down, so the power saving is the same as turning the screen off.
