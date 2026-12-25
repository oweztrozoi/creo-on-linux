"""Shared core of creo-mcp and creo-tutor: start Creo, talk to it, watch it and read its window."""
import concurrent.futures, ctypes, difflib, fcntl, glob, io, json, os, re, shutil, subprocess, sys, threading, time, urllib.request

HOME = os.path.expanduser("~")
HERE = os.path.dirname(os.path.realpath(__file__))
BASE = os.environ.get("CREO_BASE", HOME + "/.local/share/creo13")
PREFIX = BASE + "/prefix"
PORT = int(os.environ.get("CREOSON_PORT", "9056"))
DATA_DIR = BASE + "/mcp"  # compiled classes, command index, learning progress


class CreoError(Exception):
    """Message for the caller, not a program error."""


def sh(*a, time_limit=20, **k):
    try:
        return subprocess.run(a, capture_output=True, text=True, errors="replace", timeout=time_limit, **k).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


WORK = os.environ.get("CREO_WORKDIR") or (sh("xdg-user-dir", "DOCUMENTS") or HOME) + "/Creo"


def cmd(name):
    """Find one of this project's programs: next to this folder (repo), in ~/.local/bin or on the search path."""
    for p in (os.path.dirname(HERE) + "/" + name, HOME + "/.local/bin/" + name):
        if os.access(p, os.X_OK) and os.path.isfile(p):
            return p
    return shutil.which(name) or name


def win(full_path):
    """Write a Linux path the way Creo understands it."""
    full_path = os.path.abspath(os.path.expanduser(full_path))
    return "C:" + full_path[len(PREFIX + "/drive_c"):] if full_path.startswith(PREFIX + "/drive_c") else "Z:" + full_path


def linux(full_path):
    p = full_path.replace("\\", "/")
    p = re.sub(r"^(?:Z:)+", "", p, flags=re.I)
    return PREFIX + "/drive_c" + p[2:] if re.match(r"(?i)c:/", p) else p


def desktop_env():
    """Fill in display and session bus in case the MCP client does not pass them on."""
    env = dict(os.environ)
    runtime_dir = env.setdefault("XDG_RUNTIME_DIR", "/run/user/%d" % os.getuid())
    if os.path.exists(runtime_dir + "/bus"):
        env.setdefault("DBUS_SESSION_BUS_ADDRESS", "unix:path=%s/bus" % runtime_dir)
    if not env.get("DISPLAY"):
        x = sorted(glob.glob("/tmp/.X11-unix/X[0-9]*"))
        if x:
            env["DISPLAY"] = ":" + x[0].rsplit("X", 1)[1]
    if not env.get("XAUTHORITY"):
        a = glob.glob(runtime_dir + "/xauth_*") + glob.glob(HOME + "/.Xauthority")
        if a:
            env["XAUTHORITY"] = max(a, key=os.path.getmtime)
    return env


os.environ.update({k: v for k, v in desktop_env().items() if k not in os.environ})


# ---------------------------------------------------------------- Creo process
def _in_prefix(pid):
    try:
        with open("/proc/%s/environ" % pid, "rb") as f:
            return ("WINEPREFIX=" + PREFIX).encode() in f.read().split(b"\0")
    except OSError:
        return False


def creo_pid():
    return next((p for p in sh("pgrep", "-x", "xtop.exe").split() if _in_prefix(p)), None)


def _port_open():
    import socket
    with socket.socket() as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def _spawn_detached(*a, **k):
    return subprocess.Popen(a, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True, env=desktop_env(), **k)


_start = threading.Lock()


