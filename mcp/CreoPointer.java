import com.ptc.cipjava.jxthrowable;
import com.ptc.pfc.pfcAsyncConnection.*;
import com.ptc.pfc.pfcBase.*;
import com.ptc.pfc.pfcFeature.*;
import com.ptc.pfc.pfcGeometry.*;
import com.ptc.pfc.pfcModel.*;
import com.ptc.pfc.pfcModelItem.*;
import com.ptc.pfc.pfcSelect.*;
import com.ptc.pfc.pfcSession.*;
import com.ptc.pfc.pfcSolid.*;
import com.ptc.pfc.pfcWindow.*;
import java.io.*;
import java.lang.foreign.*;
import java.lang.invoke.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

/**
 * Highlights items in the open Creo model and lets the user pick items (J-Link, asynchronous).
 *
 * Runs next to Creo. One request per input line, fields separated by tabs; one line of JSON as the
 * answer to each request:
 *   show COLOR ITEM...         F:id  F:name  S:id  E:id  A:name  P:name  (feature, surface, edge, axis, point)
 *   clear                      remove all highlights
 *   view                       orientation and visible part of the 3D view
 *   surfaces [FEATURE]         surfaces with kind, size, position
 *   edges [FEATURE|S:id]       edges with kind and length
 *   pick KINDS COUNT           let the user click something
 *   stl FILE [QUALITY]         write an STL file for 3D printing
 */
public class CreoPointer {
    static AsyncConnection connection;
    static BaseSession session;
    static final List<Selection> marked = new ArrayList<>();
    /** Also color the items in Creo itself. Off, because overlay.py draws the outlines, and every highlight in Creo would have to go before the next tool. */
    static final boolean COLORIZE = false;

    // ------------------------------------------------------------ JSON
    static String js(Object o) {
        if (o == null) return "null";
        if (o instanceof Map<?, ?> m) {
            StringJoiner j = new StringJoiner(",", "{", "}");
            m.forEach((k, v) -> j.add(js(k.toString()) + ":" + js(v)));
            return j.toString();
        }
        if (o instanceof Collection<?> c) {
            StringJoiner j = new StringJoiner(",", "[", "]");
            c.forEach(v -> j.add(js(v)));
            return j.toString();
        }
        if (o instanceof Double d) return Double.isFinite(d) ? String.valueOf(Math.round(d * 1000) / 1000.0) : "null";
        if (o instanceof java.math.BigDecimal d) return d.toPlainString();
        if (o instanceof Number || o instanceof Boolean) return o.toString();
        StringBuilder b = new StringBuilder("\"");
        for (char c : o.toString().toCharArray()) {
            if (c == '"' || c == '\\') b.append('\\').append(c);
            else if (c < 32 || c > 126) b.append(String.format("\\u%04x", (int) c));
            else b.append(c);
        }
        return b.append('"').toString();
    }

    static Map<String, Object> map(Object... kv) {
        Map<String, Object> m = new LinkedHashMap<>();
        for (int i = 0; i < kv.length; i += 2) if (kv[i + 1] != null) m.put((String) kv[i], kv[i + 1]);
        return m;
    }

    // ------------------------------------------------------------ Creo
    static void connect() throws jxthrowable {
        if (session != null) {
            try { session.GetCurrentDirectory(); return; } catch (Throwable e) { session = null; marked.clear(); }
        }
        connection = pfcAsyncConnection.AsyncConnection_Connect(null, null, null, 15);
        session = connection.GetSession();
    }

    static Solid solid() throws jxthrowable {
        Model m = session.GetCurrentModel();
        if (m == null) throw new IllegalStateException("No model is open in Creo.");
        if (!(m instanceof Solid s)) throw new IllegalStateException("This only works in a part or an assembly.");
        return s;
    }

