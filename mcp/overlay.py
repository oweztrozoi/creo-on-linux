#!/usr/bin/env python3
"""Draws highlights, callouts and the lesson panel on top of Creo.

Started by creo-tutor. One JSON object per input line; the keys it contains replace
the previous state:
  creo     window ID of the Creo main window that everything sits on
  markers  [{x, y, b, h, text, nr, tint, kind, at_top}]  frames around controls, kind "point" for 3D positions,
           at_top: also above open menus
  lines    {tint, polylines: [[x,y,x,y,...], ...]}    outlines in the 3D model
  panel    {title, text, step, total, buttons: [[name, label], ...], hint, praise} or null
  pointer  {from: [x,y], to: [x,y]}               a mouse pointer shows the move (the real mouse stays where it is)
Output: {"button": name} when something was pressed on the panel.
All values in pixels. Clicks pass through the highlights.

No window is ever closed or hidden, only moved: some window manager effects hold on to
closed windows and keep drawing them. After a few hundred highlights the whole screen then
stutters (as happened with KWin and custom animations).
"""
import collections, ctypes, json, os, re, signal, sys, threading

os.environ["QT_QPA_PLATFORM"] = "xcb"  # only this way do the windows sit exactly over those of Creo
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
from PyQt6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPolygonF, QTextDocument, QWindow
from PyQt6.QtWidgets import QApplication, QWidget

M = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0  # scale factor of the display
COLORS = {"orange": "#ff8c00", "green": "#22c55e", "red": "#ef4444", "blue": "#3b82f6", "yellow": "#facc15", "purple": "#a855f7"}
DARK, LIGHT, GRAY = QColor(22, 26, 34, 244), QColor("#ffffff"), QColor("#9aa4b2")
F = Qt.WindowType


def tint(name):
    return QColor(COLORS.get(name or "orange", name if str(name).startswith("#") else COLORS["orange"]))


def make_font(extent, bold=False):
    f = QFont("Noto Sans")
    f.setPixelSize(round(extent * M))
    f.setBold(bold)
    return f


def to_html(t):
    t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    t = re.sub(r"\*\*(.+?)\*\*", r'<b style="color:#ffb454">\1</b>', t)
    t = re.sub(r"`(.+?)`", r'<span style="color:#9ddcff">\1</span>', t)
    return t.replace("\n", "<br>")


def document(text, width_px, extent):
    d = QTextDocument()
    d.setDefaultFont(make_font(extent))
    d.setHtml('<div style="color:white">%s</div>' % to_html(text))
    d.setDocumentMargin(0)
    d.setTextWidth(width_px)
    return d


