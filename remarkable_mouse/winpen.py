"""Pen input with pressure and tilt on Windows via synthetic pointer injection

Requires Windows 10 1809 or later.
https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-injectsyntheticpointerinput
"""
import ctypes
import logging
from ctypes.wintypes import BOOL, DWORD, HANDLE, HWND, POINT, RECT

from .codes import codes
from .common import get_monitor

logging.basicConfig(format='%(message)s')
log = logging.getLogger('remouse')

# https://learn.microsoft.com/en-us/windows/win32/api/winuser/ne-winuser-tagpointer_input_type
PT_PEN = 3
# https://learn.microsoft.com/en-us/windows/win32/api/winuser/ne-winuser-pointer_feedback_mode
POINTER_FEEDBACK_DEFAULT = 1
# https://learn.microsoft.com/en-us/windows/win32/inputmsg/pointer-flags-contants
POINTER_FLAG_INRANGE = 0x00000002
POINTER_FLAG_INCONTACT = 0x00000004
POINTER_FLAG_DOWN = 0x00010000
POINTER_FLAG_UPDATE = 0x00020000
POINTER_FLAG_UP = 0x00040000
# https://learn.microsoft.com/en-us/windows/win32/inputmsg/pen-mask-constants
PEN_MASK_PRESSURE = 0x00000001
PEN_MASK_TILT_X = 0x00000004
PEN_MASK_TILT_Y = 0x00000008

# Windows pen pressure range is 0 to 1024, tilt range is -90 to 90 degrees
WIN_PRESSURE_MAX = 1024
WIN_TILT_MAX = 90
# Windows tilt direction is opposite the reMarkable's
# (checked with https://patrickhlauke.github.io/touch/pen-tracker/)
WIN_TILT_SIGN = -1

# pointer flags indexed by (previously in contact, now in contact)
FLAGS = {
    (False, False): POINTER_FLAG_UPDATE | POINTER_FLAG_INRANGE,
    (False, True): POINTER_FLAG_DOWN | POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT,
    (True, True): POINTER_FLAG_UPDATE | POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT,
    (True, False): POINTER_FLAG_UP | POINTER_FLAG_INRANGE,
}


class POINTER_INFO(ctypes.Structure):
    _fields_ = [
        ('pointerType', DWORD),
        ('pointerId', ctypes.c_uint32),
        ('frameId', ctypes.c_uint32),
        ('pointerFlags', ctypes.c_uint32),
        ('sourceDevice', HANDLE),
        ('hwndTarget', HWND),
        ('ptPixelLocation', POINT),
        ('ptHimetricLocation', POINT),
        ('ptPixelLocationRaw', POINT),
        ('ptHimetricLocationRaw', POINT),
        ('dwTime', DWORD),
        ('historyCount', ctypes.c_uint32),
        ('InputData', ctypes.c_int32),
        ('dwKeyStates', DWORD),
        ('PerformanceCount', ctypes.c_uint64),
        ('ButtonChangeType', ctypes.c_int),
    ]


class POINTER_PEN_INFO(ctypes.Structure):
    _fields_ = [
        ('pointerInfo', POINTER_INFO),
        ('penFlags', ctypes.c_uint32),
        ('penMask', ctypes.c_uint32),
        ('pressure', ctypes.c_uint32),
        ('rotation', ctypes.c_uint32),
        ('tiltX', ctypes.c_int32),
        ('tiltY', ctypes.c_int32),
    ]


class POINTER_TOUCH_INFO(ctypes.Structure):
    _fields_ = [
        ('pointerInfo', POINTER_INFO),
        ('touchFlags', ctypes.c_uint32),
        ('touchMask', ctypes.c_uint32),
        ('rcContact', RECT),
        ('rcContactRaw', RECT),
        ('orientation', ctypes.c_uint32),
        ('pressure', ctypes.c_uint32),
    ]


class POINTER_TYPE_INFO(ctypes.Structure):
    class _INFO(ctypes.Union):
        _fields_ = [('touchInfo', POINTER_TOUCH_INFO), ('penInfo', POINTER_PEN_INFO)]

    _anonymous_ = ['info']
    _fields_ = [('type', DWORD), ('info', _INFO)]


