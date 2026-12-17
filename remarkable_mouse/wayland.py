"""Map complete pen reports into the compositor's logical desktop."""
import json
import logging
import os
import subprocess
from typing import NamedTuple

from .evdev import create_local_device

log = logging.getLogger('remouse')


class Rect(NamedTuple):
    x: int
    y: int
    width: int
    height: int


def select_region():
    print("Drag a rectangle with the mouse. Press Esc to cancel.", flush=True)
    try:
        result = subprocess.run(
            ['slurp', '-d', '-f', '%x %y %w %h'],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True,
        )
    except FileNotFoundError:
        raise ValueError('Install slurp to use --region on Wayland') from None
    if result.returncode:
        raise SystemExit(result.returncode)
    values = result.stdout.split()
    if len(values) != 4:
        raise ValueError('Invalid rectangle from slurp')
    rect = Rect(*map(int, values))
    if rect.width <= 0 or rect.height <= 0:
        raise ValueError('Drag a rectangle with a nonzero width and height')
    return rect


def logical_rect(m):
    w, h = m['width'], m['height']
    if m['transform'] % 2:
        w, h = h, w
    return Rect(m['x'], m['y'], round(w / m['scale']), round(h / m['scale']))


def get_target(index, region):
    if os.getenv('SWAYSOCK'):
        outputs = subprocess.check_output(['swaymsg', '-r', '-t', 'get_outputs'])
        monitors = [Rect(**m['rect']) for m in json.loads(outputs) if m['active']]
    else:
        outputs = subprocess.check_output(['hyprctl', '-j', 'monitors'])
        monitors = [logical_rect(m) for m in json.loads(outputs)
                    if m.get('mirrorOf') in (None, '', 'none')]
    if not monitors or (not region and not 0 <= index < len(monitors)):
        raise ValueError(f'No active monitor {index}')
    left = min(m.x for m in monitors)
    top = min(m.y for m in monitors)
    desktop = Rect(left, top, max(m.x + m.width for m in monitors) - left,
                   max(m.y + m.height for m in monitors) - top)
    return (select_region() if region else monitors[index]), desktop


def read_tablet(rm, *, orientation, monitor_num, region, threshold, mode):
    import libevdev

    try:
        rect, desktop = get_target(monitor_num, region)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error

    device = create_local_device(rm, pen_only=True)
    log.info("Wayland pen ready on %s. Target: %s", device.devnode, rect)
    mx, my = rm.pen_x.max, rm.pen_y.max
    x = y = 0
    events = []
    for kind, code, value in rm.get_events():
        if (kind, code) == (3, 0):
            x = value
        elif (kind, code) == (3, 1):
            y = value
        elif (kind, code) == (0, 0):
            # Rotation can swap axes. Map both together at SYN_REPORT.
            px, py = rm.remap(x, y, mx, my, rect.width, rect.height, mode, orientation)
            px = rect.x + min(rect.width - 1, max(0, px))
            py = rect.y + min(rect.height - 1, max(0, py))
            events.extend([
                libevdev.InputEvent(libevdev.EV_ABS.ABS_X,
                                    value=round((px - desktop.x) * mx / desktop.width)),
                libevdev.InputEvent(libevdev.EV_ABS.ABS_Y,
                                    value=round((py - desktop.y) * my / desktop.height)),
                libevdev.InputEvent(libevdev.EV_SYN.SYN_REPORT, value=0),
            ])
            device.send_events(events)
            events = []
        elif kind in (1, 3):
            events.append(libevdev.InputEvent(libevdev.evbit(kind, code), value=value))