class Mover:
    """Moves windows the way a pager does (_NET_MOVERESIZE_WINDOW).

    If a window moves itself, KWin pushes it back into the work area: a highlight at the bottom edge
    then ends up in the middle of the picture as soon as any screen has a panel there.
    """

    class Message(ctypes.Structure):
        _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                    ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong), ("format", ctypes.c_int), ("l", ctypes.c_long * 5),
                    ("rest", ctypes.c_long * 12)]

    def __init__(self):
        x = self.x = ctypes.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XInternAtom.argtypes, x.XInternAtom.restype = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int], ctypes.c_ulong
        x.XDefaultRootWindow.argtypes, x.XDefaultRootWindow.restype = [ctypes.c_void_p], ctypes.c_ulong
        x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
        x.XFlush.argtypes = [ctypes.c_void_p]
        x.XGetWindowProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long, ctypes.c_long, ctypes.c_int, ctypes.c_ulong] + [ctypes.c_void_p] * 5
        x.XSetTransientForHint.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong]
        x.XGetGeometry.argtypes = [ctypes.c_void_p, ctypes.c_ulong] + [ctypes.c_void_p] * 7
        x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        x.XFree.argtypes = [ctypes.c_void_p]
        # a window may disappear between finding and querying it
        self.silent = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda *_: 0)
        self.d = x.XOpenDisplay(None)
        self.base_root, self.variant = x.XDefaultRootWindow(self.d), x.XInternAtom(self.d, b"_NET_MOVERESIZE_WINDOW", 0)
        self.stack, self.wm_class = x.XInternAtom(self.d, b"_NET_CLIENT_LIST_STACKING", 0), x.XInternAtom(self.d, b"WM_CLASS", 0)

    def window_property(self, wnd, name):
        type_, form, n, rest, p = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
        if self.x.XGetWindowProperty(self.d, wnd, name, 0, 4096, 0, 0, *(ctypes.byref(v) for v in (type_, form, n, rest, p))) or not p:
            return b"" if name == self.wm_class else []
        val = ctypes.string_at(p, n.value) if form.value == 8 else list((ctypes.c_ulong * n.value).from_address(p.value))
        self.x.XFree(p)
        return val

    def topmost_window(self, primary):
        """The topmost small Creo window (open panel, dialog), otherwise the main window"""
        old = self.x.XSetErrorHandler(self.silent)
        try:
            wm_class = self.window_property(primary, self.wm_class)
            for f in reversed(self.window_property(self.base_root, self.stack)):
                if f != primary and wm_class and self.window_property(f, self.wm_class) == wm_class:
                    w, z = ctypes.c_ulong(), [ctypes.c_int(0) for _ in range(6)]
                    if self.x.XGetGeometry(self.d, f, ctypes.byref(w), *(ctypes.byref(v) for v in z)) and z[2].value > 120 * M and z[3].value > 60 * M:
                        return f
            return primary
        finally:
            self.x.XSync(self.d, 0)
            self.x.XSetErrorHandler(old)

    def attach(self, wnd, at):
        self.x.XSetTransientForHint(self.d, int(wnd.winId()), at)
        self.x.XSync(self.d, 0)

    def __call__(self, wnd, r):
        # top left corner as reference (1), x, y, width and height valid (0xF00), sender is a pager (2 << 12)
        n = self.Message(33, 0, 1, self.d, int(wnd.winId()), self.variant, 32, (ctypes.c_long * 5)(0x2F01, r.x(), r.y(), r.width(), r.height()))
        self.x.XSendEvent(self.d, self.base_root, 0, 0x180000, ctypes.byref(n))
        self.x.XFlush(self.d)


class Layer(QWidget):
    """Transparent window attached to Creo: it lies above Creo, but not above other programs."""

    creo, corner, mover = None, QPoint(0, 0), None
    over, all_items = None, []  # window the layers are currently attached to

    def __init__(self, click_through=True, topmost=False):
        variant = (F.Tool | F.X11BypassWindowManagerHint if topmost else F.Tool) | F.FramelessWindowHint | F.NoDropShadowWindowHint | F.WindowDoesNotAcceptFocus
        super().__init__(None, variant | F.WindowTransparentForInput if click_through else variant)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_X11DoNotAcceptFocus)
        self.active, self.unmanaged = False, topmost
        if not topmost:
            Layer.all_items.append(self)

    @staticmethod
    def reattach():
        """Attach to the topmost Creo window: along with a layer, the window manager always raises the window it is attached to.
        If that were always the main window, open panels would disappear behind it."""
        if not Layer.creo:
            return
        Layer.mover = Layer.mover or Mover()
        at_top = Layer.mover.topmost_window(Layer.creo)
        if at_top != Layer.over:
            Layer.over = at_top
            for e in Layer.all_items:
                if e.isVisible():
                    Layer.mover.attach(e, at_top)
                    if e.active:
                        e.raise_()

    def move_to(self, r):
        if self.unmanaged:  # bypassing the window manager
            self.setGeometry(r)
            return
        Layer.mover = Layer.mover or Mover()
        Layer.mover(self, r)

    def present(self, r):
        self.active = True
        Layer.reattach()
        if self.isVisible():
            self.move_to(r)
            self.update()
        else:
            self.setGeometry(r)
            self.winId()
            if Layer.creo:
                self.windowHandle().setTransientParent(QWindow.fromWinId(Layer.over or Layer.creo))
            self.show()
            self.move_to(r)
        self.raise_()

    def conceal(self):
        """Keep the window but shrink it to a transparent dot"""
        if self.active:
            self.active = False
            self.move_to(QRect(Layer.corner, QSize(1, 1)))
            self.update()

    def paintEvent(self, _):
        if self.active:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.paint(p)


