# remarkable_mouse

Use your reMarkable 1, 2 & Pro as a graphics tablet.

Special thanks to [canselcik](https://github.com/canselcik/libremarkable) and [LinusCDE](https://github.com/LinusCDE/rmWacomToMouse) for inspiration.

<img src="photo.gif" width=800>

See also [remarkable_keyboard](https://github.com/Evidlo/remarkable_keyboard) for using reMarkable as a wireless trackpad/keyboard.

**Help wanted**:  reMarkable Pro support is currently buggy (I do not own this device).  Any developers willing to add/fix support should read https://github.com/Evidlo/remarkable_mouse/issues/92#issuecomment-2676482827

# Quick Start

On the host machine with the tablet plugged in via USB:

``` bash
pip install remarkable-mouse
remouse
```

By default, `10.11.99.1` is used as the address.  Find your password in the reMarkable's [settings menu](https://remarkable.guide/guide/access/ssh.html).  On Linux (X11) or Windows, you can use the `--pressure` option for pressure support.

On X11, `--region` may require `python3-tk` or `python3-tkinter`.

## Wayland

Run `remouse` inside your desktop session with write access to `/dev/uinput`.
The Linux evdev backend enables pressure automatically when `WAYLAND_DISPLAY`
is set. Leave the compositor's tablet mapping set to the full desktop.
Monitor numbers start at zero in Wayland output order. The compositor must
support `xdg-output` for logical positions and sizes, including fractional
scaling. Use `--debug` to see the selected monitor and desktop dimensions.

```bash
remouse --monitor 0
remouse --region --mode stretch
```

For `--region`, install `slurp` and drag a rectangle around the drawing area.
This picker requires layer-shell, available on Hyprland and Sway. On GNOME,
use `--monitor` instead. The rectangle stays fixed on screen. Restart after
moving the canvas or changing the display layout.

# Examples

specify monitor, orientation, password

``` bash
remouse --orientation right --mode fit --monitor 1 --password foobar
```

passwordless login

``` bash
ssh-keygen -m PEM -t rsa -f ~/.ssh/remarkable -N ''
ssh-copy-id -i ~/.ssh/remarkable.pub root@10.11.99.1
remouse
```

running with pressure sensitivity (Linux X11)

``` bash
sudo --preserve-env=USER,PATH env remouse --pressure
```

running with pressure sensitivity (Windows)

``` bash
remouse --pressure
```

# Usage

```
usage: remouse [-h] [--debug] [--key PATH] [--use_agent] [--password PASSWORD] [--address ADDRESS] [--mode {fit,fill,stretch}] [--orientation {top,left,right,bottom}] [--monitor NUM] [--region]
               [--threshold THRESH] [--pressure] [--evdev] [--stopui]

use reMarkable tablet as a mouse input

optional arguments:
  -h, --help            show this help message and exit
  --debug               enable debug messages
  --key PATH            ssh private key
  --use_agent           use ssh agent to load keys when not supplying a key or password
  --password PASSWORD   ssh password
  --address ADDRESS     device address
  --mode {fit,fill,stretch}
                        Scale setting. Fit (default): take up the entire tablet, but not necessarily the entire monitor. Fill: take up the entire monitor, but not necessarily the entire tablet. Stretch:
                        take up both the entire tablet and monitor, but don't maintain aspect ratio.
  --orientation {top,left,right,bottom}
                        position of tablet buttons
  --monitor NUM         monitor to output to
  --region              Use a GUI to position the output area. Overrides --monitor
  --threshold THRESH    stylus pressure threshold (default 600)
  --pressure            support pen pressure on Linux (evdev, requires /dev/uinput access) or Windows
  --evdev               (deprecated) alias for --pressure
  --stopui              forcibly stop reMarkable UI while connected (DOES NOT SAVE OPEN DOCUMENTS)
```


# GNOME Integration

When run with `--pressure` on Linux, remarkable_mouse installs [remarkable.tablet](remarkable_mouse/remarkable.tablet) into `/etc/libwacom/` (if libwacom is present) so GNOME Settings shows the reMarkable under *Wacom Tablet* with stylus settings.  Log out and back in after the first run for GNOME to pick it up.  Monitor mapping and orientation are handled by remarkable_mouse, so leave those GNOME settings at their defaults.
