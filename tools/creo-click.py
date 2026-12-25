#!/usr/bin/env python3
"""Sends input to one Creo window without moving the real mouse.

Usage: creo-click.py WINDOW-ID ACTION…   (get the ID e.g. from: xwininfo -root -tree)
Actions:
  c:x,y  click        d:x,y  double-click    r:x,y  right-click    m:x,y  middle-click    mm:  middle-click in place
  mv:x,y  move        k:KEY  key, e.g. k:Control_L+a               t:TEXT  type text      s:SECONDS  wait
  drag:BUTTON:x1,y1:x2,y2[:STEPS]  BUTTON e.g. 2 (middle) or Shift_L+2
  w:x,y:CLICKS  mouse wheel
"""
import ctypes, os, subprocess, sys, time

POINTER, ID, INT, UINT = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_uint
KEY_DOWN, KEY_UP, BUTTON_DOWN, BUTTON_UP, MOTION = 2, 3, 4, 5, 6
EVENT_MASK = {KEY_DOWN: 1, KEY_UP: 2, BUTTON_DOWN: 4, BUTTON_UP: 8, MOTION: 64}
BUTTON_STATE = {1: 0x100, 2: 0x200, 3: 0x400, 4: 0, 5: 0}
MODIFIER_STATE = {"Shift_L": 1, "Control_L": 4, "Alt_L": 8, "ISO_Level3_Shift": 0x80}
STEP_TIME = float(os.environ.get("XS_STEP", ".016"))


class Event(ctypes.Structure):
    _fields_ = [("type", INT), ("serial", ID), ("send_event", INT), ("display", POINTER), ("window", ID), ("root", ID), ("subwindow", ID), ("time", ID),
                ("x", INT), ("y", INT), ("x_root", INT), ("y_root", INT), ("state", UINT), ("detail", UINT), ("same_screen", INT), ("pad", ctypes.c_long * 24)]


X = ctypes.CDLL("libX11.so.6")
X.XOpenDisplay.restype, X.XOpenDisplay.argtypes = POINTER, [ctypes.c_char_p]
X.XDefaultRootWindow.restype, X.XDefaultRootWindow.argtypes = ID, [POINTER]
X.XSync.argtypes = [POINTER, INT]
X.XStringToKeysym.restype, X.XStringToKeysym.argtypes = ID, [ctypes.c_char_p]
X.XKeysymToKeycode.restype, X.XKeysymToKeycode.argtypes = ctypes.c_ubyte, [POINTER, ID]
X.XkbKeycodeToKeysym.restype, X.XkbKeycodeToKeysym.argtypes = ID, [POINTER, ctypes.c_ubyte, INT, INT]
X.XTranslateCoordinates.argtypes = [POINTER, ID, ID, INT, INT, ctypes.POINTER(INT), ctypes.POINTER(INT), ctypes.POINTER(ID)]
X.XSendEvent.argtypes = [POINTER, ID, INT, ctypes.c_long, ctypes.POINTER(Event)]

if len(sys.argv) < 3:
    raise SystemExit(__doc__)
display = X.XOpenDisplay(None)
if not display:
    raise SystemExit("Cannot open the X display " + os.environ.get("DISPLAY", "(DISPLAY is not set)"))
root, window = X.XDefaultRootWindow(display), int(sys.argv[1], 16)
wm_class = subprocess.run(["xprop", "-id", hex(window), "WM_CLASS"], capture_output=True, text=True).stdout.lower()
if not any(name in wm_class for name in (".exe", "steam_proton", "steam_app_creo")):
    raise SystemExit("Not a Wine window: " + wm_class)
position, state = [0, 0], 0


def send(kind, detail=0, wait=.05):
    x_root, y_root, child = INT(), INT(), ID()
    X.XTranslateCoordinates(display, window, root, position[0], position[1], x_root, y_root, child)
    e = Event(type=kind, display=display, window=window, root=root, x=position[0], y=position[1], x_root=x_root.value, y_root=y_root.value,
              state=state, detail=detail, same_screen=1, time=int(time.monotonic() * 1000) & 0xffffffff)
    X.XSendEvent(display, window, 1, EVENT_MASK[kind], ctypes.byref(e))
    X.XSync(display, 0)
    time.sleep(wait)


def move(x, y, wait=.05):
    position[:] = x, y
    send(MOTION, 0, wait)


def press(button):
    global state
    send(BUTTON_DOWN, button)
    state |= BUTTON_STATE[button]


def release(button):
    global state
    send(BUTTON_UP, button)
    state &= ~BUTTON_STATE[button]


def click(button=1):
    press(button)
    release(button)


def hold(names):
    global state
    for name in names:
        send(KEY_DOWN, X.XKeysymToKeycode(display, X.XStringToKeysym(name.encode())), .03)
        state |= MODIFIER_STATE.get(name, 0)


def let_go(names):
    global state
    for name in reversed(names):
        state &= ~MODIFIER_STATE.get(name, 0)
        send(KEY_UP, X.XKeysymToKeycode(display, X.XStringToKeysym(name.encode())), .03)


def key(combination):
    names = combination.split("+")
    hold(names)
    let_go(names)


def type_text(text):
    """Types with whatever keyboard layout is active: the layout says which modifier a character needs."""
    global state
    for char in text:
        keysym = ord(char) if ord(char) < 0x100 else 0x1000000 | ord(char)
        code = X.XKeysymToKeycode(display, keysym)
        level = next((i for i in range(4) if code and X.XkbKeycodeToKeysym(display, code, 0, i) == keysym), None)
        if level is None:
            raise SystemExit("The keyboard layout has no key for " + char)
        modifiers = [name for bit, name in ((1, "Shift_L"), (2, "ISO_Level3_Shift")) if level & bit]
        hold(modifiers)
        send(KEY_DOWN, code, .03)
        send(KEY_UP, code, .03)
        let_go(modifiers)


def point(text):
    return tuple(int(float(v)) for v in text.split(","))


for action in sys.argv[2:]:
    kind, _, rest = action.partition(":")
    if kind in ("c", "r", "m", "d"):
        move(*point(rest))
        for _ in range(2 if kind == "d" else 1):
            click({"r": 3, "m": 2}.get(kind, 1))
    elif kind == "mm":
        click(2)
    elif kind == "mv":
        move(*point(rest))
    elif kind == "drag":
        fields = rest.split(":")
        *modifiers, button = fields[0].split("+")
        (x1, y1), (x2, y2) = point(fields[1]), point(fields[2])
        steps = int(fields[3]) if len(fields) > 3 else 15
        hold(modifiers)
        move(x1, y1)
        press(int(button))
        for i in range(1, steps + 1):
            move(x1 + (x2 - x1) * i // steps, y1 + (y2 - y1) * i // steps, STEP_TIME)
        release(int(button))
        let_go(modifiers)
    elif kind == "w":
        place, clicks = rest.split(":")
        move(*point(place))
        for _ in range(abs(int(clicks))):
            click(4 if int(clicks) > 0 else 5)
    elif kind == "k":
        key(rest)
    elif kind == "t":
        type_text(rest)
    elif kind == "s":
        time.sleep(float(rest))
    else:
        raise SystemExit("Unknown action: " + action)