def launch_creo(max_wait=150):
    """Starts Creo if it is not running and waits until it can be used. Returns True if it was just started."""
    os.makedirs(DATA_DIR, exist_ok=True)
    with _start, open(DATA_DIR + "/.start", "w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)  # creo-mcp and creo-tutor must not start Creo twice
        new = creo_pid() is None
        if new:
            os.environ["CREO_LANG"] = "C.UTF-8"  # the labels on the screen are read in English
            _spawn_detached(cmd("creo"))
        end_at = time.time() + max_wait
        while time.time() < end_at:
            t = trail_file()
            if t and main_window():
                try:
                    with open(t, "rb") as f:
                        if b"Creo Parametric" in f.read(20000).split(b"!%C", 2)[-1]:
                            break
                except OSError:
                    pass
            time.sleep(0.5)
        else:
            raise CreoError("Creo is not ready after %d s. Please check on the screen whether a dialog is open." % max_wait)
        with open(trail_file(), "rb") as f:
            language = re.search(rb"!\s*language: (\w+)", f.read(3000))
        if language and language[1] != b"usascii":
            raise CreoError("Creo is running in another language (%s), but the labels on its screen have to be in English. Please ask the user to save and close "
                            "Creo. The next call then starts it in English." % language[1].decode())
        if new:
            time.sleep(4)  # accepts no connection for a moment right after starting
        if any(d["title"] == "Retrieval" for d in dialogs()):
            raise CreoError("Creo was not closed properly last time and is now asking in the “Retrieval” window: “Retrieve” brings back unsaved "
                         "models, “Continue” starts empty. The user should decide this; try again afterwards.")
        return new


# ---------------------------------------------------------------- Creoson
class Creoson:
    """JSON interface to Creo. Starts Creo and Creoson itself when needed."""

    def __init__(self):
        self.session = None
        self._lock = threading.RLock()

    def _raw(self, command, function, data, time_limit):
        d = {"command": command, "function": function, "data": data}
        if self.session:
            d["sessionId"] = self.session
        r = urllib.request.Request("http://127.0.0.1:%d/creoson" % PORT, json.dumps(d).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=time_limit) as reply:
            return json.loads(reply.read().decode("utf-8", "replace"))

    def _connect(self):
        new = launch_creo()
        end_at = time.time() + (100 if new else 45)
        while time.time() < end_at:
            if not _port_open():
                _spawn_detached(cmd("creoson"))
                for _ in range(60):
                    time.sleep(0.25)
                    if _port_open():
                        break
            try:
                self.session = None
                self.session = self._raw("connection", "connect", {}, 10)["sessionId"]
                self._raw("creo", "set_creo_version", {"version": 13}, 10)
                a = self._raw("creo", "pwd", {}, 10)
                if not a["status"]["error"]:
                    return
            except (OSError, KeyError, ValueError):
                pass
            self.session = None
            time.sleep(1.5)
        check_crash()
        caption = [d["title"] for d in dialogs()]
        raise CreoError("Creo does not respond. " + ("The window “%s” is still open: please close it and try again." % "”, “".join(caption) if caption else
                                                  "Please check on the screen. If it does not react to clicks either, it is hung and has to be restarted."))

    def call(self, command, function, _time_limit=40, /, **data):
        with self._lock:
            check_crash()
            for attempt in (1, 2):
                open_now = open_tool()
                if open_now:
                    raise CreoError("“%s” is open in Creo, and until it is closed Creo accepts nothing from outside. Finish it first with %s." % (
                        open_now, "Esc or a click on empty space" if open_now == EDIT_DIMS else "OK or Cancel"))
                if self.session is None or creo_pid() is None:
                    self._connect()
                if command == "file" and function in ("open", "erase", "close_window") and open_app() == "Generative Design":
                    self._leave_gd()
                try:
                    a = self._raw(command, function, data, _time_limit)
                except TimeoutError:
                    caption = [d["title"] for d in dialogs()]
                    raise CreoError("Creo does not respond to %s.%s. %s" % (command, function, "Open dialog: " + ", ".join(caption) if caption
                                 else "A menu or a prompt is probably waiting for input."))
                except (OSError, ValueError):
                    self.session = None  # Creoson was closed: reconnect once
                    if attempt == 2:
                        raise CreoError("Creoson cannot be reached.")
                    continue
                if a["status"]["error"]:
                    m = a["status"].get("message") or "unknown error"
                    if attempt == 1 and re.search(r"(?i)unable to connect|no session|not connected|session.*invalid", m):
                        self.session = None
                        continue
                    raise CreoError("%s.%s: %s" % (command, function, m))
                return a.get("data") or {}

    def _leave_gd(self):
        """Creo crashes if the model is switched from outside while Generative Design is still open"""
        try:
            self._raw("interface", "mapkey", {"script": "~ Command `ProCmdAppSimGdExit`;"}, 20)
        except (OSError, ValueError):
            pass
        for _ in range(40):
            if open_app() is None:
                time.sleep(1)
                return
            time.sleep(0.25)
        raise CreoError("“Generative Design” is still open in Creo. Click Close there at the far right, then try again.")

    def run_macro(self, script, time_limit=30):
        self.call("interface", "mapkey", time_limit, script=script)


creoson = Creoson()


# ---------------------------------------------------------------- Log (trail.txt)
def trail_file():
    """The trail.txt Creo is currently writing to. The Wine server keeps it open."""
    hits = set()
    for p in sh("pgrep", "-x", "wineserver").split() + sh("pgrep", "-x", "wineserver64").split():
        if _in_prefix(p):
            for f in glob.glob("/proc/%s/fd/*" % p):
                try:
                    z = os.readlink(f)
                except OSError:
                    continue
                if re.search(r"/trail\.txt\.\d+$", z):
                    hits.add(z)
    return max(hits, key=os.path.getmtime) if hits else None


def check_crash():
    """After a crash the whole window is still there but never responds again"""
    t = trail_file()
    try:
        with open(t or "", "rb") as f:
            f.seek(max(0, os.path.getsize(t) - 3000))
            gone = "Fatal error encountered. A traceback".encode() in f.read()
    except OSError:
        return
    if gone and creo_pid():
        raise CreoError("Creo has crashed, only its window is still there. The user should click OK in the error message and open Creo again. "
                     "On startup Creo offers to bring back unsaved models in the “Retrieval” window.")


def open_tool():
    """Name of the tool whose tab is currently open, otherwise None. Until it is closed Creo accepts nothing from outside."""
    return (open_tools() or [None])[-1]


def open_tools():
    t = trail_file()
    if not t:
        return []
    with open(t, "rb") as f:
        f.seek(max(0, os.path.getsize(t) - 600_000))
        d = f.read()
    stack = []  # tools are nested, for example the sketch inside Extrude
    for m in re.finditer(rb"!ODUI session (starting|finished)(?:[^\r\n]*?Feature title : ([^\r\n]*))?", d):
        if m[1] == b"starting":
            stack.append((m[2] or b"Tool").decode("utf-8", "replace").strip())
        elif stack:
            stack.pop()
    for begin, end, name in WORKSPACES:  # these two do not write a title into the log
        a = d.rfind(b"`" + begin + b"`")
        if a >= 0 and not re.search(end, d[a:]):
            return stack + [name]
    if not stack:
        # Dimensions shown in the model (double-click on a feature) are not a tool with a tab, but just as delicate:
        # if a model is opened from outside now, Creo crashes
        a = d.rfind(b"ProCmdL05Edit was pushed")
        if a >= 0 and not re.search("ProCmdDummyExitCmd was pushed|not changed since|[Rr]egeneration completed successfully|ODUI session starting".encode(), d[a:]):
            return [EDIT_DIMS]
    return stack


EDIT_DIMS = "Edit Dimensions"
WORKSPACES = ((b"ProCmdFreestyle", rb"ProCmdFreeform(Quit|Done)", "Style"), (b"ProCmdSubdivision", rb"ProCmdSubd(Quit|Done)|external UI session stop", "Freestyle"))


def open_app():
    """Separate workspace opened from the Applications tab, for example Generative Design (English name), otherwise None"""
    t = trail_file()
    if not t:
        return None
    with open(t, "rb") as f:
        f.seek(max(0, os.path.getsize(t) - 600_000))
        names = re.findall(rb'ProCmdUtilAppPrt \("([^"\r\n]*)"\) was pushed', f.read())
    return names[-1].decode("utf-8", "replace") if names and names[-1] != b"Standard" else None


BUTTONS = {"dashInst0.Done": "OK", "dashInst0.stdbtn_1": "OK", "dashInst0.Quit": "Cancel", "dashInst0.stdbtn_2": "Cancel",
           "dashInst0.Pause": "Pause", "dashInst0.Preview": "Preview"}


class Trail:
    """Follows what happens in Creo: clicks, commands and messages."""

    def __init__(self, from_now=True):
        self.file_name = trail_file()
        self.location = os.path.getsize(self.file_name) if self.file_name and from_now else 0
        self.stack, self.mouse = open_tools() if from_now else [], None

    def new(self):
        now = trail_file()
        if now != self.file_name:
            self.file_name, self.location, self.stack = now, 0, []
        if not self.file_name:
            return []
        try:
            with open(self.file_name, "rb") as f:
                f.seek(self.location)
                raw_bytes = f.read()
        except OSError:
            return []
        # process complete lines only
        complete = raw_bytes.rfind(b"\n") + 1
        self.location += complete
        return [f for z in raw_bytes[:complete].decode("utf-8", "replace").splitlines() for e in interpret(z) for f in self._complete(e)]

    def _complete(self, e):
        """What only becomes clear from several lines: name of the closed tool, click or drag"""
        if e["kind"] == "tool":
            self.stack.append(e["name"])
        elif e["kind"] == "tool_closed":
            e["name"] = self.stack.pop() if self.stack else None
        elif e["kind"] == "mouse_down":
            self.mouse = e["location"]
            return []
        elif e["kind"] == "mouse_up":
            far = self.mouse and max(abs(a - b) for a, b in zip(self.mouse, e["location"])) > 5
            return [{"kind": e["movement"] if far else "middle_click"}]
        return [e]


def interpret(line):
    """A log line as an event: [{art, ...}] or empty."""
    z = line.strip()
    m = re.match(r"!%C(\w)(\d\d:\d\d:\d\d)?\s*(.*)", z)
    if m:
        variant = {"I": "info", "P": "prompt", "E": "error", "W": "warning"}.get(m[1])
        return [{"kind": "message", "level": variant, "text": m[3]}] if variant and m[3] else []
    if "Feature title : " in z:
        return [{"kind": "tool", "name": z.split("Feature title : ", 1)[1].strip()}]
    if z.startswith("!ODUI session finished"):
        return [{"kind": "tool_closed"}]
    if re.match(r"! (UI )?Message Dialog:", z):
        return [{"kind": "dialog", "text": z.split(":", 1)[-1].strip()}]
    m = re.match(r"!\s{5,}: +(\S.*)", z)
    if m:  # a line from the message window
        return [{"kind": "dialog_text", "text": m[1]}]
    m = re.match(r"@SEL_REC \d+ \[[^\]]*\] (\d+) (-?\d+) -?\d+ \([^)]*\) \(([^)]*)\)", z)
    if m:  # picked in the 3D window
        return [{"kind": "picked", "type": {"2": "surface", "3": "edge"}.get(m[1], m[1]), "id": int(m[2]), "location": [round(float(v), 3) for v in m[3].split()]}]
    output = []
    for m in re.finditer(r"~ (\w+)((?: +`[^`]*`)+)([^~]*)", z):
        action, fields, rest = m[1], re.findall(r"`([^`]*)`", m[2]), m[3].strip()
        if action == "Command":
            output.append({"kind": "command", "id": fields[0]})
        elif action == "Activate" and len(fields) > 1:
            k = re.fullmatch(r"page_(.+)_control_btn", fields[1])
            if k:
                if rest.startswith("1") or not rest:
                    output.append({"kind": "ribbon_tab", "id": k[1]})
            else:
                output.append({"kind": "button", "id": fields[1], "window": fields[0], "name": BUTTONS.get(fields[1])})
                if re.search(r"` [01]$", z):  # toggle, for example an expandable panel
                    output[-1]["on"] = z.endswith("1")
        elif action == "Select" and len(fields) > 1:
            output.append({"kind": "tree" if "Tree" in fields[1] else "selection", "id": fields[1], "value": (rest + " " + " ".join(fields[2:])).strip()})
        elif action == "Update" and len(fields) > 2:
            output.append({"kind": "input", "id": fields[1], "value": fields[2]})
        elif action in ("MButtonArm", "MButtonDisarm") and fields[-1] == "proe_win":
            nums = [int(v) for v in re.findall(r"-?\d+", rest)[:4]] + [0] * 4
            output.append({"kind": "mouse_down" if action == "MButtonArm" else "mouse_up", "location": nums[1:3],
                        "movement": {0x1000000: "panned", 0x2000000: "zoomed"}.get(nums[3] & 0x3000000, "rotated")})
        elif action == "LButtonArm" and fields[-1] == "proe_win":
            output.append({"kind": "click"})
        elif action == "RButtonArm":
            output.append({"kind": "right_click", "id": fields[-1]})
    return output


# ---------------------------------------------------------------- Windows and images
def _window_list():
    """Visible Creo windows: [{id, title, x, y, b, h}], main window first"""
    output = []
    for m in re.finditer(r'(0x[0-9a-f]+) (?:"([^"]*)"|\(has no name\)): \("([^"]*)"[^\n]*?\s(\d+)x(\d+)\+-?\d+\+-?\d+\s+\+(-?\d+)\+(-?\d+)',
                         sh("xwininfo", "-root", "-tree")):
        wid, caption, wm_class, b, h, x, y = m.groups()
        if wm_class.lower() not in ("xtop.exe", "steam_app_creo", "steam_proton") or int(b) < 60 or int(h) < 40 or caption in ("Default IME", "ProeMainWindow"):
            continue
        if "IsViewable" in sh("xwininfo", "-id", wid):
            primary = bool(re.search(r"(^| - )Creo Parametric", caption or "")) and int(b) > 900
            if not primary and re.search(r"(?i)^New to Creo |^Creo version [\d.]+ ", caption or ""):
                continue  # “New to Creo Parametric?” (also “… Simulation Live?”) and the notice about a new version float above the window for a while and do no harm
            output.append({"id": wid, "title": caption or "", "x": int(x), "y": int(y), "b": int(b), "h": int(h), "main": primary})
    return sorted(output, key=lambda f: not f["main"])


def main_window():
    return next((f for f in _window_list() if f["main"]), None)


def dialogs():
    return [f for f in _window_list() if not f["main"] and f["title"]]


def window_or_error():
    f = main_window()
    if not f:
        raise CreoError("Creo is not open or its window is minimized.")
    return f


class _XImage(ctypes.Structure):
    _fields_ = [("b", ctypes.c_int), ("h", ctypes.c_int), ("xoffset", ctypes.c_int), ("format", ctypes.c_int), ("payload", ctypes.c_void_p),
                ("byte_order", ctypes.c_int), ("unit", ctypes.c_int), ("bit_order", ctypes.c_int), ("pad", ctypes.c_int),
                ("depth", ctypes.c_int), ("line", ctypes.c_int), ("bpp", ctypes.c_int)]


_x = None
_x_lock = threading.Lock()


def _xlib():
    global _x
    if _x is None:
        X = ctypes.CDLL("libX11.so.6")
        X.XOpenDisplay.restype = ctypes.c_void_p
        X.XGetImage.restype = ctypes.POINTER(_XImage)
        X.XGetImage.argtypes = [ctypes.c_void_p, ctypes.c_ulong] + [ctypes.c_int] * 2 + [ctypes.c_uint] * 2 + [ctypes.c_ulong, ctypes.c_int]
        X.XFree.argtypes = [ctypes.c_void_p]
        # a window may disappear between finding and capturing it
        quiet = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda d, e: 0)
        X.XSetErrorHandler(quiet)
        d = X.XOpenDisplay(None)
        if not d:
            raise CreoError("No connection to the display. Is the MCP server running in your desktop session?")
        _x = (X, ctypes.c_void_p(d), quiet)
    return _x


