import logging
import pathlib
import shutil

from .common import get_monitor

logging.basicConfig(format='%(message)s')
log = logging.getLogger('remouse')

def install_libwacom_file():
    """Install remarkable.tablet so GNOME recognizes the virtual pen as a tablet

    Only installs if libwacom is present and the file isn't installed already.
    Failure is logged and otherwise ignored since the file is optional.
    """
    src = pathlib.Path(__file__).with_name('remarkable.tablet')
    dest = pathlib.Path('/etc/libwacom/remarkable.tablet')
    if not pathlib.Path('/usr/share/libwacom').exists() or dest.exists():
        return
    try:
        dest.parent.mkdir(exist_ok=True)
        shutil.copy(src, dest)
        log.info(f"Installed {dest}.  Log out and back in for GNOME to detect the tablet")
    except OSError as e:
        log.debug(f"Could not install {dest}: {e}")

def create_local_device(rm):
    """
    Create a virtual input device on this host that has the same
    characteristics as a Wacom tablet.

    Returns:
        virtual input device
    """
    import libevdev
    device = libevdev.Device()

    # Set device properties to emulate those of Wacom tablets
    device.name = 'reMarkable pen'

    device.id = {
        'bustype': 0x03, # usb
        'vendor': 0x056a, # wacom
        'product': 0x0004, # matched by remarkable.tablet, unused by real Wacom devices
        'version': 54
    }

    # Enable buttons supported by the digitizer
    device.enable(libevdev.EV_KEY.BTN_TOOL_PEN)
    device.enable(libevdev.EV_KEY.BTN_TOOL_RUBBER)
    device.enable(libevdev.EV_KEY.BTN_TOUCH)
    device.enable(libevdev.EV_KEY.BTN_STYLUS)
    device.enable(libevdev.EV_KEY.BTN_STYLUS2)
    device.enable(libevdev.EV_KEY.BTN_0)
    device.enable(libevdev.EV_KEY.BTN_1)
    device.enable(libevdev.EV_KEY.BTN_2)

    # Unused multitouch axes make libinput report the pen at (0, 0).
    inputs = (
        (libevdev.EV_ABS.ABS_X, *rm.pen_x), # cyttps5_mt driver
        (libevdev.EV_ABS.ABS_Y, *rm.pen_y), # cyttsp5_mt
        (libevdev.EV_ABS.ABS_PRESSURE, *rm.pen_pressure),
        (libevdev.EV_ABS.ABS_DISTANCE, *rm.pen_distance),
        (libevdev.EV_ABS.ABS_TILT_X, *rm.pen_tilt_x),
        (libevdev.EV_ABS.ABS_TILT_Y, *rm.pen_tilt_y)
    )

    for code, minimum, maximum, resolution in inputs:
        device.enable(
            code,
            libevdev.InputAbsInfo(
                minimum=minimum, maximum=maximum, resolution=resolution
            )
        )

    return device.create_uinput_device()


def read_tablet(rm, *, orientation, monitor_num, region, threshold, mode, wayland=False):
    """Pipe rM evdev events to local device

    Args:
        rm (reMarkable): tablet settings and input streams
        orientation (str): tablet orientation
        monitor_num (int): monitor number to map to
        threshold (int): pressure threshold
        mode (str): mapping mode
    """
    import libevdev

    if wayland:
        from .wayland import get_monitor as get_wayland_monitor
        monitor, (width, height) = get_wayland_monitor(region, monitor_num)
    else:
        monitor, (width, height) = get_monitor(region, monitor_num, orientation)
    log.debug("Mapping to %s on a %dx%d desktop", monitor, width, height)

    install_libwacom_file()
    local_device = create_local_device(rm)
    log.debug("Created virtual input device '%s'", local_device.devnode)

    mx, my = rm.pen_x.max, rm.pen_y.max
    x = y = 0

    def coordinates():
        px, py = rm.remap(x, y, mx, my, monitor.width, monitor.height, mode, orientation)
        if wayland:
            # Fill can crop the tablet. Keep the pen within the chosen output.
            px = min(monitor.width - 1, max(0, px))
            py = min(monitor.height - 1, max(0, py))
        return int((monitor.x + px) * mx / width), int((monitor.y + py) * my / height)

    for kind, code, value in rm.get_events():
        bit = libevdev.evbit(kind, code)
        if kind == 3 and code in (0, 1):  # ABS_X, ABS_Y
            if code == 0:
                x = value
            else:
                y = value
            if wayland:
                continue
            value = coordinates()[code]
        if wayland and bit == libevdev.EV_SYN.SYN_REPORT:
            # Rotation can swap axes, so update both even on single-axis motion.
            px, py = coordinates()
            local_device.send_events([
                libevdev.InputEvent(libevdev.EV_ABS.ABS_X, value=px),
                libevdev.InputEvent(libevdev.EV_ABS.ABS_Y, value=py),
                libevdev.InputEvent(bit, value=value),
            ])
        else:
            local_device.send_events([libevdev.InputEvent(bit, value=value)])
