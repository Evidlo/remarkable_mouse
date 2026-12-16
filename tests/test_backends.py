"""Replay a fixed pen event sequence through each backend and check mapped coordinates.

Expected values are a snapshot of known-working output, not hand-derived.
"""
import io
import struct
import sys
from unittest import mock

import pytest
from screeninfo import Monitor

from remarkable_mouse.common import reMarkable2, reMarkablePro

# (type, code, value): ABS_X, ABS_Y, BTN_TOUCH, unknown code and type, SYN_REPORT
EVENTS = [
    (3, 0, 1000), (3, 1, 2000), (0, 0, 0), (1, 330, 1), (3, 0, 5000), (0, 0, 0),
    (3, 999, 7), (77, 0, 1), (3, 1, 9000), (0, 0, 0), (1, 330, 0), (0, 0, 0),
]
KW = dict(orientation='right', monitor_num=0, region=False, threshold=600, mode='fill')
MONITOR = (Monitor(0, 0, 1920, 1080), (1920, 1080))

EXPECTED = {
    ('pynput', reMarkable2): [(1828, 1077), (1462, 1077), (1462, 436), (1462, 436)],
    ('pynput', reMarkablePro): [(250, 1114), (250, 614), (1126, 614), (1126, 614)],
    ('evdev', reMarkable2): [19967, 15679, 15967, 6345],
    ('evdev', reMarkablePro): [0, 15830, 1457, 8718],
    # pointer flags: hover, pen down, drag, pen up
    ('winpen', reMarkable2): [
        (1828, 1076, '0x20002'), (1462, 1076, '0x10006'),
        (1462, 435, '0x20006'), (1462, 435, '0x40002'),
    ],
    ('winpen', reMarkablePro): [
        (250, 1114, '0x20002'), (250, 613, '0x10006'),
        (1126, 613, '0x20006'), (1126, 613, '0x40002'),
    ],
}


def run(backend, cls):
    """Run a backend's read_tablet on EVENTS until the stream is exhausted

    Args:
        backend (str): 'pynput', 'evdev' or 'winpen'
        cls (type): reMarkable device class

    Returns:
        list: mouse positions (pynput), ABS_X/ABS_Y values sent (evdev) or
            positions and pointer flags injected (winpen)
    """
    rm = cls()
    data = b''.join(struct.pack(rm.e_format, 0, 0, *e) for e in EVENTS)
    stream = mock.Mock(read=io.BytesIO(data).read)
    out = []
    lib = mock.MagicMock()
    # record ABS_X/ABS_Y only
    lib.InputEvent = lambda bit, value: bit[0] == 3 and bit[1] < 2 and out.append(value)
    lib.evbit = lambda t, c: (t, c)
    mouse = mock.Mock(position=(0, 0))
    mouse.move = lambda x, y: out.append((round(x), round(y)))
    pynput = mock.Mock(mouse=mock.Mock(Controller=lambda: mouse))
    user32 = mock.MagicMock()
    user32.InjectSyntheticPointerInput = lambda h, ref, n: out.append((
        (p := ref._obj.penInfo.pointerInfo).ptPixelLocation.x,
        p.ptPixelLocation.y, hex(p.pointerFlags)
    )) or True
    modules = {'libevdev': lib, 'pynput': pynput, 'pynput.mouse': pynput.mouse}
    with mock.patch.dict(sys.modules, modules), \
         mock.patch.object(cls, 'pen', stream), \
         mock.patch('remarkable_mouse.evdev.install_libwacom_file', create=True), \
         mock.patch('ctypes.WinDLL', return_value=user32, create=True), \
         mock.patch(f'remarkable_mouse.{backend}.get_monitor', return_value=MONITOR):
        mod = __import__(f'remarkable_mouse.{backend}', fromlist=['read_tablet'])
        with pytest.raises(struct.error):
            mod.read_tablet(rm, **KW)
    return out


@pytest.mark.parametrize('backend, cls', EXPECTED)
def test_backend(backend, cls):
    assert run(backend, cls) == EXPECTED[(backend, cls)]