    static Feature feature(Solid s, String t) throws jxthrowable {
        Features all = s.ListFeaturesByType(false, null);
        Feature hit = null;
        for (int i = 0; i < all.getarraysize(); i++) {
            Feature f = all.get(i);
            if (t.matches("\\d+") && f.GetId() == Integer.parseInt(t)) return f;
            if (name(f).equalsIgnoreCase(t)) return f;
            if (hit == null && f.GetFeatTypeName() != null && f.GetFeatTypeName().equalsIgnoreCase(t)) hit = f;
        }
        if (hit == null) throw new IllegalArgumentException("Feature not found: " + t);
        return hit;
    }

    static String name(ModelItem i) {
        try { String n = i.GetName(); return n == null ? "" : n; } catch (Throwable e) { return ""; }
    }

    static ModelItem element(Solid s, String t) throws jxthrowable {
        char kind = t.charAt(0);
        String w = t.substring(2);
        ModelItem i = switch (kind) {
            case 'F' -> feature(s, w);
            case 'S' -> s.GetItemById(ModelItemType.ITEM_SURFACE, Integer.parseInt(w));
            case 'E' -> s.GetItemById(ModelItemType.ITEM_EDGE, Integer.parseInt(w));
            case 'A' -> s.GetItemByName(ModelItemType.ITEM_AXIS, w);
            case 'P' -> s.GetItemByName(ModelItemType.ITEM_POINT, w);
            default -> throw new IllegalArgumentException("Unknown kind: " + t);
        };
        if (i == null) throw new IllegalArgumentException("Not found: " + t);
        return i;
    }

    static List<ModelItem> subItems(Feature f, ModelItemType kind) {
        List<ModelItem> l = new ArrayList<>();
        try {
            ModelItems m = f.ListSubItems(kind);
            for (int i = 0; m != null && i < m.getarraysize(); i++) l.add(m.get(i));
        } catch (Throwable e) { /* features without such items */ }
        return l;
    }

    static double[] p(Point3D q) throws jxthrowable { return new double[]{q.get(0), q.get(1), q.get(2)}; }

    static List<Object> list(double[] v) {
        List<Object> l = new ArrayList<>();
        for (double d : v) l.add(d);
        return l;
    }

    /** A point on the item, in the middle if possible. */
    static double[] center(ModelItem i) {
        try {
            if (i instanceof Surface s) {
                UVOutline u = s.GetUVExtents();
                UVParams a = u.get(0), b = u.get(1), m = UVParams.create();
                m.set(0, (a.get(0) + b.get(0)) / 2);
                m.set(1, (a.get(1) + b.get(1)) / 2);
                Point3D q = s.Eval3DData(m).GetPoint();
                try { return p(s.EvalClosestPointOnSurface(q)); } catch (Throwable e) { return p(q); }
            }
            if (i instanceof GeomCurve k) return p(k.Eval3DData(0.5).GetPoint());
            if (i instanceof com.ptc.pfc.pfcGeometry.Point q) return p(q.GetPoint());
        } catch (Throwable e) { /* no position */ }
        return null;
    }

    /** Edges of an item as polylines of model points: [[x,y,z, x,y,z, ...], ...] */
    static List<Object> lines(ModelItem i) {
        List<Object> out = new ArrayList<>();
        Set<Integer> seen = new HashSet<>();
        try {
            if (i instanceof Feature f) {
                for (ModelItem t : subItems(f, ModelItemType.ITEM_EDGE)) edge((GeomCurve) t, seen, t.GetId(), out);
                for (ModelItem t : subItems(f, ModelItemType.ITEM_SURFACE)) outline((Surface) t, seen, out);
                if (out.isEmpty()) for (ModelItem t : subItems(f, ModelItemType.ITEM_CURVE)) edge((GeomCurve) t, seen, -t.GetId(), out);
            } else if (i instanceof Surface s) outline(s, seen, out);
            else if (i instanceof GeomCurve k) edge(k, seen, i.GetId(), out);
        } catch (Throwable e) { /* then without lines */ }
        return out;
    }

    static void outline(Surface s, Set<Integer> seen, List<Object> out) throws jxthrowable {
        Contours c = s.ListContours();
        for (int i = 0; i < c.getarraysize(); i++) {
            Edges k = c.get(i).ListElements();
            for (int j = 0; j < k.getarraysize(); j++) edge(k.get(j), seen, k.get(j).GetId(), out);
        }
    }

