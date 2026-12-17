"""Logical desktop geometry for the Linux evdev backend."""
import subprocess

from screeninfo import Monitor


def get_monitors():
    from pywayland.client import Display
    from pywayland.protocol.wayland import WlOutput
    from pywayland.protocol.xdg_output_unstable_v1 import ZxdgOutputManagerV1

    with Display() as display:
        registry = display.get_registry()
        outputs = []
        manager = None

        def register(registry, name, interface, version):
            nonlocal manager
            if interface == WlOutput.name:
                outputs.append(registry.bind(name, WlOutput, 1))
            elif interface == ZxdgOutputManagerV1.name:
                manager = registry.bind(name, ZxdgOutputManagerV1, 1)

        registry.dispatcher['global'] = register
        display.roundtrip()
        if manager is None:
            raise SystemExit('The Wayland compositor does not support xdg-output')

        # Keep the proxies alive until all logical geometry events arrive.
        logical = [manager.get_xdg_output(output) for output in outputs]
        positions, sizes = {}, {}

        def position(output, x, y):
            positions[output] = (x, y)

        def size(output, width, height):
            sizes[output] = (width, height)

        for output in logical:
            output.dispatcher['logical_position'] = position
            output.dispatcher['logical_size'] = size
        display.roundtrip()
        if not logical or len(positions) != len(logical) or len(sizes) != len(logical):
            raise SystemExit('Could not read the Wayland output layout')
        return [Monitor(*positions[o], *sizes[o]) for o in logical]


def select_region():
    print("Drag a rectangle with the mouse. Press Esc to cancel.", flush=True)
    try:
        result = subprocess.run(
            ['slurp', '-d', '-f', '%x %y %w %h'],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True,
        )
    except FileNotFoundError:
        raise SystemExit('Install slurp to use --region on Wayland') from None
    if result.returncode:
        raise SystemExit(result.returncode)
    try:
        x, y, width, height = map(int, result.stdout.split())
    except ValueError:
        raise SystemExit('Invalid rectangle from slurp') from None
    if width <= 0 or height <= 0:
        raise SystemExit('Drag a rectangle with a nonzero width and height')
    return Monitor(x, y, width, height)


def get_monitor(region, index):
    monitors = get_monitors()
    if not region and not 0 <= index < len(monitors):
        raise SystemExit(f'No active monitor {index}')
    left = min(m.x for m in monitors)
    top = min(m.y for m in monitors)
    width = max(m.x + m.width for m in monitors) - left
    height = max(m.y + m.height for m in monitors) - top
    target = select_region() if region else monitors[index]
    return Monitor(target.x - left, target.y - top, target.width, target.height), (width, height)
