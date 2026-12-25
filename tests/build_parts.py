"""Lets Creo build the parts for creo-check and the tutor, so that this repo does not have to contain Creo files.

Everything is plain text: Creo commands as they appear in its trail.txt. Picks in the 3D view are calculated for the size
of the window, so they only hit roughly. Dimensions are set exactly and checked afterwards.
"""
import glob, os, re, shutil, time

NAMES = ("plate.prt", "testpart.prt", "testsheet.prt", "simulation.prt", "drawing.drw")
MATERIAL = "metal_steel_high_carbon"
EMPTY = 0.9466  # scale of the view while there are only the three datum planes


class BuildError(Exception):
    pass


def missing(folder):
    return [n for n in NAMES if not os.path.exists("%s/%s.1" % (folder, n))]


def command(name, arg=""):
    return "~ Command `%s` %s;" % (name, arg)


def rows(*r):
    """Selects rows in the Model Tree: 0 RIGHT, 1 TOP, 2 FRONT, 3 coordinate system, 4 first feature"""
    return "~ Select `main_dlg_cur` `PHTLeft.AssyTree` %d %s;" % (len(r), " ".join("`T3 %d`" % x for x in r))


def press(dialog, button):
    return "~ Activate `%s` `%s`;" % (dialog, button)


DONE = press("main_dlg_cur", "dashInst0.Done")
SKETCH_DONE = command("ProCmdSketDone")