    static void edge(GeomCurve k, Set<Integer> seen, int id, List<Object> out) {
        if (out.size() > 300 || !seen.add(id)) return;
        try {
            int n = "line".equals(curveKind(k)) ? 1 : 20;
            List<Object> l = new ArrayList<>();
            for (int i = 0; i <= n; i++) for (double d : p(k.Eval3DData((double) i / n).GetPoint())) l.add(d);
            out.add(l);
        } catch (Throwable e) { /* edge without a curve */ }
    }

    static Map<String, Object> describe(ModelItem i) throws jxthrowable {
        String kind = i.GetType().toString();
        Feature f = i instanceof Feature g ? g : null;
        String type = null;
        Double size = null;
        if (i instanceof Surface s) {
            kind = "Surface";
            type = surfaceKind(s);
            try { size = s.EvalArea(); } catch (Throwable e) { /* infinite */ }
            try { f = s.GetFeature(); } catch (Throwable e) { /* none */ }
        } else if (i instanceof Edge k) {
            kind = "Edge";
            try { type = curveKind(k); size = k.EvalLength(); } catch (Throwable e) { /* none */ }
            try { f = k.GetFeature(); } catch (Throwable e) { /* none */ }
        } else if (i instanceof Feature) {
            kind = "Feature";
            type = f.GetFeatTypeName();
        } else if (i instanceof Axis a) {
            kind = "Axis";
            try { f = a.GetFeature(); } catch (Throwable e) { /* none */ }
        }
        double[] m = center(i);
        return map("kind", kind, "id", i.GetId(), "name", name(i).isEmpty() ? null : name(i), "type", type,
                i instanceof Edge ? "length" : "size", size,
                "feature", f == null || f == i ? null : (name(f).isEmpty() ? f.GetFeatTypeName() : name(f)),
                "feature_id", f == null ? null : f.GetId(), "center", m == null ? null : list(m));
    }

    static String surfaceKind(Surface s) {
        try {
            int t = s.GetSurfaceType().getValue();
            if (t == SurfaceType._SURFACE_PLANE) return "plane";
            if (t == SurfaceType._SURFACE_CYLINDER) return "cylinder";
            if (t == SurfaceType._SURFACE_CONE) return "cone";
            if (t == SurfaceType._SURFACE_TORUS) return "torus";
            if (t == SurfaceType._SURFACE_FILLET) return "fillet";
            return "curved";
        } catch (Throwable e) { return null; }
    }

    static String curveKind(GeomCurve k) throws jxthrowable {
        var d = k.GetCurveDescriptor();
        int t = d.GetCurveType().getValue();
        return t == CurveType._CURVE_LINE ? "line" : t == CurveType._CURVE_ARC ? "arc"
                : t == CurveType._CURVE_CIRCLE ? "circle" : "curve";
    }

    // ------------------------------------------------------------ Requests
    static final Map<String, StdColor> COLORS = Map.of("green", StdColor.COLOR_SELECTED, "orange", StdColor.COLOR_PRESEL_HIGHLIGHT,
            "red", StdColor.COLOR_ERROR, "yellow", StdColor.COLOR_WARNING, "blue", StdColor.COLOR_QUILT,
            "light", StdColor.COLOR_HIGHLIGHT);