def capture(wnd, height_px=None):
    """Image of a window (or only its top rows) as a PIL image, even if other windows are in front of it."""
    from PIL import Image
    with _x_lock:
        X, d, _ = _xlib()
        z = X.XGetImage(d, int(wnd["id"], 16), 0, 0, wnd["b"], min(height_px or wnd["h"], wnd["h"]), 0xFFFFFFFF, 2)
        if not z:
            raise CreoError("The window cannot be captured.")
        i = z.contents
        image = Image.frombuffer("RGB", (i.b, i.h), ctypes.string_at(i.payload, i.line * i.h), "raw", "BGRX", i.line, 1)
        X.XFree(i.payload)
        X.XFree(z)
    return image


def ui_scale():
    """Scaling of Creo's interface: the DPI value of the Wine environment, otherwise that of the desktop"""
    try:
        with open(PREFIX + "/user.reg", encoding="utf-8", errors="replace") as f:
            m = re.search(r'\[Control Panel\\\\Desktop\][^\[]*?"LogPixels"=dword:([0-9a-f]+)', f.read())
    except OSError:
        m = None
    if m:
        return int(m[1], 16) / 96
    m = re.search(r"Xft\.dpi:\s*(\d+)", sh("xrdb", "-query"))
    return int(m[1]) / 96 if m else 1.0


# ---------------------------------------------------------------- Text recognition
def _regions(b, h, m):
    """Fixed parts of the main window: {name: (l, o, r, u)}; m is the scale factor of the display."""
    ribbon, status, tree = round(147 * m), round(30 * m), round(276 * m)
    return {"ribbon": (0, 0, b, ribbon), "tree": (0, ribbon, tree, h - status), "status": (0, h - status, b, h),
            "view": (tree, ribbon, b, h - status)}


def _tesseract(image, factor):
    output = io.BytesIO()
    image.save(output, "PNG", compress_level=1)
    r = subprocess.run(["nice", "tesseract", "-", "-", "-l", OCR_LANG, "--psm", "11", "tsv"], input=output.getvalue(), capture_output=True,
                       timeout=40, env=dict(os.environ, OMP_THREAD_LIMIT="2"))
    words = []
    for z in r.stdout.decode("utf-8", "replace").splitlines()[1:]:
        f = z.split("\t")
        if len(f) == 12 and f[11].strip() and float(f[10]) > 25:
            l, o, b, h = (round(int(v) / factor) for v in f[6:10])
            words.append([l, o, b, h, f[11].strip(), float(f[10])])
    return words


OCR_LANG = "eng"


def _is_word(w):
    """Filter out icons that look like short words"""
    if re.fullmatch(r"M\d{1,2}([.,]\d)?x[\d.,]+", w[4]):  # thread size, e.g. M8x1.25
        w[4] = w[4].rstrip(",.")
        return True
    letters = len(re.findall(r"[A-Za-z]", w[4]))
    if re.fullmatch(r"[-+]?[\d.,:°]+", w[4]):
        return w[5] > 60
    return letters >= 2 and (letters > 3 or w[5] > 75) and letters >= len(w[4]) * 0.5


