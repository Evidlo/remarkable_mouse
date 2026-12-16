import logging

from .codes import codes
from .common import get_monitor

logging.basicConfig(format='%(message)s')
log = logging.getLogger('remouse')

def read_tablet(rm, *, orientation, monitor_num, region, threshold, mode):
    """Loop forever and map evdev events to mouse

    Args:
        rm (reMarkable): tablet settings and input streams
        orientation (str): tablet orientation
        monitor_num (int): monitor number to map to
        region (boolean): whether to selection mapping region with region tool
        threshold (int): pressure threshold
        mode (str): mapping mode
    """

    from pynput.mouse import Button, Controller

    mouse = Controller()

    monitor, _ = get_monitor(region, monitor_num, orientation)
    log.debug('Chose monitor: {}'.format(monitor))

    x = y = 0

    # read evdev events
    for e_type, e_code, e_value in rm.get_events():

        try:
            # handle x direction
            if codes[e_type][e_code] == 'ABS_X':
                x = e_value

            # handle y direction
            if codes[e_type][e_code] == 'ABS_Y':
                y = e_value

            # handle draw
            if codes[e_type][e_code] == 'BTN_TOUCH':
                if e_value == 1:
                    mouse.press(Button.left)
                else:
                    mouse.release(Button.left)

            if codes[e_type][e_code] == 'SYN_REPORT':
                mapped_x, mapped_y = rm.remap(
                    x, y,
                    rm.pen_x.max, rm.pen_y.max,
                    monitor.width, monitor.height,
                    mode, orientation,
                )
                mouse.move(
                    monitor.x + mapped_x - mouse.position[0],
                    monitor.y + mapped_y - mouse.position[1]
                )
        except KeyError:
            log.debug(f"Invalid evdev event: type:{e_type} code:{e_code}")