    static Object show(String[] a) throws jxthrowable {
        Solid s = solid();
        StdColor color = COLORS.getOrDefault(a[1], StdColor.COLOR_ERROR);
        List<Object> out = new ArrayList<>();
        for (int n = 2; n < a.length; n++) {
            ModelItem i = element(s, a[n]);
            List<ModelItem> parts = new ArrayList<>();
            if (i instanceof Feature f) {
                // Color surfaces and edges one by one, the feature alone only shows thin lines
                parts.addAll(subItems(f, ModelItemType.ITEM_SURFACE));
                parts.addAll(subItems(f, ModelItemType.ITEM_EDGE));
                if (parts.isEmpty()) {
                    for (ModelItemType t : List.of(ModelItemType.ITEM_AXIS, ModelItemType.ITEM_POINT, ModelItemType.ITEM_COORD_SYS, ModelItemType.ITEM_CURVE))
                        parts.addAll(subItems(f, t));
                }
                parts.add(f);
            } else parts.add(i);
            int ok = 0;
            double[] place = null;
            for (ModelItem t : parts) {
                try {
                    ok++;
                    if (place == null) place = center(t);
                    if (!COLORIZE) continue;
                    Selection w = pfcSelect.CreateModelItemSelection(t, null);
                    w.Highlight(color);
                    marked.add(w);
                } catch (Throwable e) { /* cannot be shown, e.g. hidden */ }
            }
            Map<String, Object> m = describe(i);
            m.put("colored", ok);
            if (!m.containsKey("center") && place != null) m.put("center", list(place));
            m.put("lines", lines(i));
            out.add(m);
        }
        if (COLORIZE) try { session.FlushCurrentWindow(); } catch (Throwable e) { /* display only */ }
        return map("elements", out);
    }