class PenDevice:
    """Synthetic pen device which injects pointer events into Windows"""

    def __init__(self):
        self.user32 = ctypes.WinDLL('user32', use_last_error=True)
        self.user32.CreateSyntheticPointerDevice.restype = HANDLE
        self.user32.InjectSyntheticPointerInput.argtypes = [
            HANDLE, ctypes.POINTER(POINTER_TYPE_INFO), ctypes.c_uint32
        ]
        self.user32.InjectSyntheticPointerInput.restype = BOOL

        self.handle = self.user32.CreateSyntheticPointerDevice(
            PT_PEN, 1, POINTER_FEEDBACK_DEFAULT
        )
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())

        self.info = POINTER_TYPE_INFO(type=PT_PEN)
        self.info.penInfo.pointerInfo.pointerType = PT_PEN
        self.info.penInfo.penMask = PEN_MASK_PRESSURE | PEN_MASK_TILT_X | PEN_MASK_TILT_Y
        self.contact = False

    def send(self, x, y, pressure, tilt_x, tilt_y, contact):
        """Inject a single pen event

        Args:
            x (int): screen x coordinate in pixels
            y (int): screen y coordinate in pixels
            pressure (int): pen pressure from 0 to WIN_PRESSURE_MAX
            tilt_x (int): pen tilt in degrees
            tilt_y (int): pen tilt in degrees
            contact (bool): whether pen is touching the screen
        """
        pen = self.info.penInfo
        pen.pointerInfo.pointerFlags = FLAGS[(self.contact, contact)]
        pen.pointerInfo.ptPixelLocation = POINT(x, y)
        pen.pressure, pen.tiltX, pen.tiltY = pressure, tilt_x, tilt_y
        self.contact = contact

        if not self.user32.InjectSyntheticPointerInput(
            self.handle, ctypes.byref(self.info), 1
        ):
            log.debug(f"Pen injection failed: {ctypes.WinError(ctypes.get_last_error())}")


def read_tablet(rm, *, orientation, monitor_num, region, threshold, mode):
    """Loop forever and map evdev events to a Windows pen

    Args:
        rm (reMarkable): tablet settings and input streams
        orientation (str): tablet orientation
        monitor_num (int): monitor number to map to
        region (boolean): whether to selection mapping region with region tool
        threshold (int): pressure threshold
        mode (str): mapping mode
    """

    device = PenDevice()
    log.debug(f"Created synthetic pen device '{device.handle}'")

    monitor, _ = get_monitor(region, monitor_num, orientation)

    x = y = pressure = tilt_x = tilt_y = 0
    contact = False

    # read evdev events
    for e_type, e_code, e_value in rm.get_events():

        try:
            if codes[e_type][e_code] == 'ABS_X':
                x = e_value

            if codes[e_type][e_code] == 'ABS_Y':
                y = e_value

            if codes[e_type][e_code] == 'ABS_PRESSURE':
                pressure = int(e_value * WIN_PRESSURE_MAX / rm.pen_pressure.max)

            if codes[e_type][e_code] == 'ABS_TILT_X':
                tilt_x = int(WIN_TILT_SIGN * e_value * WIN_TILT_MAX / rm.pen_tilt_x.max)

            if codes[e_type][e_code] == 'ABS_TILT_Y':
                tilt_y = int(WIN_TILT_SIGN * e_value * WIN_TILT_MAX / rm.pen_tilt_y.max)

            if codes[e_type][e_code] == 'BTN_TOUCH':
                contact = e_value == 1

            if codes[e_type][e_code] == 'SYN_REPORT':
                mapped_x, mapped_y = rm.remap(
                    x, y,
                    rm.pen_x.max, rm.pen_y.max,
                    monitor.width, monitor.height,
                    mode, orientation,
                )
                device.send(
                    int(monitor.x + mapped_x), int(monitor.y + mapped_y),
                    pressure, tilt_x, tilt_y, contact
                )
        except KeyError:
            log.debug(f"Invalid evdev event: type:{e_type} code:{e_code}")