class Builder:
    def __init__(self, call, trail, window_size, click, base, folder):
        """call(command, function, time_limit, **data) talks to Creoson, trail() is the path of the current trail.txt,
        window_size() and click(x, y) belong to Creo's main window"""
        self.call, self.trail, self.window_size, self.click, self.base, self.folder = call, trail, window_size, click, base, folder
        self.common = max(glob.glob(glob.escape(base) + "/prefix/drive_c/Program Files/PTC/Creo */Common Files"))

    def win(self, path):
        c = self.base + "/prefix/drive_c"
        return "C:" + path[len(c):] if path.startswith(c) else "Z:" + path

    def log_size(self):
        return os.path.getsize(self.trail())

    def log_since(self, offset):
        with open(self.trail(), "rb") as f:
            f.seek(offset)
            return f.read().decode("utf-8", "replace")

    def macro(self, *parts, wait=0.5, until=None, time_limit=60):
        offset, end_at = self.log_size(), time.time() + time_limit
        self.call("interface", "mapkey", time_limit, script="".join(parts))
        size = -1
        while time.time() < end_at:  # Creo keeps working after the reply: wait until its log is quiet
            time.sleep(wait)
            log = self.log_since(offset)
            if len(log) == size and (until is None or re.search(until, log)):
                return log
            size = len(log)
        raise BuildError("Creo did not finish a step in %d s" % time_limit)

    def view(self, name, scale, y=0.0):
        """Turns the model to a view. Creo fits it into the window, SCALE and the height Y in the middle follow from the size of the model.
        A click on empty space is only there because Creo logs the size of the 3D view with it."""
        self.call("view", "activate", 30, file=self.file, name=name)
        time.sleep(0.8)
        w, h = self.window_size()
        offset = self.log_size()
        self.click(round(w * 0.3), round(h * 0.93))
        time.sleep(0.8)
        m = re.search(r"~ LButtonDisarm `main_dlg_cur` `proe_win` \d+ \d+ \d+ \d+ \d+ (\d+) (\d+) (\d+) (\d+)", self.log_since(offset))
        if not m:
            raise BuildError("The 3D view cannot be read. Is something covering it, e.g. the browser?")
        self.window = tuple(int(x) for x in m.groups())
        # Creo calculates in an area of 1000 x 833.3 units that is centered in the 3D view
        self.scale, self.y = scale * min(self.window[0] / 1000, self.window[1] * 0.988 / (1000 / 1.2)), y

    def pick(self, x, y, button="L"):
        """A click on a point of the view (mm)"""
        w, h, sw, sh = self.window
        p = round(w / 2 + x * self.scale), round(h / 2 - (y - self.y) * self.scale)
        if not (0 < p[0] < w and 0 < p[1] < h):
            raise BuildError("A point of the sketch lies outside of the 3D view: %s in %dx%d" % (p, w, h))
        return "".join("~ %sButton%s `main_dlg_cur` `proe_win` 9 %d %d 0 %d %d %d %d %d %d;" % (button, a, *p, n, w, h, sw, sh, t)
                       for a, n, t in (("Arm", 1 if button == "L" else 2, 1), ("Disarm", 0, 2)))

    def select(self, x, y):
        """A click on an edge or surface. Creo only takes what it has highlighted, and it only does that when the pointer moves there."""
        w, h, sw, sh = self.window
        p = re.search(r"proe_win` 9 (\d+) (\d+)", self.pick(x, y))
        return "".join("~ Move `main_dlg_cur` `proe_win` 9 %s %s 0 0 %d %d %d %d 0;" % (a, b, w, h, sw, sh) for a, b in ((5, h - 5), p.groups())) + self.pick(x, y)

    def picks(self, *points):
        return "".join(self.pick(*p) for p in points)

    def new(self, name, template):
        """Copies one of Creo's templates and opens it"""
        self.file = name
        if name in [f.lower() for f in self.call("file", "list", 30).get("files", [])]:
            self.call("file", "erase", 30, file=name)
        for f in glob.glob("%s/%s.*" % (self.folder, name)):
            os.remove(f)
        shutil.copy(glob.glob("%s/templates/%s*" % (glob.escape(self.common), template))[0], "%s/%s.1" % (self.folder, name))
        self.call("file", "open", 90, dirname=self.win(self.folder) + "/", file=name, display=True, activate=True)
        time.sleep(1.5)

    def dims(self, _any=False, /, **values):
        """Sets the dimensions exactly. Before that they must roughly match what was drawn, unless _any is set."""
        there = {d["name"]: d["value"] for d in self.call("dimension", "list", 30, file=self.file).get("dimlist", [])}
        for n, v in values.items():
            if n not in there or not _any and abs(there[n] - v) > 0.1 * v + 3:
                raise BuildError("%s: dimension %s should be about %g, but is %s" % (self.file, n, v, there.get(n)))
            self.call("dimension", "set", 30, file=self.file, name=n, value=v)
        self.call("file", "regenerate", 60, file=self.file, display=True)
        there = {d["name"]: d["value"] for d in self.call("dimension", "list", 30, file=self.file)["dimlist"]}
        wrong = {n: there[n] for n, v in values.items() if abs(there[n] - v) > 0.001}
        if wrong:
            raise BuildError("%s: wrong dimensions %s" % (self.file, wrong))

    def features(self, number):
        f = [x for x in self.call("feature", "list", 30, file=self.file, inc_unnamed=True)["featlist"][4:]]
        if len(f) != number or any(x["status"] != "ACTIVE" for x in f):
            raise BuildError("%s: unexpected features %s" % (self.file, [(x["type"], x["status"]) for x in f]))

    def save(self):
        if self.file.endswith(".prt"):
            self.macro(command("ProCmdViewDefault"))  # so that it opens like this later
        self.call("file", "save", 60, file=self.file)
        self.call("file", "close_window", 30, file=self.file)
        self.call("file", "erase", 30, file=self.file)
        versions = sorted(glob.glob("%s/%s.*[0-9]" % (self.folder, self.file)), key=lambda p: int(p.rsplit(".", 1)[1]))
        for f in glob.glob("%s/%s.*" % (self.folder, self.file)):
            if f != versions[-1]:
                os.remove(f)
        os.replace(versions[-1], "%s/%s.1" % (self.folder, self.file))

    # ------------------------------------------------------------ the parts
    def plate(self):
        self.new("plate.prt", "mmns_part_solid_abs.prt")
        self.view("FRONT", EMPTY)
        self.macro(rows(2), command("ProCmdFtExtrude"), command("ProCmdSketCenterRectangle", 1), self.picks((0, 0), (90, 60)), SKETCH_DONE, DONE)
        self.features(1)
        self.dims(d1=120, d2=180)  # as drawn
        self.dims(True, d0=20, d1=80, d2=120)
        # hidden planes, otherwise clicks on the plate easily hit their outlines
        self.macro(rows(0, 1, 2), command("ProCmdViewHide"), command("ProCmdViewSaveLayStat"))
        self.save()

    def flange(self, name="testpart.prt", study=False):
        self.new(name, "mmns_part_solid_abs.prt")
        self.view("FRONT", EMPTY)
        outline = ((0, 0), (160, 0), (160, 50), (65, 50), (65, 200), (0, 200), (0, 0))
        end = self.pick(-150, -100, button="M")
        self.macro(rows(2), command("ProCmdFtRevolve"), command("ProCmdSketGeomCenterline", 1), self.picks((0, 0), (0, 100)),
                   command("ProCmdSketLine", 1), self.picks(*outline), end, end, SKETCH_DONE, DONE)
        self.features(1)
        self.dims(d0=360, d1=320, d2=50, d3=130, d4=150)
        self.view("TOP", 1.771)
        self.macro(rows(1), command("ProCmdFtExtrude"), command("ProCmdSketCenterPoint", 1), self.picks((110, 0), (125, 0)), SKETCH_DONE, DONE)
        self.features(2)
        self.dims(d7=30, d8=110)
        self.dims(True, d6=50)
        self.view("FRONT", 1.771, 100)
        self.macro(rows(2), command("ProCmdDatumSketCurve"), command("ProCmdSketRectangle", 1), self.picks((-150, 115), (-100, 150)), SKETCH_DONE)
        self.features(3)
        self.dims(d10=35, d11=50, d12=100, d13=115)
        if study:
            self.study()
        self.save()

    def study(self):
        """Material, and if Live Simulation is set up, a study: rim fixed, 20 kN sideways on the hub"""
        m = glob.glob("%s/creo_standards/material_database/%s.mtl" % (glob.escape(self.common), MATERIAL))[0]
        self.call("file", "load_material_file", 60, file=self.file, dirname=self.win(os.path.dirname(m)), material=MATERIAL)
        self.call("file", "set_cur_material", 60, file=self.file, material=MATERIAL)
        if not os.path.exists(self.base + "/prefix/drive_c/windows/system32/nvcuda.dll"):
            return
        self.macro(press("main_dlg_cur", "page_discovery_control_btn").replace(";", " 1;"), wait=2, time_limit=120)
        self.view("FRONT", 1.771, 100)
        self.macro(command("ProCmdSimIntegFixDisp"), self.select(40, 25), press("sim_integ_dlg_displacement", "OKPush"), wait=1, until="UI session stop")
        self.macro(command("ProCmdSimIntegForce"), self.select(20, 150), "~ Update `sim_integ_dlg_force` `forcePH.xCompInput` `20000`;",
                   press("sim_integ_dlg_force", "forcePH.xCompInput"), press("sim_integ_dlg_force", "CommitOK"), wait=1, until="UI session stop")
        log = self.macro(command("ProCmdSimLiveRun", 1), wait=1, until=r'!%C\w\S* [^\r\n]*"Structure 1"', time_limit=120)
        if not re.search(r'!%CI\S* [^\r\n]*"Structure 1"[^\r\n]*complete', log):
            raise BuildError("The simulation study does not run: " + re.search(r'!%C\w\S* ([^\r\n]*"Structure 1"[^\r\n]*)', log)[1])
        self.macro(command("ProCmdSimLiveRun", 0), press("main_dlg_cur", "page_Model_control_btn").replace(";", " 1;"), wait=1)

    def sheetmetal(self):
        self.new("testsheet.prt", "mmns_part_sheetmetal_abs.prt")
        self.view("FRONT", EMPTY)
        self.macro(rows(2), command("ProCmdSmtWallFlatUnat"), command("ProCmdSketCenterRectangle", 1), self.picks((0, 0), (140, 100)), SKETCH_DONE, DONE)
        self.features(1)
        self.dims(d0=1, d1=200, d2=280)
        self.view("FRONT", 2.471)
        self.macro(command("ProCmdSmtWallFlat"), self.select(30, -100), DONE)
        self.features(2)
        self.save()

    def drawing(self):
        """An empty A4 sheet, landscape, ISO (first angle)"""
        self.file = "drawing.drw"
        for f in glob.glob(self.folder + "/drawing.drw.*"):
            os.remove(f)
        old_folder = self.call("creo", "pwd", 30)["dirname"]
        old_setup = (self.call("creo", "get_config", 30, name="drawing_setup_file").get("values") or [""])[0]
        iso = self.common + "/creo_standards/draw_standards/iso_mm.dtl"
        try:
            self.call("creo", "cd", 30, dirname=self.win(self.folder) + "/")
            self.call("creo", "set_config", 30, name="drawing_setup_file", value=self.win(iso).replace("/", "\\"))
            self.macro(command("ProCmdModelNew"), "~ Select `new` `Type` 1 `Drawing`;~ Activate `new` `chk_use_default_template` 0;~ Update `new` `InputPanel1` `drawing`;",
                       press("new", "OK"), "~ Update `dwg_create` `inp_model_name` ``;~ Select `dwg_create` `opt_drawing_size` 1 `A4`;", press("dwg_create", "psh_ok"), wait=1.5)
            size = self.call("drawing", "get_sheet_size", 30, drawing=self.file, sheet=1).get("size")
            if size != "A4":
                raise BuildError("The empty sheet has the size %s instead of A4" % size)
            self.save()
        finally:
            self.call("creo", "set_config", 30, name="drawing_setup_file", value=old_setup)
            self.call("creo", "cd", 30, dirname=re.sub(r"^([A-Z]:)\1", r"\1", old_folder))


def build(call, trail, window_size, click, base, folder, only=None):
    """Builds the missing parts in FOLDER, see Builder. Creo must be running without an open tool. All five take about 90 seconds."""
    with open(trail(), "rb") as f:
        language = re.search(rb"!\s*language: (\w+)", f.read(3000))
    if language and language[1] != b"usascii":  # Creo writes the names of features into the files
        raise BuildError("Creo is running in another language, but the parts need English names. Please close Creo and try again, it is then started in English.")
    os.makedirs(folder, exist_ok=True)
    b = Builder(call, trail, window_size, click, base, folder)
    steps = {"plate.prt": b.plate, "testpart.prt": b.flange, "testsheet.prt": b.sheetmetal, "simulation.prt": lambda: b.flange("simulation.prt", True), "drawing.drw": b.drawing}
    for name in only or missing(folder):
        try:
            steps[name]()
        except Exception:
            for f in glob.glob("%s/%s.*" % (folder, name)):
                os.remove(f)  # nothing half finished
            raise