    /** Orientation and visible part; the caller uses it to convert model points to pixels. */
    static Object view() throws Throwable {
        Matrix3D m = solid().GetCurrentView().GetTransform().GetMatrix();
        List<Object> w = new ArrayList<>();
        for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) w.add(exact(m.get(i, j)));
        ScreenTransform s = session.GetCurrentWindow().GetScreenTransform();
        Map<String, Object> f = window();
        return map("matrix", w, "zoom", exact(s.GetZoom()), "pan", List.of(exact(s.GetPanX()), exact(s.GetPanY())), "graphics", f.get("graphics"), "browser", f.get("browser"));
    }

    static Number exact(double d) { return new java.math.BigDecimal(d).round(new java.math.MathContext(9)); }

    static Object clear() throws jxthrowable {
        int n = marked.size();
        for (Selection w : marked) try { w.UnHighlight(); } catch (Throwable e) { /* already gone */ }
        marked.clear();
        if (n > 0) try { session.GetCurrentWindow().Repaint(); } catch (Throwable e) { /* no window */ }
        return map("removed", n);
    }

    static Object surfaces(String[] a) throws jxthrowable {
        Solid s = solid();
        List<Object> out = new ArrayList<>();
        if (a.length > 1 && !a[1].isEmpty()) {
            for (ModelItem i : subItems(feature(s, a[1].replaceFirst("^F:", "")), ModelItemType.ITEM_SURFACE)) out.add(exact(i));
        } else {
            ModelItems m = s.ListItems(ModelItemType.ITEM_SURFACE);
            for (int i = 0; i < m.getarraysize() && out.size() < 200; i++) if (((Surface) m.get(i)).GetIsVisible()) out.add(exact(m.get(i)));
        }
        return map("surfaces", out);
    }

    /** 3D printing: quality from 1 (coarse) to 10 (fine) */
    static Object stl(String[] a) throws jxthrowable {
        var o = pfcModel.STLBinaryExportInstructions_Create(null);
        o.SetQuality(a.length > 2 ? Integer.parseInt(a[2]) : 8);
        solid().Export(a[1], o);
        return map("file", a[1]);
    }

    static Map<String, Object> exact(ModelItem i) throws jxthrowable {
        Map<String, Object> m = describe(i);
        if (i instanceof Surface s) {
            try {
                UVOutline u = s.GetUVExtents();
                UVParams q = UVParams.create();
                q.set(0, (u.get(0).get(0) + u.get(1).get(0)) / 2);
                q.set(1, (u.get(0).get(1) + u.get(1).get(1)) / 2);
                Vector3D n = s.Eval3DData(q).GetNormal();
                if ("plane".equals(m.get("type"))) m.put("normal", list(new double[]{n.get(0), n.get(1), n.get(2)}));
            } catch (Throwable e) { /* none */ }
            try {
                if ("cylinder".equals(m.get("type"))) {
                    UVParams q = UVParams.create();
                    q.set(0, 0.0); q.set(1, 0.0);
                    m.put("diameter", s.EvalDiameter(q));
                }
            } catch (Throwable e) { /* none */ }
        }
        return m;
    }

    static Object edges(String[] a) throws jxthrowable {
        Solid s = solid();
        List<Object> out = new ArrayList<>();
        if (a.length > 1 && a[1].startsWith("S:")) {
            Contours c = ((Surface) element(s, a[1])).ListContours();
            for (int i = 0; i < c.getarraysize(); i++) {
                Edges k = c.get(i).ListElements();
                for (int j = 0; j < k.getarraysize(); j++) out.add(describe(k.get(j)));
            }
        } else if (a.length > 1 && !a[1].isEmpty()) {
            for (ModelItem i : subItems(feature(s, a[1].replaceFirst("^F:", "")), ModelItemType.ITEM_EDGE)) out.add(describe(i));
        } else {
            ModelItems m = s.ListItems(ModelItemType.ITEM_EDGE);
            for (int i = 0; i < m.getarraysize() && out.size() < 200; i++) out.add(describe(m.get(i)));
        }
        return map("edges", out);
    }

    static Object pick(String[] a) throws jxthrowable {
        SelectionOptions o = pfcSelect.SelectionOptions_Create(a[1]);
        o.SetMaxNumSels(a.length > 2 ? Integer.parseInt(a[2]) : 1);
        try {
            Selections s = session.Select(o, null);
            List<Object> out = new ArrayList<>();
            for (int i = 0; s != null && i < s.getarraysize(); i++) {
                Map<String, Object> m = exact(s.get(i).GetSelItem());
                try { m.put("clicked_at", list(p(s.get(i).GetPoint()))); } catch (Throwable e) { /* none */ }
                out.add(m);
            }
            return map("selection", out);
        } catch (jxthrowable e) {
            return map("selection", List.of(), "canceled", e.getClass().getSimpleName());
        }
    }

    // ------------------------------------------------------------ Windows (Win32)
    static final Linker L = Linker.nativeLinker();
    static final Arena A = Arena.global();
    static final AddressLayout P = ValueLayout.ADDRESS;
    static final ValueLayout.OfInt I = ValueLayout.JAVA_INT;
    static final ValueLayout.OfLong J = ValueLayout.JAVA_LONG;
    static final SymbolLookup U = SymbolLookup.libraryLookup("user32.dll", A);

    static MethodHandle h(String n, FunctionDescriptor f) { return L.downcallHandle(U.find(n).orElseThrow(), f); }

    static final MethodHandle GET_CLASS = h("GetClassNameW", FunctionDescriptor.of(I, P, P, I)), GET_TITLE = h("GetWindowTextW", FunctionDescriptor.of(I, P, P, I)),
            GET_RECT = h("GetWindowRect", FunctionDescriptor.of(I, P, P)), IS_VISIBLE = h("IsWindowVisible", FunctionDescriptor.of(I, P)),
            ENUM_TOP = h("EnumWindows", FunctionDescriptor.of(I, P, J)), ENUM_CHILDREN = h("EnumChildWindows", FunctionDescriptor.of(I, P, P, J)),
            GET_FOREGROUND = h("GetForegroundWindow", FunctionDescriptor.of(P));
    static final MemorySegment BUFFER = A.allocate(2048), RECT = A.allocate(16);
    static List<Map<String, Object>> found;
    static MemorySegment callback;

    static String text(MethodHandle m, MemorySegment w) throws Throwable {
        int n = (int) m.invokeExact(w, BUFFER, 1000);
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < n; i++) b.append(BUFFER.get(ValueLayout.JAVA_CHAR, i * 2L));
        return b.toString();
    }

    public static int collect(MemorySegment w, long unused) {
        try {
            if ((int) IS_VISIBLE.invokeExact(w) != 0 && (int) GET_RECT.invokeExact(w, RECT) != 0) {
                int l = RECT.get(I, 0), o = RECT.get(I, 4), r = RECT.get(I, 8), u = RECT.get(I, 12);
                if (r - l > 20 && u - o > 20)
                    found.add(map("id", Long.toHexString(w.address()), "class_name", text(GET_CLASS, w), "title", text(GET_TITLE, w), "rect", List.of(l, o, r - l, u - o)));
            }
        } catch (Throwable e) { /* window was just closed */ }
        return 1;
    }

    static List<Map<String, Object>> findWindows(MemorySegment parent) throws Throwable {
        if (callback == null)
            callback = L.upcallStub(MethodHandles.lookup().findStatic(CreoPointer.class, "collect", MethodType.methodType(int.class, MemorySegment.class, long.class)),
                    FunctionDescriptor.of(I, P, J), A);
        found = new ArrayList<>();
        int unused = parent == null ? (int) ENUM_TOP.invokeExact(callback, 0L) : (int) ENUM_CHILDREN.invokeExact(parent, callback, 0L);
        return found;
    }

    static Map<String, Object> window() throws Throwable {
        List<Map<String, Object>> topLevel = findWindows(null), dialogs = new ArrayList<>();
        Map<String, Object> main = null;
        for (var f : topLevel) {
            if (!f.get("class_name").toString().startsWith("HCS")) continue;
            if (main == null && f.get("title").toString().contains("Creo Parametric")) main = f;
            else if (!f.get("title").toString().isEmpty()) dialogs.add(f);
        }
        List<?> graphics = null, browser = null;
        if (main != null) {
            for (var k : findWindows(MemorySegment.ofAddress(Long.parseLong(main.get("id").toString(), 16)))) {
                if (k.get("class_name").toString().startsWith("PGL_")) graphics = (List<?>) k.get("rect");
                if (k.get("class_name").equals("CefBrowserWindow")) browser = (List<?>) k.get("rect");
            }
        }
        String foreground = Long.toHexString(((MemorySegment) GET_FOREGROUND.invokeExact()).address());
        return map("main", main, "graphics", graphics, "browser", browser, "dialogs", dialogs, "foreground", foreground);
    }

    // ------------------------------------------------------------
    public static void main(String[] args) throws Exception {
        PrintStream out = new PrintStream(new FileOutputStream(FileDescriptor.out), true, StandardCharsets.UTF_8);
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        System.loadLibrary("pfcasyncmt");
        out.println("{\"ready\":true}");
        for (String z; (z = in.readLine()) != null; ) {
            String[] a = z.strip().split("\t", -1);
            if (a[0].isEmpty()) continue;
            Object r;
            try {
                if (a[0].equals("window")) r = window();
                else {
                    connect();
                    r = switch (a[0]) {
                        case "show" -> show(a);
                        case "clear" -> clear();
                        case "view" -> view();
                        case "surfaces" -> surfaces(a);
                        case "edges" -> edges(a);
                        case "pick" -> pick(a);
                        case "stl" -> stl(a);
                        default -> throw new IllegalArgumentException("Unknown request: " + a[0]);
                    };
                }
            } catch (Throwable e) {
                String t = e.getMessage() == null || e instanceof jxthrowable ? e.getClass().getSimpleName().replaceFirst("^.*\\$", "") : e.getMessage();
                r = map("error", t);
            }
            out.println(js(r));
        }
        // Disconnect cleanly, even if it takes a while: as long as a tool is open, Creo does not accept it. If the program disappears
        // earlier, a dead connection stays in Creo, and when the tool is closed Creo crashes or never answers again.
        for (long deadline = System.currentTimeMillis() + 4 * 3600_000L; connection != null && System.currentTimeMillis() < deadline; Thread.sleep(500))
            try {
                session.GetCurrentDirectory();  // only returns once no tool is open any more; Disconnect alone does not wait
                connection.Disconnect(20);
                break;
            } catch (Throwable e) {
                String kind = e.getClass().getSimpleName();
                System.err.println("Disconnect: " + kind + " " + e.getMessage());
                if (!kind.contains("Busy") && !kind.contains("Timeout") && !kind.contains("GeneralError")) break;  // Creo is already gone
            }
        System.exit(0);
    }
}