def _merge_words(words, max_gap=None):
    """Join adjacent words into labels. max_gap(word): largest gap in the ribbon, where the labels almost touch"""
    output = []
    for w in sorted(words, key=lambda w: w[0]):
        middle = w[1] + w[3] / 2
        for z in output:
            height_px = max(z[3], w[3])
            if abs(z[1] + z[3] / 2 - middle) < height_px * 0.45 and -2 <= w[0] - (z[0] + z[2]) < (max_gap(w) if max_gap else height_px * 0.75):
                r, u = max(z[0] + z[2], w[0] + w[2]), max(z[1] + z[3], w[1] + w[3])
                z[1] = min(z[1], w[1])
                z[2], z[3], z[4], z[5] = r - z[0], u - z[1], z[4] + " " + w[4], min(z[5], w[5])
                break
        else:
            output.append(list(w))
    return output


def read_in(image, region=None, origin=(0, 0), factor=None, max_gap=None):
    """Labels in an image: [{text, x, y, b, h, enabled}], coordinates including the offset."""
    from PIL import Image
    l0, o0 = (region or (0, 0))[:2]
    gray = (image.crop(region) if region else image).convert("L")
    factor = factor or (2 if gray.width * gray.height < 6_000_000 else 1)
    enlarged = gray.resize((gray.width * factor, gray.height * factor), Image.BICUBIC) if factor > 1 else gray
    # second pass with more contrast: grayed-out buttons are unreadable otherwise
    pale = enlarged.point(lambda v: 0 if v < 190 else 255 if v > 245 else round((v - 190) * 4.6))
    with concurrent.futures.ThreadPoolExecutor(2) as p:
        both = [w for entries in p.map(lambda q: _tesseract(q, factor), (enlarged, pale)) for w in entries if _is_word(w)]
    words = []
    for w in sorted(both, key=lambda w: -w[5] * min(len(w[4]), 6)):  # where words overlap, the more certain one wins
        if not any(min(w[0] + w[2], v[0] + v[2]) - max(w[0], v[0]) > 0.3 * min(w[2], v[2]) and
                   min(w[1] + w[3], v[1] + v[3]) - max(w[1], v[1]) > 0.3 * min(w[3], v[3]) for v in words):
            words.append(w)
    output = []
    for l, o, br, h, text, confidence in _merge_words(words, max_gap):
        if not re.search(r"[A-Za-z0-9]{2}", text) or h > 60:
            continue
        margin = gray.crop((max(l, 0), max(o, 0), l + br, o + h))
        tones = sorted(margin.tobytes())
        if not tones:
            continue
        dark, light = tones[len(tones) // 50], tones[-1 - len(tones) // 50]
        output.append({"text": text, "x": l + l0 + origin[0], "y": o + o0 + origin[1], "b": br, "h": h,
                    "enabled": not (light > 200 and dark > 125)})
    return output


def without_dotted_frame(image):
    """Remove dotted lines (every second pixel dark) from an image"""
    from PIL import Image, ImageChops
    gray = image.convert("L")
    for _ in range(2):  # first horizontally, then rotated for the vertical ones
        dark = gray.point(lambda v: 0 if v < 120 else 255).tobytes()
        gone = re.sub(rb"(?:\x00\xff){6,}", lambda m: b"\x01" * len(m[0]), dark)
        gray = ImageChops.lighter(gray, Image.frombytes("L", gray.size, gone).point(lambda v: 255 if v == 1 else 0)).transpose(Image.Transpose.TRANSPOSE)
    return gray


def simplify(t):
    """For comparing: even out case, punctuation and typical misreadings."""
    t = re.sub(r"[^a-z0-9]", "", t.lower())
    return t.translate(str.maketrans("1|i0", "lllo")).replace("rn", "m")


class Snapshot:
    """Snapshot of the Creo user interface with all readable labels."""

    def __init__(self, parts=("ribbon", "tree", "status"), with_dialogs=True):
        all_items = _window_list()
        self.primary = next((f for f in all_items if f["main"]), None)
        if not self.primary:
            raise CreoError("Creo is not open or its window is minimized.")
        self.dialogs = [f for f in all_items if not f["main"]]
        self.m = ui_scale()
        self.image = capture(self.primary)
        self.reread = set()  # areas that have already been read a second time
        self.regions = _regions(self.image.width, self.image.height, self.m)
        corner = (self.primary["x"], self.primary["y"])
        jobs = [(t, self.image, self.regions[t], corner) for t in parts]
        self.dialog_images = {}
        if with_dialogs:
            for d in self.dialogs:
                try:
                    self.dialog_images[d["id"]] = b = capture(d)
                    jobs.append(("dialog:" + d["title"], b, None, (d["x"], d["y"])))
                except CreoError:
                    pass  # just closed
        # there is plenty of space between the tabs, but hardly any between the buttons below
        ribbon_gap = lambda w: (12 if 25 * self.m < w[1] < 50 * self.m else 5) * self.m
        self.labels = []
        with concurrent.futures.ThreadPoolExecutor(4) as p:
            for (part, *_), found in zip(jobs, p.map(lambda a: read_in(a[1], a[2], a[3], max_gap=ribbon_gap if a[0] == "ribbon" else None), jobs)):
                for t in found:
                    t["part"] = part
                    mx, my = t["x"] + t["b"] / 2, t["y"] + t["h"] / 2
                    if not part.startswith("dialog") and any(d["x"] < mx < d["x"] + d["b"] and d["y"] < my < d["y"] + d["h"] for d in self.dialogs):
                        continue  # covered by a dialog
                    self.labels.append(t)
        self._two_line_labels()
        self._ok_button()
        for d in self.dialogs:
            if d["title"] and d["id"] in self.dialog_images:
                self._ok_in_dialog(d)

    def _two_line_labels(self):
        """Large buttons on the ribbon can have their name on two lines (“General” above “View”)"""
        middle = lambda t: (t["x"] + t["b"] / 2, (t["y"] + t["h"] / 2 - self.primary["y"]) / self.m)
        ribbon = [t for t in self.labels if t["part"] == "ribbon" and not t.get("large")]
        for t in ribbon:
            if not 101 < middle(t)[1] < 111:
                continue
            for v in ribbon:
                if 112 < middle(v)[1] < 124 and abs(middle(v)[0] - middle(t)[0]) < 6 * self.m:
                    l, r = min(t["x"], v["x"]), max(t["x"] + t["b"], v["x"] + v["b"])
                    text = t["text"] + " " + v["text"]
                    if not any(x.get("large") and x["text"] == text for x in self.labels):
                        self.labels.append(dict(t, text=text, x=l, b=r - l, h=v["y"] + v["h"] - t["y"], large=True))

    def _ok_in_dialog(self, d):
        """In message boxes “OK” is often missed because the button has a light blue background: find it by color instead"""
        t = [x for x in self.labels if x["part"] == "dialog:" + d["title"]]
        if any(simplify(x["text"]) in ("ok", "yes", "no") for x in t):
            return
        from PIL import ImageChops as c, ImageFilter
        reds, greens, blues = self.dialog_images[d["id"]].convert("RGB").split()
        between = lambda p, a, b: p.point(lambda v: 255 if a < v < b else 0)
        patch = c.multiply(c.multiply(between(reds, 130, 185), between(greens, 200, 235)), between(blues, 240, 256))
        patch = patch.filter(ImageFilter.MinFilter(5))  # single dots from the edge of the lettering do not count
        r = patch.crop((0, d["h"] // 2, patch.width, patch.height)).getbbox()
        if r and 30 * self.m < r[2] - r[0] < 110 * self.m and 10 * self.m < r[3] - r[1] < 30 * self.m:
            x, y = d["x"] + (r[0] + r[2]) // 2, d["y"] + d["h"] // 2 + (r[1] + r[3]) // 2
            self.labels.append({"text": "OK", "x": x - round(8 * self.m), "y": y - round(5 * self.m), "b": round(16 * self.m), "h": round(10 * self.m), "enabled": True,
                               "part": "dialog:" + d["title"]})

    def _ok_button(self):
        """Text recognition misses the short “OK”: it is always to the left of “Cancel” and has a green check mark when it is ready"""
        t = self.lookup("Cancel", "ribbon", 0.95)
        if not t:
            return
        self.labels = [x for x in self.labels if not (x["part"] == "ribbon" and x["text"] == "OK")]
        x, y = t["x"] + t["b"] // 2 - round(41.7 * self.m), t["y"]
        l, o = x - self.primary["x"], y - self.primary["y"] - round(14 * self.m)
        r = round(9 * self.m)
        tick_mark = self.image.crop((l - r, o - r, l + r, o + r)).convert("RGB")
        greens = sum(1 for p in tick_mark.get_flattened_data() if p[1] > p[0] + 40 and p[1] > p[2] + 40)
        self.labels.append({"text": "OK", "x": x - round(8 * self.m), "y": y, "b": round(16 * self.m), "h": t["h"], "enabled": greens > 20 * self.m, "part": "ribbon"})

    def yes_button(self, caption):
        """The short “Yes” is often not read: it is always directly to the left of “No”"""
        t = self.lookup("Yes", "dialog:" + caption, 0.95)
        no_button = None if t else self.lookup("No", "dialog:" + caption, 0.9)
        f = no_button and next((d for d in self.dialogs if d["title"] == caption and d["id"] in self.dialog_images), None)
        if not f:
            return t
        # both buttons have the same width, with a gap of 8 pixels between them
        y, r, left_side = no_button["y"] - f["y"] + no_button["h"] // 2, round(6 * self.m), no_button["x"] - f["x"]
        band = self.dialog_images[f["id"]].crop((0, y - r, left_side, y + r)).convert("L")
        raw_bytes = band.tobytes()
        margin = next((i for i in range(left_side - 1, -1, -1) if max(raw_bytes[i::left_side]) < 215), None)
        return margin is not None and dict(no_button, text="Yes", x=no_button["x"] - 2 * (left_side + no_button["b"] // 2 - margin) - round(8 * self.m)) or None

    def in_tab_row(self, t):
        return t["part"] == "ribbon" and 25 * self.m < t["y"] - self.primary["y"] < 50 * self.m

    def lookup(self, text, part=None, strict=0.8):
        """Best match with a label, or None; part "ribbon_tab" searches the tab row only"""
        tgts = [z for z in (simplify(text),) if z]
        if not tgts:
            return None
        best, val, number = None, 0, re.search(r"\d+$", text.strip())
        for t in self.labels:
            other = number and re.search(r"\d+$", t["text"].strip())
            if other and other[0] != number[0]:  # “Extrude 2” is not “Extrude 1”
                continue
            if part and not (self.in_tab_row(t) if part == "ribbon_tab" else t["part"].startswith(part)):
                continue
            actual = simplify(t["text"])
            if not actual:
                continue
            w = 1.0 if actual in tgts else max(difflib.SequenceMatcher(None, z, actual).ratio() for z in tgts)
            for tgt in tgts:
                if w < 1 and len(tgt) >= 4 and tgt in actual:  # remnants of icons stick to the text
                    w = max(w, 0.97 - 0.02 * (len(actual) - len(tgt)))
            # on a tie: dialog before ribbon before menus and tooltips without a title before tree
            w += 0.001 if t["part"] == "dialog:" else {"d": 0.004, "r": 0.003}.get(t["part"][0], 0)
            if t["part"].startswith("dialog:") and self.dialogs:  # with several open dialogs the topmost one counts
                w -= 0.0002 * next((i for i, d in enumerate(self.dialogs) if d["x"] <= t["x"] < d["x"] + d["b"] and d["y"] <= t["y"] < d["y"] + d["h"]), 0)
            if t["part"] == "ribbon" and t["y"] - self.primary["y"] + t["h"] / 2 > 131 * self.m:
                w -= 0.1  # group names in the bottom row are sometimes the same as a button above them
            w -= 1e-8 * t["y"]  # of two equal labels the upper one
            if w > val:
                best, val = t, w
        return best if val >= strict else None

    def _field_box(self, x, y):
        """Left and right edge of the input field to the right of x: two continuous dark lines"""
        m, r = self.m, round(6 * self.m)
        wnd = next((d for d in self.dialogs if d["x"] <= x < d["x"] + d["b"] and d["y"] <= y < d["y"] + d["h"] and d["id"] in self.dialog_images), self.primary)
        image, far = (self.image, 180) if wnd is self.primary else (self.dialog_images[wnd["id"]], 700)
        l, o = round(x - wnd["x"]) + 1, round(y - wnd["y"]) - r
        band = image.crop((l, o, min(l + round(far * m), image.width), o + 2 * r)).convert("L")
        raw_bytes, b = band.tobytes(), band.width
        strokes = [i for i in range(b) if max(raw_bytes[i::b]) < 215]
        right_side = strokes and next((i for i in strokes if i > strokes[0] + 25 * m), None)
        return (x + 1 + strokes[0], x + 2 + right_side) if right_side else None

    def button_rect(self, t):
        """Rectangle of the whole button belonging to a label, including its icon: (x, y, b, h)"""
        m, (x, y, b, h) = self.m, (t["x"], t["y"], t["b"], t["h"])
        if t.get("field"):  # input field next to (“Radius:”) or below its heading
            if t["text"].endswith(":") or t["part"].startswith("dialog"):
                l, r = self._field_box(x + b, y + h / 2) or (x + b + 3 * m, x + b + 77 * m)
                return (round(l), round(y - 5 * m), round(r - l), round(h + 10 * m))
            return (round(x - 3 * m), round(y + h + 5 * m), round(136 * m), round(26 * m))
        if t["part"] == "ribbon":
            at_top = y - self.primary["y"]
            if at_top < 50 * m:  # tab row
                return (round(x - 12 * m), round(y - 5 * m), round(b + 24 * m), round(h + 10 * m))
            if t.get("large") or 99 * m <= at_top + h / 2 <= 112 * m:  # large button: icon above
                return (round(x - 5 * m), round(self.primary["y"] + 54 * m), round(b + 10 * m), round(72 * m))
            if at_top > 126 * m:  # group name
                return (round(x - 5 * m), round(y - 4 * m), round(b + 20 * m), round(h + 8 * m))
            return (round(x - 25 * m), round(y - 5 * m), round(b + 30 * m), round(h + 10 * m))
        if t["part"] == "tree":
            return (round(x - 24 * m), round(y - 4 * m), round(b + 30 * m), round(h + 8 * m))
        return (round(x - 8 * m), round(y - 6 * m), round(b + 16 * m), round(h + 12 * m))

    def in_sketch(self):
        """Creo does not report the sketch inside Sweep and similar features as a tool; only its ribbon gives it away"""
        return open_tool() == "Sketch" or any(t["part"] == "ribbon" and simplify(t["text"]) == simplify("Construction Mode") for t in self.labels)

    def sketch_dims(self):
        """Dimensions that can be read in the sketch, from top to bottom"""
        b = self.regions["view"]
        b = (b[0], b[1] + round(30 * self.m), b[2], b[3])
        corner = (self.primary["x"], self.primary["y"])
        # Second pass with the dimension colors only, otherwise they get lost on the gray body
        from PIL import ImageChops as c
        reds, greens, blues = self.image.convert("RGB").split()
        over = lambda p, q, shift: c.subtract(p, q).point(lambda v: 255 if v > shift else 0)
        below = lambda p, val: p.point(lambda v: 255 if v < val else 0)
        colored = c.multiply(over(blues, reds, 90), over(greens, reds, 60))  # weak: light blue
        colored = c.lighter(colored, c.multiply(over(greens, reds, 90), over(greens, blues, 90)))  # selected: green
        colored = c.lighter(colored, c.multiply(c.multiply(below(reds, 90), below(greens, 90)), below(c.invert(blues), 165)))  # strong: dark blue
        mask, colored = colored, c.invert(colored).convert("RGB")
        found = []
        mx, my, r = (b[0] + b[2]) // 2, (b[1] + b[3]) // 2, round(60 * self.m)
        quarters = [(b[0], b[1], mx + r, my + r), (mx - r, b[1], b[2], my + r), (b[0], my - r, mx + r, b[3]), (mx - r, my - r, b[2], b[3])]
        for regions in ([b], quarters):  # only if nothing is found at first glance, look again in four parts at twice the size
            for t in [t for v in regions for image in (self.image, colored) for t in read_in(image, v, corner)]:
                m = re.fullmatch(r"(?:\D{0,3}|\d\s+)(\d+[.,]\d+|\d{2,4})", t["text"].strip())  # Ø is sometimes read as 0
                if m and not any(abs(t["x"] - u["x"]) < 30 * self.m and abs(t["y"] - u["y"]) < 10 * self.m for u in found):
                    found.append(dict(t, text=m[1], part="view"))
            if self.in_sketch() and any(re.search(r"[.,]\d\d$", t["text"]) for t in found):
                found = [t for t in found if re.search(r"[.,]\d", t["text"])]  # every dimension has decimal places there, the rest are misread icons
            if found:
                break
        if not found and self.in_sketch():
            found = self._dimension_tags(mask, b)
        return sorted(found, key=lambda t: t["y"])

    def _dimension_tags(self, mask, b):
        """At least locate dimensions whose number is not readable: colored lettering on its light label"""
        from PIL import ImageFilter
        part = mask.crop(b)
        small = part.reduce(3).point(lambda v: 255 if v else 0).filter(ImageFilter.MaxFilter(5))
        width_px, raw_bytes = small.width, bytearray(small.tobytes())
        found = []
        for start in range(len(raw_bytes)):
            if not raw_bytes[start]:
                continue
            raw_bytes[start], stack, xs, ys = 0, [start], [], []
            while stack:
                p = stack.pop()
                xs.append(p % width_px)
                ys.append(p // width_px)
                for q in (p - 1, p + 1, p - width_px, p + width_px):
                    if 0 <= q < len(raw_bytes) and raw_bytes[q]:
                        raw_bytes[q] = 0
                        stack.append(q)
            l, o, r, u = min(xs) * 3 + 6, min(ys) * 3 + 6, max(xs) * 3 - 3, max(ys) * 3 - 3  # take off the widening again
            if not (18 * self.m < r - l < 90 * self.m and 7 * self.m < u - o < 20 * self.m):
                continue
            points = list(self.image.crop((b[0] + l, b[1] + o, b[0] + r, b[1] + u)).convert("RGB").get_flattened_data())
            if sum(1 for p in points if min(p) > 210) > 0.4 * len(points):
                found.append({"text": "?", "x": b[0] + l + self.primary["x"], "y": b[1] + o + self.primary["y"], "b": r - l, "h": u - o, "enabled": True, "part": "view"})
        return found

    def refine(self, part="ribbon"):
        """Second look at the ribbon, piece by piece: reading it as a whole sometimes misses a label.
        In the model tree the dotted frame around the last clicked entry gets in the way. In dialogs a larger image helps."""
        if part not in ("ribbon", "tree", "dialog") or part in self.reread:
            return False
        self.reread.add(part)
        overlap = lambda t, v: min(t["x"] + t["b"], v["x"] + v["b"]) > max(t["x"], v["x"]) and min(t["y"] + t["h"], v["y"] + v["h"]) > max(t["y"], v["y"])
        if part == "dialog":
            for d in self.dialogs:
                if d["id"] in self.dialog_images:
                    name = "dialog:" + d["title"]
                    for t in read_in(self.dialog_images[d["id"]], None, (d["x"], d["y"]), 3):
                        below = [v for v in self.labels if v["part"] == name and overlap(t, v)]
                        if all(len(v["text"]) < len(t["text"]) for v in below):  # so far only a part of the label or nothing at all
                            self.labels = [v for v in self.labels if v not in below] + [dict(t, part=name)]
            return True
        l, o, r, u = self.regions[part]
        corner, image = (self.primary["x"], self.primary["y"]), self.image
        if part == "tree":
            image, pieces = without_dotted_frame(self.image.crop((0, 0, r, u))), [(l, o, r, u)]
        else:
            o, width_px = o + round(50 * self.m), round(520 * self.m)
            pieces = [(x, o, min(r, x + width_px), u) for x in range(l, r, round(400 * self.m))]
        with concurrent.futures.ThreadPoolExecutor(4) as p:
            for found in p.map(lambda s: read_in(image, s, corner, 3, (lambda w: 5 * self.m) if part == "ribbon" else None), pieces):
                for t in found:
                    if not any(overlap(t, v) for v in self.labels):
                        self.labels.append(dict(t, part=part))
        self._two_line_labels()
        return True

    def active_tab(self):
        """The tab with the light background"""
        for t in self.labels:
            if self.in_tab_row(t):
                px = self.image.getpixel((max(0, t["x"] - self.primary["x"] - round(4 * self.m)), t["y"] - self.primary["y"] + t["h"] // 2))
                if min(px) > 200:
                    return t["text"]
        return None


# Tabs as they are called in the log. When a tab is opened for the first time, Creo sometimes still loads and the picture lags behind
TABS = {"Model": "Model", "Analysis": "Analysis", "discovery": "Live Simulation", "Annotate": "Annotate", "Tools": "Tools",
          "View": "View", "Flex_Modeling": "Flexible Modeling", "Applications": "Applications"}

# fixed icons without a label: position at 100 % scaling, measured from the edge of the main window
# (x negative: from the right, y negative: from the bottom)
SYMBOLS = {
    "new": (92, 12), "open": (116, 12), "save": (140, 12), "undo": (164, 12), "redo": (201, 12),
    "regenerate (quick access)": (239, 12), "window": (264, 12), "close window": (303, 12),
    "command search": (-45, 36), "minimize ribbon": (-62, 36), "help": (-7, 36),
    "flip depth direction": (291, 87),  # on the Extrude tab
    "model tree": (16, -20), "browser": (41, -20), "full screen": (66, -20), "find": (-203, -20), "selection filter": (-70, -20),
}


# ---------------------------------------------------------------- Controlling Creo
def send_input(wnd, *actions):
    """Send clicks and keys to a Creo window without moving the real mouse"""
    tool = next((p for p in (os.path.dirname(HERE) + "/tools/creo-click.py", BASE + "/tools/creo-click.py") if os.path.exists(p)), None)
    if not tool:
        raise CreoError("creo-click.py is missing. Please run ./install.sh --desktop.")
    r = subprocess.run([sys.executable, tool, wnd["id"], *actions], capture_output=True, text=True, timeout=60)
    if r.returncode:
        if "X Error" in r.stderr and not wnd.get("main") and all(f["id"] != wnd["id"] for f in _window_list()):
            return  # the window closed in response to the input
        raise CreoError("Click not possible: " + (r.stderr.strip().splitlines() or ["unknown"])[-1])


def window_at(x, y):
    """The topmost Creo window at a position on the screen"""
    all_items = _window_list()
    hits = [f for f in all_items if not f["main"] and f["x"] <= x < f["x"] + f["b"] and f["y"] <= y < f["y"] + f["h"]]
    return min(hits, key=lambda f: f["b"] * f["h"]) if hits else next((f for f in all_items if f["main"]), None)


def click_at(x, y, variant="c"):
    f = window_at(x, y) or window_or_error()
    send_input(f, "%s:%d,%d" % (variant, x - f["x"], y - f["y"]))


def part_template(name):
    """A practice part. Creo builds it itself the first time, because this repo contains no Creo files."""
    path = "%s/parts/%s.1" % (BASE, name)
    if not os.path.exists(path):
        folder = next((d for d in (os.path.dirname(HERE) + "/tests", BASE + "/tests") if os.path.exists(d + "/build_parts.py")), None)
        if not folder:
            raise CreoError("build_parts.py is missing. Please run ./install.sh --desktop.")
        sys.path.insert(0, folder)
        import build_parts

        def size():
            w = window_or_error()
            return w["b"], w["h"]

        launch_creo()
        try:
            build_parts.build(creoson.call, trail_file, size, lambda x, y: send_input(window_or_error(), "c:%d,%d" % (x, y)), BASE, BASE + "/parts", [name])
        except build_parts.BuildError as e:
            raise CreoError("The practice part could not be built: %s" % e)
    return path


def click_into_field(x, y):
    """Click into an input field on the ribbon. A panel of the tool can swallow the first key afterwards (the field loses the focus):
    so check with a harmless key and click again if necessary."""
    t = trail_file()
    for _ in range(3):
        offset = os.path.getsize(t) if t else 0
        click_at(x, y)
        time.sleep(0.4)
        send_input(window_or_error(), "k:Shift_L")
        time.sleep(0.8)
        with open(t, "rb") as f:
            f.seek(offset)
            if b"~ FocusOut" not in f.read():
                return


def close_tool(ok=True, max_wait=20):
    """Closes the open tool with its OK or Cancel button, like a user would. Returns its name."""
    name = open_tool()
    if not name:
        raise CreoError("No tool is open.")
    if name == EDIT_DIMS:
        send_input(window_or_error(), "k:Escape")
        time.sleep(1.2)
        if open_tool() == EDIT_DIMS:
            raise CreoError("Dimensions are still shown for editing in the model. Please click once on empty space.")
        return name
    word = "OK" if ok else "Cancel"
    a = Snapshot(("ribbon",))
    if not a.lookup(word, "ribbon", 0.95):
        t = a.lookup(name, "ribbon_tab", 0.75)
        if t:
            click_at(t["x"] + t["b"] // 2, t["y"] + t["h"] // 2)
            time.sleep(1)
            a = Snapshot(("ribbon",))
    t = a.lookup(word, "ribbon", 0.95)
    if (t and not t["enabled"]) or (not t and ok and a.lookup("Cancel", "ribbon", 0.95)):
        prompt = [e["text"] for e in Trail(from_now=False).new() if e["kind"] == "message" and e["level"] == "prompt"]
        raise CreoError("“OK” is still grayed out, the tool “%s” is missing an input. Creo asks: %s" % (name, prompt[-1] if prompt else "-"))
    if not t:
        raise CreoError("The “%s” button of “%s” is not visible. Is the sketch open right now?" % (word, name))
    click_at(t["x"] + t["b"] // 2, t["y"] + t["h"] // 2)
    end_at = time.time() + max_wait
    while time.time() < end_at:
        if open_tool() != name:
            return name
        d = dialogs()
        if d and not ok and d[0]["title"].lower() in ("confirm cancel", "confirmation"):  # “really cancel?” – yes, that is exactly what was asked for
            a = Snapshot(())
            if any(w in t["text"] for t in a.labels for w in ("terminate", "Creo Parametric", "unsaved")):
                raise CreoError("Creo is asking whether it should exit completely. The user should decide this.")
            t = a.yes_button(d[0]["title"])
            if t:
                click_at(t["x"] + t["b"] // 2, t["y"] + t["h"] // 2)
                time.sleep(1)
                continue
        if d:
            break
        time.sleep(0.2)
    raise CreoError("“%s” is still open.%s" % (name, "".join(" Dialog: " + d["title"] for d in dialogs())))


# ---------------------------------------------------------------- Highlighting in the model (J-Link)
def wine_env():
    env = desktop_env()
    w = BASE + "/wine/bin"
    if os.path.exists(w + "/wine"):
        env["PATH"] = w + ":" + env.get("PATH", "/usr/bin:/bin")
    common_files = max(glob.glob(PREFIX + "/drive_c/Program Files/PTC/Creo */Common Files"), default="")
    p = win(common_files).replace("/", "\\")
    env.update(WINEPREFIX=PREFIX, WINEARCH="win64", WINEDEBUG="-all", WINEDLLOVERRIDES="winemenubuilder.exe=d", PROE_COMMON=p,
               PROE_ENV="x86e_win64", PRO_COMM_MSG_EXE=p + "\\x86e_win64\\obj\\pro_comm_msg.exe",
               WINEPATH=p + "\\x86e_win64\\lib;" + p + "\\x86e_win64\\obj", CREO_LOCAL_PORT=str(PORT))
    if os.path.exists(BASE + "/creo-ports.so"):
        env["LD_PRELOAD"] = BASE + "/creo-ports.so"
    return env, p


class Pointer:
    """Java helper program that colors items in the open model and lets them be picked"""

    def __init__(self):
        self.p = None
        self._lock = threading.Lock()

    def _launch(self):
        java = sorted(glob.glob(BASE + "/java/jdk*/bin/java.exe"))
        if not java or not os.path.exists(DATA_DIR + "/classes/CreoPointer.class"):
            raise CreoError("Highlighting in the model is not set up: run ./install.sh --mcp (needs Java and Creoson).")
        env, p = wine_env()
        self.p = subprocess.Popen(["wine", java[-1], "--enable-native-access=ALL-UNNAMED", "-Xmx128m", "-cp",
                                   win(DATA_DIR + "/classes") + ";" + p + "\\text\\java\\pfcasync.jar", "CreoPointer"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                  errors="replace", bufsize=1, env=env, cwd=DATA_DIR, start_new_session=True)
        if not self._next_line(30):
            raise CreoError("The helper program for highlighting does not start.")

    def _next_line(self, time_limit):
        done = []

        def read_line():
            for z in self.p.stdout:
                if z.startswith("{"):
                    done.append(json.loads(z))
                    return

        t = threading.Thread(target=read_line, daemon=True)
        t.start()
        t.join(time_limit)
        return done[0] if done else None

    def call(self, *fields, time_limit=30):
        with self._lock:
            if creo_pid() is None:
                raise CreoError("Creo is not open.")
            check_crash()
            open_now = open_tool() if fields[0] != "window" else None
            if open_now:
                raise CreoError("The tool “%s” is open in Creo, and until it is closed Creo provides no model data." % open_now)
            # do not even try to connect: otherwise Creo reports a “communication problem” after closing
            wnd = next((d["title"] for d in dialogs() if d["title"].strip()), None) if fields[0] != "window" else None
            if wnd:
                raise CreoError("The window “%s” is open in Creo, and until it is closed Creo provides no model data." % wnd)
            if self.p is None or self.p.poll() is not None:
                self._launch()
            for _ in range(5):
                try:
                    self.p.stdin.write("\t".join(str(f).replace("\t", " ").replace("\n", " ") for f in fields) + "\n")
                    self.p.stdin.flush()
                    a = self._next_line(time_limit)
                except OSError:
                    a = None
                if a is None or a.get("error") != "XToolkitCantModify":
                    break
                time.sleep(1)  # Creo is still setting up a part that was just opened and refuses until it is done
            if a is None:
                self.dismiss()
                raise CreoError("Creo does not answer the helper program. Is a dialog or tool open right now?")
        if "error" in a:
            raise CreoError({"XToolkitNotFound": "Not found in Creo or no connection.", "XToolkitBusy": "Creo is busy right now."}
                         .get(a["error"], a["error"]))
        return a

    def dismiss(self):
        """Never kill it: the program signs off from Creo by itself as soon as Creo has time, and then ends"""
        if self.p and self.p.poll() is None:
            try:
                self.p.stdin.close()
            except OSError:
                pass
        self.p = None


pointer = Pointer()


class Projection:
    """Converts model points to pixels as long as the view is not rotated."""

    def __init__(self):
        a = pointer.call("view")
        self.m, self.zoom, self.pan, g = a["matrix"], a["zoom"], a["pan"], a.get("graphics")
        if not g:
            raise CreoError("The 3D view is not visible.")
        b = a.get("browser")
        if b and b[0] < g[0] + g[2] / 2 < b[0] + b[2]:
            raise CreoError("The browser covers the 3D view. It can be closed with the second icon at the bottom left.")
        self.raw_pan = self.pan
        self._layout(g)

    def _layout(self, g):
        # Creo calculates in an area of 1000 x 833.3 units that is centered in the 3D view;
        # the top strip (15 pixels at 100 %) is not part of it
        self.view = list(g)
        at_top = round(15 * ui_scale())
        g = [g[0], g[1] + at_top, g[2], g[3] - at_top]
        self.k = min(g[2] / 1000, g[3] / (1000 / 1.2))
        self.x0, self.y0 = g[0] + g[2] / 2, g[1] + g[3] / 2
        self.pan = [self.raw_pan[0] * 1000, self.raw_pan[1] * 1.024 * (g[3] + at_top) / self.k]  # units determined by measurement
        self.ident = (tuple(self.m), self.zoom, tuple(self.pan), tuple(g))

    def follow(self):
        """While a tool is open, Creo does not give out the view. But it logs a new size, e.g. when the row with the sheets
        below the 3D view disappears. Returns True if something has changed."""
        try:
            with open(trail_file(), "rb") as f:
                f.seek(max(0, os.path.getsize(f.name) - 200000))
                sizes = re.findall(rb"^< \S+ [\d.]+ (\d+) \d+ \d+ (\d+) ", f.read(), re.M)
        except (OSError, TypeError):
            return False
        if not sizes or [int(v) for v in sizes[-1]] == self.view[2:]:
            return False
        self._layout(self.view[:2] + [int(v) for v in sizes[-1]])
        return True

    def __call__(self, x, y, z):
        m = self.m
        u = x * m[0] + y * m[4] + z * m[8] + m[12]
        v = x * m[1] + y * m[5] + z * m[9] + m[13]
        u, v = u * self.zoom + self.pan[0], v * self.zoom + self.pan[1]
        return round(self.x0 + (u - 500) * self.k), round(self.y0 - (v - 500 / 1.2) * self.k)


# ---------------------------------------------------------------- MCP over standard input
class McpServer:
    def __init__(self, name, server_version, instructions):
        self.name, self.server_version, self.instructions = name, server_version, instructions
        self.tools, self.templates = {}, {}
        self._out_lock = threading.Lock()

    def tool(self, description, required=(), read_only=False, **fields):
        """Register a function as a tool; fields: name={JSON schema}"""
        def register(f):
            schema = {"type": "object", "properties": fields, "additionalProperties": False}
            if required:
                schema["required"] = list(required)
            self.tools[f.__name__] = (f, {"name": f.__name__, "description": description, "inputSchema": schema,
                                              "annotations": {"readOnlyHint": read_only, "openWorldHint": False}})
            return f
        return register

    def tmpl(self, name, description, text, **fields):
        self.templates[name] = ({"name": name, "description": description,
                                "arguments": [{"name": k, "description": v, "required": False} for k, v in fields.items()]}, text)

    def send(self, d):
        with self._out_lock:
            sys.stdout.write(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n")
            sys.stdout.flush()

    @staticmethod
    def content(r):
        """Result of a tool as MCP content: text, data or (data, [images as PIL])"""
        images = []
        if isinstance(r, tuple):
            r, images = r
        parts = []
        if r is not None:
            parts.append({"type": "text", "text": r if isinstance(r, str) else json.dumps(r, ensure_ascii=False, indent=1)})
        for b in images:
            import base64
            buffer = io.BytesIO()
            b.save(buffer, "JPEG", quality=85)
            parts.append({"type": "image", "data": base64.b64encode(buffer.getvalue()).decode(), "mimeType": "image/jpeg"})
        return parts or [{"type": "text", "text": "ok"}]

    def _call(self, nr, p):
        name = p.get("name")
        try:
            if name not in self.tools:
                raise CreoError("Unknown tool: %s" % name)
            f, schema = self.tools[name]
            a = p.get("arguments") or {}
            missing = [k for k in schema["inputSchema"].get("required", []) if k not in a]
            unexpected = [k for k in a if k not in schema["inputSchema"]["properties"]]
            if missing or unexpected:
                raise CreoError("Wrong arguments for %s. Missing: %s. Unknown: %s." % (name, ", ".join(missing) or "-", ", ".join(unexpected) or "-"))
            r = {"content": self.content(f(**a))}
        except CreoError as e:
            r = {"content": [{"type": "text", "text": str(e)}], "isError": True}
        except Exception as e:
            r = {"content": [{"type": "text", "text": "%s: %s" % (type(e).__name__, e)}], "isError": True}
        self.send({"jsonrpc": "2.0", "id": nr, "result": r})

    def serve(self):
        for z in sys.stdin:
            try:
                m = json.loads(z)
            except ValueError:
                continue
            if not isinstance(m, dict) or "id" not in m or "method" not in m:
                continue
            nr, variant, p = m["id"], m["method"], m.get("params") or {}
            if variant == "initialize":
                self.send({"jsonrpc": "2.0", "id": nr, "result": {
                    "protocolVersion": p.get("protocolVersion") or "2024-11-05",
                    "capabilities": {"tools": {"listChanged": False}, **({"prompts": {"listChanged": False}} if self.templates else {})},
                    "serverInfo": {"name": self.name, "version": self.server_version}, "instructions": self.instructions}})
            elif variant == "ping":
                self.send({"jsonrpc": "2.0", "id": nr, "result": {}})
            elif variant == "tools/list":
                self.send({"jsonrpc": "2.0", "id": nr, "result": {"tools": [w[1] for w in self.tools.values()]}})
            elif variant == "tools/call":
                threading.Thread(target=self._call, args=(nr, p), daemon=True).start()
            elif variant == "prompts/list":
                self.send({"jsonrpc": "2.0", "id": nr, "result": {"prompts": [v[0] for v in self.templates.values()]}})
            elif variant == "prompts/get" and p.get("name") in self.templates:
                text = self.templates[p["name"]][1](**(p.get("arguments") or {}))
                self.send({"jsonrpc": "2.0", "id": nr, "result": {"messages": [{"role": "user", "content": {"type": "text", "text": text}}]}})
            elif variant == "resources/list":
                self.send({"jsonrpc": "2.0", "id": nr, "result": {"resources": []}})
            else:
                self.send({"jsonrpc": "2.0", "id": nr, "error": {"code": -32601, "message": "Unknown: " + str(variant)}})