class Frame(Layer):
    """Pulsing frame around a control or point in the model"""

    def setup(self, m):
        self.m, self.tick = m, 0
        margin = round(9 * M)
        self.inner = QRect(margin, margin, m["b"], m["h"])
        self.present(QRect(m["x"] - margin, m["y"] - margin, m["b"] + 2 * margin, m["h"] + 2 * margin))

    def step(self):
        """Pulse briefly to catch the eye, then stay still"""
        if not self.active or self.tick >= 80:
            return False
        self.tick += 1
        self.update()
        return True

    def paint(self, p):
        c = tint(self.m.get("tint"))
        pulse = abs(self.tick % 40 - 20) / 20
        rounded = self.inner.height() / 2 if self.m.get("kind") == "point" else 5 * M
        for width_px, opacity in ((9 * M * (0.5 + pulse / 2), 60), (3.2 * M, 255)):
            c.setAlpha(opacity)
            p.setPen(QPen(c, width_px))
            p.drawRoundedRect(QRectF(self.inner), rounded, rounded)


class Bubble(Layer):
    """Text with an arrow to a highlight"""

    def setup(self, m, bounds, occupied):
        self.c = tint(m.get("tint"))
        self.nr = m.get("nr")
        self.r = round(11 * M)
        space = round(26 * M) if self.nr is not None else 0
        width_px = min(round(330 * M), QFontMetrics(make_font(13.5)).horizontalAdvance(re.sub(r"[*`]", "", m["text"])) + round(8 * M))
        self.d = document(m["text"], width_px, 13.5)
        b = round(self.d.idealWidth()) + 2 * self.r + space
        h = max(round(self.d.size().height()), round(20 * M) if self.nr is not None else 0) + round(1.5 * self.r)
        arrow, gap = round(9 * M), round(10 * M)
        mx, my = m["x"] + m["b"] // 2, m["y"] + m["h"] // 2
        self.space, self.arrow = space, arrow
        # find a side with enough room: bottom, top, right, left
        for side in ("b", "t", "r", "l", "b"):
            if side in "bt":
                x = max(bounds.left() + gap, min(mx - b // 2, bounds.right() - b - gap))
                y = m["y"] + m["h"] + gap if side == "b" else m["y"] - gap - h - arrow
                r = QRect(x, y, b, h + arrow)
            else:
                y = max(bounds.top() + gap, min(my - h // 2, bounds.bottom() - h - gap))
                x = m["x"] + m["b"] + gap if side == "r" else m["x"] - gap - b - arrow
                r = QRect(x, y, b + arrow, h)
            if bounds.contains(r) and not any(r.intersects(q) for q in occupied):
                break
        self.side, self.tgt = side, QPoint(mx, my) - r.topLeft()
        self.location = r
        self.present(r)

    def paint(self, p):
        w, h, a = self.width(), self.height(), self.arrow
        box = {"b": QRectF(1, a, w - 2, h - a - 1), "t": QRectF(1, 1, w - 2, h - a - 1), "r": QRectF(a, 1, w - a - 1, h - 2), "l": QRectF(1, 1, w - a - 1, h - 2)}[self.side]
        route = QPainterPath()
        route.addRoundedRect(box, 7 * M, 7 * M)
        if self.side in "bt":
            x = max(box.left() + 2 * a, min(self.tgt.x(), box.right() - 2 * a))
            tip, base = (0, a + 1) if self.side == "b" else (h, h - a - 1)
            corner = [QPointF(x - a, base), QPointF(x, tip), QPointF(x + a, base)]
        else:
            y = max(box.top() + 1.5 * a, min(self.tgt.y(), box.bottom() - 1.5 * a))
            tip, base = (0, a + 1) if self.side == "r" else (w, w - a - 1)
            corner = [QPointF(base, y - a), QPointF(tip, y), QPointF(base, y + a)]
        triangle = QPainterPath()
        triangle.addPolygon(QPolygonF(corner))
        triangle.closeSubpath()
        p.setPen(QPen(self.c, 1.6 * M))
        p.setBrush(DARK)
        p.drawPath(route.united(triangle))
        if self.nr is not None:
            d = 20 * M
            k = QRectF(box.left() + self.r * 0.8, box.center().y() - d / 2, d, d)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self.c)
            p.drawEllipse(k)
            p.setPen(QColor("#101318"))
            p.setFont(make_font(12.5, True))
            p.drawText(k, Qt.AlignmentFlag.AlignCenter, str(self.nr))
        p.translate(box.left() + self.r + self.space, box.center().y() - self.d.size().height() / 2)
        self.d.drawContents(p)


class Outlines(Layer):
    """Bold outlines of model edges"""

    def __init__(self):
        super().__init__()
        self.polylines, self.c = [], tint("orange")

    def setup(self, l):
        if not l or not l.get("polylines"):
            self.conceal()
            return
        self.c = tint(l.get("tint"))
        xs = [v for z in l["polylines"] for v in z[0::2]]
        ys = [v for z in l["polylines"] for v in z[1::2]]
        g = l["bounds"]
        margin = round(8 * M)
        r = QRect(QPoint(min(xs) - margin, min(ys) - margin), QPoint(max(xs) + margin, max(ys) + margin)) & QRect(*g)
        if r.isEmpty():
            self.conceal()
            return
        self.polylines = [QPolygonF([QPointF(x - r.x(), y - r.y()) for x, y in zip(z[0::2], z[1::2])]) for z in l["polylines"]]
        self.present(r)

    def paint(self, p):
        for width_px, opacity in ((7 * M, 70), (2.6 * M, 255)):
            c = QColor(self.c)
            c.setAlpha(opacity)
            p.setPen(QPen(c, width_px, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            for z in self.polylines:
                p.drawPolyline(z)


class GhostCursor(Layer):
    def setup(self, from_pos, to_pos):
        self.from_pos, self.to_pos, self.t = from_pos, to_pos, 0
        g = round(34 * M)
        self.present(QRect(from_pos[0], from_pos[1], g, g))

    def step(self):
        if not self.active:
            return False
        self.t += 1
        s = min(1, self.t / 22)
        s = s * s * (3 - 2 * s)
        g = round(34 * M)
        self.move_to(QRect(round(self.from_pos[0] + (self.to_pos[0] - self.from_pos[0]) * s), round(self.from_pos[1] + (self.to_pos[1] - self.from_pos[1]) * s), g, g))
        self.update()
        if self.t > 46:
            self.conceal()
        return True

    def paint(self, p):
        if 22 < self.t < 38:  # hint at a click
            d = (self.t - 22) * 2 * M
            p.setPen(QPen(tint("orange"), 2 * M))
            p.drawEllipse(QPointF(2, 2), d, d)
        p.scale(M, M)
        p.setPen(QPen(QColor("#101318"), 1.4))
        p.setBrush(QColor("#ffb454"))
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in ((1, 1), (1, 19), (6, 15), (9.5, 22), (12.5, 20.5), (9, 13.8), (15.5, 13.5))]))


class Panel(Layer):
    """Lesson panel with step, text and buttons; can be moved"""

    pressed = pyqtSignal(str)

    def __init__(self):
        super().__init__(click_through=False)
        self.setMouseTracking(True)
        self.t, self.location, self.grip, self.over = None, None, None, None

    def setup(self, t, bounds):
        if not t:
            self.conceal()
            return
        self.t = t
        self.margin = round(18 * M)
        width_px = round(400 * M)
        inner = width_px - 2 * self.margin
        self.text = document(t.get("text", ""), inner, 14.5)
        self.hint = document("**Tip:** " + t["hint"], inner - round(20 * M), 13.5) if t.get("hint") else None
        self.praise = t.get("praise")
        head = round(46 * M)
        h = head + round(10 * M) + round(self.text.size().height())
        self.y_text, self.y_hint = head + round(8 * M), 0
        if self.hint:
            self.y_hint = h + round(14 * M)
            h = self.y_hint + round(self.hint.size().height()) + round(12 * M)
        if self.praise:
            self.y_praise = h + round(10 * M)
            h = self.y_praise + round(20 * M)
        # buttons from right to left, the first one is the most important
        self.panel_buttons, x = [], width_px - self.margin
        height_px, fm = round(32 * M), QFontMetrics(make_font(13.5, True))
        y = h + round(16 * M)
        for name, text in t.get("buttons") or []:
            b = fm.horizontalAdvance(text) + round(26 * M)
            if x - b < self.margin - 2:
                x, y = width_px - self.margin, y + height_px + round(8 * M)
            self.panel_buttons.append((QRect(x - b, y, b, height_px), name, text))
            x -= b + round(8 * M)
        h = y + height_px + round(16 * M) if self.panel_buttons else h + round(18 * M)
        self.closing = QRect(width_px - round(38 * M), round(9 * M), round(28 * M), round(28 * M))
        if self.location is None:
            r = QRect(bounds.right() - width_px - round(22 * M), bounds.bottom() - h - round(48 * M), width_px, h)
        else:  # keep the bottom edge in place so the panel does not jump when it grows
            r = QRect(self.location.x(), self.location.bottom() - h + 1, width_px, h)
        r.moveTop(max(r.top(), bounds.top()))
        self.location = r
        self.present(r)
        self.update()

    def paint(self, p):
        accent = tint("green" if self.praise else "orange")
        p.setPen(QPen(accent, 1.8 * M))
        p.setBrush(DARK)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 12 * M, 12 * M)
        total, step = self.t.get("total") or 0, self.t.get("step") or 0
        p.setFont(make_font(12.5, True))
        p.setPen(accent)
        head = self.t.get("title") or "Creo Tutor"
        right_side = "Step %d of %d" % (step, total) if total else ""
        space = self.width() - 2 * self.margin - round(30 * M)
        p.setFont(make_font(12))
        rb = QFontMetrics(make_font(12)).horizontalAdvance(right_side)
        p.setPen(GRAY)
        p.drawText(QRect(self.margin, round(11 * M), space, round(24 * M)), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, right_side)
        p.setFont(make_font(12.5, True))
        p.setPen(accent)
        p.drawText(QRect(self.margin, round(11 * M), space - rb - round(12 * M), round(24 * M)), Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(make_font(12.5, True)).elidedText(head, Qt.TextElideMode.ElideRight, space - rb - round(12 * M)))
        if total:  # progress
            b, y = self.width() - 2 * self.margin, round(38 * M)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 40))
            p.drawRoundedRect(QRectF(self.margin, y, b, 3 * M), 1.5 * M, 1.5 * M)
            p.setBrush(accent)
            p.drawRoundedRect(QRectF(self.margin, y, b * (step - (0 if self.praise else 1)) / total, 3 * M), 1.5 * M, 1.5 * M)
        p.setPen(QPen(LIGHT if self.over == "close_panel" else GRAY, 1.8 * M))
        z = QRectF(self.closing).adjusted(9 * M, 9 * M, -9 * M, -9 * M)
        p.drawLine(z.topLeft(), z.bottomRight())
        p.drawLine(z.topRight(), z.bottomLeft())
        p.save()
        p.translate(self.margin, self.y_text)
        self.text.drawContents(p)
        p.restore()
        if self.hint:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 180, 84, 30))
            p.drawRoundedRect(QRectF(self.margin, self.y_hint - 8 * M, self.width() - 2 * self.margin, self.hint.size().height() + 16 * M), 6 * M, 6 * M)
            p.save()
            p.translate(self.margin + 10 * M, self.y_hint)
            self.hint.drawContents(p)
            p.restore()
        if self.praise:
            p.setPen(accent)
            p.setFont(make_font(14, True))
            p.drawText(QRect(self.margin, self.y_praise, self.width() - 2 * self.margin, round(20 * M)), Qt.AlignmentFlag.AlignVCenter, "✓ " + self.praise)
        for i, (r, name, text) in enumerate(self.panel_buttons):
            emphasized = i == 0 and text in ("Next", "Done", "OK")
            c = QColor(accent) if emphasized else QColor(255, 255, 255, 32)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c.lighter(115) if self.over == name and emphasized else QColor(255, 255, 255, 60) if self.over == name else c)
            p.drawRoundedRect(QRectF(r), 7 * M, 7 * M)
            p.setPen(QColor("#101318") if emphasized else LIGHT)
            p.setFont(make_font(13.5, True))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

    def hit_test(self, q):
        return "close_panel" if self.closing.contains(q) else next((n for r, n, _ in self.panel_buttons if r.contains(q)), None)

    def mousePressEvent(self, e):
        q = e.position().toPoint()
        if self.hit_test(q) is None:
            self.grip = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self.grip is not None:
            self.location = QRect(e.globalPosition().toPoint() - self.grip, self.size())
            self.move_to(self.location)
            return
        new = self.hit_test(e.position().toPoint())
        if new != self.over:
            self.over = new
            self.setCursor(Qt.CursorShape.PointingHandCursor if new else Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, e):
        if self.grip is not None:
            self.grip = None
            return
        n = self.hit_test(e.position().toPoint())
        if n:
            self.pressed.emit(n)


class Director(QObject):
    job = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self.pool = {}  # (art, always on top) -> windows to reuse
        self.markers, self.pointer = [], GhostCursor()
        self.bounds = QRect(0, 0, 1920, 1080)
        self.outlines, self.panel = Outlines(), Panel()
        self.panel.pressed.connect(lambda n: print(json.dumps({"button": n}), flush=True))
        self.job.connect(self.execute)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.watchdog = QTimer(self)
        self.watchdog.timeout.connect(Layer.reattach)

    def step(self):
        if not any([t.step() for (variant, _), l in self.pool.items() if variant is Frame for t in l] + [self.pointer.step()]):
            self.timer.stop()  # nothing moves: stop requesting frames

    def wnd(self, variant, at_top, used):
        l = self.pool.setdefault((variant, at_top), [])
        n = used[variant, at_top]
        used[variant, at_top] += 1
        if n == len(l):
            l.append(variant(topmost=at_top))
        return l[n]

    def execute(self, a):
        if a.get("creo"):
            Layer.creo = int(str(a["creo"]), 0)
            self.watchdog.start(400)
        if a.get("bounds"):
            self.bounds = QRect(*a["bounds"])
            Layer.corner = self.bounds.topLeft()
        if "markers" in a and a["markers"] != self.markers:
            self.markers = a["markers"]
            occupied, used = [QRect(m["x"], m["y"], m["b"], m["h"]) for m in self.markers], collections.Counter()
            for m in self.markers:
                at_top = bool(m.get("at_top"))
                self.wnd(Frame, at_top, used).setup(m)
                if m.get("text"):
                    b = self.wnd(Bubble, at_top, used)
                    b.setup(m, self.bounds, occupied)
                    occupied.append(b.location)
            for variant, l in self.pool.items():
                for t in l[used[variant]:]:
                    t.conceal()
            self.timer.start(40)
        if "lines" in a:
            self.outlines.setup(a["lines"])
        if "panel" in a:
            self.panel.setup(a["panel"], self.bounds)
        if a.get("pointer"):
            self.pointer.setup(a["pointer"]["from"], a["pointer"]["to"])
            self.timer.start(40)


def read_in(director):
    for z in sys.stdin:
        try:
            director.job.emit(json.loads(z))
        except ValueError:
            pass
    os._exit(0)  # the parent process is gone


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    app = QApplication(["creo-tutor"])
    app.setQuitOnLastWindowClosed(False)
    director = Director()
    threading.Thread(target=read_in, args=(director,), daemon=True).start()
    app.exec()