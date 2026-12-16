"""Build the laptop and the phone that open on the landing hero.

Run headless from the repo root:

    blender -b -P design/3d/build_devices.py

It models a Mac-style laptop with half an avocado on its lid and a phone, and
writes:

    frontend/public/landing/devices.glb   what the landing loads
    design/3d/keyboard.json               where each key sits, and what it says
    design/3d/devices.blend               the scene, to open and tweak
    design/3d/devices-open.png            the end pose, screens on
    design/3d/devices-closed.png          the start pose: lid shut, phone flat
    design/3d/devices-logo.png            the avocado on the lid, up close

Then draw the keys' legends from keyboard.json, with a Python that has Pillow:

    .venv/Scripts/python design/3d/keyboard_legends.py

Units are decimetres: the laptop is 3.04 wide, like a 13" one. Blender's -Y is
the front. The glTF export turns Blender's Z-up into the web's Y-up, so the
front ends up facing the web camera (+Z) and a rotation about X keeps its sign.

The scene the page animates:

    Laptop          empty at the origin, the base sits on z = 0
      LaptopBase    aluminium base, keyboard, trackpad
      LidPivot      empty on the hinge; rotation.x 0 = lid upright,
                    +pi/2 = shut, negative = leaning back
        LaptopLid   shell, black glass, camera, the avocado on the back
        LaptopScreen  16:10, UV 0..1 over the 1440x900 captures
    Phone           empty at the middle of the bottom edge, phone upright
      PhoneBody     frame, glass, island, buttons, cameras
      PhoneScreen   UV 0..1 over the 390x844 captures
"""

import json
import math
import os

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
LANDING = os.path.join(ROOT, "frontend", "public", "landing")
GLB = os.path.join(LANDING, "devices.glb")
KEYBOARD = os.path.join(HERE, "keyboard.json")

# Laptop.
W, D = 3.04, 2.15  # footprint
BASE_T = 0.075  # base thickness
CORNER = 0.12  # corner radius seen from above
LID_H, LID_T = 2.12, 0.042
# A part laid over another face (the keyboard, the trackpad, the screens, the
# logo, the phone's island) sits LAYER above it. EXT_meshopt_compression keeps
# about 11 bits per vertex, so at this size a coordinate moves up to 0.001
# (0.002 past 2): closer layers end up on the same plane in the browser and
# flicker against the face below.
LAYER = 0.004
KEY_T = 0.006
PIVOT_Y = D / 2 - 0.03  # hinge line: the shut lid ends flush with the front
PIVOT_Z = BASE_T + LAYER + KEY_T + LAYER + 0.002  # the shut lid's screen clears the keys
SCREEN_W = 2.86
SCREEN_H = SCREEN_W * 900 / 1440
SCREEN_BOTTOM = 0.2  # the chin under the screen

# Phone.
PW, PT, PR = 0.715, 0.078, 0.115
PSW = 0.671
PSH = PSW * 844 / 390
PH = PSH + (PW - PSW)  # even border all round


# ── helpers ──────────────────────────────────────────────────────────────────


def linear(hex_color):
    """sRGB hex -> linear RGBA, which is what Principled BSDF takes."""
    h = hex_color.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i : i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


def material(name, hex_color, roughness=0.4, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = linear(hex_color)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


def activate(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def add_spline(curve, pts):
    clean = []
    for p in pts:
        if not clean or math.dist(p, clean[-1]) > 1e-6:
            clean.append(p)
    if math.dist(clean[0], clean[-1]) < 1e-6:
        clean.pop()
    spline = curve.splines.new("POLY")
    spline.points.add(len(clean) - 1)
    for p, (x, y) in zip(spline.points, clean, strict=True):
        p.co = (x, y, 0, 1)
    spline.use_cyclic_u = True


def shape(name, *outlines):
    """A flat curve object made of closed outlines (lists of (x, y))."""
    curve = bpy.data.curves.new(name, "CURVE")
    for pts in outlines:
        add_spline(curve, pts)
    obj = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def rect(w, h, r, cx=0.0, cy=0.0, steps=12):
    r = min(r, w / 2, h / 2)
    pts = []
    for sx, sy, start in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        ox = cx + sx * (w / 2 - r)
        oy = cy + sy * (h / 2 - r)
        for i in range(steps + 1):
            a = math.radians(start + 90 * i / steps)
            pts.append((ox + r * math.cos(a), oy + r * math.sin(a)))
    return pts


def circle(r, cx=0.0, cy=0.0, steps=32):
    return [
        (cx + r * math.cos(2 * math.pi * i / steps), cy + r * math.sin(2 * math.pi * i / steps))
        for i in range(steps)
    ]


def solid(obj, mat, thickness, edge, z=0.0, bevel_res=3):
    """Give a flat curve `thickness` (centred on `z`) and edges rounded by
    `edge`, keeping its outline."""
    c = obj.data
    c.dimensions = "2D"
    c.fill_mode = "BOTH"
    c.extrude = max(thickness / 2 - edge, 0.0)
    c.bevel_depth = edge
    c.bevel_resolution = bevel_res
    c.offset = -edge
    c.materials.clear()
    c.materials.append(mat)
    obj.location.z = z
    return obj


def flat(obj, mat, z):
    """A flat curve as a single face at height `z`, facing +Z."""
    c = obj.data
    c.dimensions = "2D"
    c.fill_mode = "BOTH"
    c.materials.clear()
    c.materials.append(mat)
    obj.location.z = z
    return obj


def bake(obj):
    """Fold the object's transform into its mesh."""
    obj.data.transform(obj.matrix_world)
    obj.matrix_world = Matrix.Identity(4)


def to_mesh(obj):
    if obj.type != "MESH":
        activate(obj)
        bpy.ops.object.convert(target="MESH")
        obj = bpy.context.view_layer.objects.active
    bake(obj)
    return obj


def drop_uvs(obj):
    """Curves come out of conversion with their own UV map: only the screens
    need one, and theirs is made by planar_uv."""
    layers = obj.data.uv_layers
    while layers:
        layers.remove(layers[0])


def planar_uv(obj):
    """UV 0..1 across the mesh's XY bounds, v up (the glTF export flips v)."""
    mesh = obj.data
    drop_uvs(obj)
    xs = [v.co.x for v in mesh.vertices]
    ys = [v.co.y for v in mesh.vertices]
    x0, y0 = min(xs), min(ys)
    w, h = max(xs) - x0, max(ys) - y0
    uv = mesh.uv_layers.new(name="UVMap")
    for loop in mesh.loops:
        co = mesh.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = ((co.x - x0) / w, (co.y - y0) / h)


def paint_caps(obj, up=None, down=None):
    """The flat faces pointing up get `up`, those pointing down get `down`;
    the rounded edges keep the first material."""
    mesh = obj.data

    def slot(mat):
        names = [m.name for m in mesh.materials]
        if mat.name not in names:
            mesh.materials.append(mat)
            names.append(mat.name)
        return names.index(mat.name)

    up_i = slot(up) if up else None
    down_i = slot(down) if down else None
    for poly in mesh.polygons:
        if up_i is not None and poly.normal.z > 0.999:
            poly.material_index = up_i
        elif down_i is not None and poly.normal.z < -0.999:
            poly.material_index = down_i


def join(name, parts, smooth=True):
    meshes = [to_mesh(p) for p in parts]
    activate(meshes[0])
    for m in meshes:
        m.select_set(True)
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = name
    obj.data.name = name
    bake(obj)
    drop_uvs(obj)
    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True
        # Flat faces stay flat and only the rounded edges blend.
        wn = obj.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
        wn.weight = 100
        wn.keep_sharp = False
    return obj


def screen(name, pts, mat, z):
    obj = to_mesh(flat(shape(name, pts), mat, z))
    planar_uv(obj)
    obj.name = name
    obj.data.name = name
    return obj


def stand_up(*objs):
    """Turn a part modelled lying screen-up (+Z) to stand with its screen to
    the front (-Y): the bottom edge stays on y = 0, z = 0."""
    for obj in objs:
        obj.data.transform(Matrix.Rotation(math.radians(90), 4, "X"))


def empty(name, location=(0, 0, 0), parent=None):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_size = 0.2
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def adopt(parent, *children):
    for child in children:
        child.parent = parent
        child.matrix_parent_inverse = Matrix.Identity(4)


# ── the logo: half an avocado ────────────────────────────────────────────────

# Drawn about 1 tall and scaled to fit: a round bottom and a narrower top
# melted together (a smooth union of two circles, like the pear before it),
# with the pit low in the round part. (x, y, radius) each.
AVOCADO_BOTTOM = (0.0, -0.16, 0.335)
AVOCADO_TOP = (0.0, 0.265, 0.155)
AVOCADO_MELT = 0.30
AVOCADO_PIT = (0.0, -0.14, 0.158)
# A short stem out of the top, leaning a little more than the fruit: from,
# to and radius, and how softly it melts into the fruit.
AVOCADO_STEM = ((0.0, 0.40), (0.018, 0.525), 0.026)
AVOCADO_STEM_MELT = 0.03
AVOCADO_LEAN = math.radians(-14)  # its top leans to the right


def smooth_union(d1, d2, k):
    h = min(1.0, max(0.0, 0.5 + 0.5 * (d2 - d1) / k))
    return d2 + (d1 - d2) * h - k * h * (1.0 - h)


def avocado_sdf(x, y):
    """Signed distance to the fruit's outline, negative inside."""
    ax, ay, ar = AVOCADO_BOTTOM
    bx, by, br = AVOCADO_TOP
    fruit = smooth_union(math.hypot(x - ax, y - ay) - ar, math.hypot(x - bx, y - by) - br, AVOCADO_MELT)
    (sx, sy), (tx, ty), sr = AVOCADO_STEM
    dx, dy = tx - sx, ty - sy
    h = min(1.0, max(0.0, ((x - sx) * dx + (y - sy) * dy) / (dx * dx + dy * dy)))
    stem = math.hypot(x - sx - dx * h, y - sy - dy * h) - sr
    return smooth_union(fruit, stem, AVOCADO_STEM_MELT)


def contour(sdf, start, step=0.003):
    """The outline where `sdf` is 0, through `start`, walked counter-clockwise
    in short steps, each pulled back onto it."""
    e = 1e-6

    def grad(x, y):
        return (sdf(x + e, y) - sdf(x - e, y)) / (2 * e), (sdf(x, y + e) - sdf(x, y - e)) / (2 * e)

    def settle(x, y):
        for _ in range(6):
            gx, gy = grad(x, y)
            d = sdf(x, y) / (gx * gx + gy * gy)
            x, y = x - d * gx, y - d * gy
        return x, y

    pts = [settle(*start)]
    for _ in range(20000):
        x, y = pts[-1]
        gx, gy = grad(x, y)
        n = math.hypot(gx, gy)
        nxt = settle(x - gy / n * step, y + gx / n * step)
        if len(pts) > 20 and math.dist(nxt, pts[0]) < step:
            return pts
        pts.append(nxt)
    raise AssertionError("the outline never closes")


def simplify(pts, tolerance):
    """Fewer points for a closed outline, none of it moving more than
    `tolerance` (Ramer-Douglas-Peucker)."""
    ring = [*pts, pts[0]]
    far = max(range(len(pts)), key=lambda i: math.dist(pts[0], pts[i]))
    keep = {0, far}
    spans = [(0, far), (far, len(pts))]
    while spans:
        i, j = spans.pop()
        (ax, ay), (bx, by) = ring[i], ring[j]
        length = math.hypot(bx - ax, by - ay)
        worst, at = 0.0, None
        for k in range(i + 1, j):
            px, py = ring[k]
            off = abs((px - ax) * (by - ay) - (py - ay) * (bx - ax)) / length
            if off > worst:
                worst, at = off, k
        if at is not None and worst > tolerance:
            keep.add(at)
            spans += [(i, at), (at, j)]
    return [pts[i] for i in sorted(keep)]


def avocado(mat, height):
    """Half an avocado as a Mac's logo: one polished piece, `height` long with
    its stem, centred on the origin and standing from inside the lid to LAYER
    over it (z = 0 is the lid's back), facing +Z: the least that keeps it apart
    from the lid once meshopt rounds the positions. The pit is a hole: there the
    lid's own metal shows, smooth."""
    outline = simplify(contour(avocado_sdf, (0.0, -0.6)), 0.0004)
    px, py, pr = AVOCADO_PIT
    ys = [y for _, y in outline]
    scale = height / (max(ys) - min(ys))
    c, s = math.cos(AVOCADO_LEAN), math.sin(AVOCADO_LEAN)

    def place(pts):
        return [((x * c - y * s) * scale, (x * s + y * c) * scale) for x, y in pts]

    sink = 0.002
    obj = to_mesh(
        solid(
            shape("avocado", place(outline), place(circle(pr, px, py, steps=72))),
            mat,
            LAYER + sink,
            0.0015,
            z=(LAYER - sink) / 2,
            bevel_res=2,
        )
    )
    xs = [v.co.x for v in obj.data.vertices]
    ys = [v.co.y for v in obj.data.vertices]
    obj.data.transform(Matrix.Translation((-(max(xs) + min(xs)) / 2, -(max(ys) + min(ys)) / 2, 0)))
    print("DEVICES avocado outline points:", len(outline))
    return obj


# ── the laptop ───────────────────────────────────────────────────────────────

# Keyboard rows: (key height, key widths in units). Each row is stretched to
# 15 units; "arrows" is the inverted-T block, 3 units wide.
ROWS = [
    (0.085, [1.5] + [1] * 12 + [1]),
    (0.155, [1] * 13 + [2]),
    (0.155, [1.5] + [1] * 12 + [1.5]),
    (0.155, [1.75] + [1] * 11 + [2.25]),
    (0.155, [2.25] + [1] * 10 + [2.75]),
    (0.155, [1, 1, 1, 1.25, 5.5, 1.25, 1, "arrows"]),
]
# What each key says, in the order of ROWS (the arrows: left, down, up,
# right). A string sits in the middle; a pair is the shifted symbol over the
# plain one; a leading "<" or ">" puts it in the bottom-left or bottom-right
# corner, as on a Mac's wide keys. A Latin American layout, with symbols for
# the modifiers, as Apple prints them outside the US.
LEGENDS = [
    ["esc"] + [f"F{i}" for i in range(1, 13)] + [""],
    [("°", "|"), ("!", "1"), ('"', "2"), ("#", "3"), ("$", "4"), ("%", "5"), ("&", "6"),
     ("/", "7"), ("(", "8"), (")", "9"), ("=", "0"), ("?", "'"), ("¡", "¿"), ">⌫"],
    ["<⇥", *"QWERTYUIOP", ("¨", "´"), ("*", "+"), ("]", "}")],  # noqa: RUF001 (the key's accent)
    ["<⇪", *"ASDFGHJKL", "Ñ", ("[", "{"), ">↩"],
    ["<⇧", *"ZXCVBNM", (";", ","), (":", "."), ("_", "-"), ">⇧"],
    ["fn", "⌃", "⌥", "⌘", "", "⌘", "⌥", "◀", "▼", "▲", "▶"],
]
UNIT, GAP = 0.18, 0.028
WELL_W = 15 * UNIT - GAP + 0.07
WELL_H = sum(h for h, _ in ROWS) + GAP * (len(ROWS) - 1) + 0.07
WELL_BACK = D / 2 - 0.12


def key_layout():
    """Every key as (centre x, centre y, width, depth, corner radius, legend)."""
    keys = []
    top = WELL_BACK - 0.035
    left = -(15 * UNIT - GAP) / 2
    for (height, widths), legends in zip(ROWS, LEGENDS, strict=True):
        says = iter(legends)
        total = sum(3 if w == "arrows" else w for w in widths)
        stretch = 15 / total
        x = left
        for w in widths:
            if w == "arrows":
                half = (height - GAP / 2) / 2
                size = UNIT - GAP
                bottom = top - height
                # left and right: the lower half; middle: up over down
                for col, rows in ((0, (0,)), (1, (0, 1)), (2, (0,))):
                    cx = x + col * UNIT + size / 2
                    for row in rows:
                        cy = bottom + half / 2 + row * (half + GAP / 2)
                        keys.append((cx, cy, size, half, 0.012, next(says)))
                x += 3 * UNIT
                continue
            span = w * stretch * UNIT
            keys.append((x + (span - GAP) / 2, top - height / 2, span - GAP, height, 0.018, next(says)))
            x += span
        assert next(says, None) is None, f"row of {len(widths)} keys has more legends"
        top -= height + GAP
    return keys


def key_outlines():
    return [rect(w, h, r, cx, cy, steps=3) for cx, cy, w, h, r, _ in key_layout()]


def write_keyboard():
    """keyboard.json for keyboard_legends.py: each key's box as fractions of
    the well, from its back-left corner (the page maps the legends onto the
    keys across the well's bounds)."""
    left, back = -WELL_W / 2, WELL_BACK
    keys = [
        {
            "x": round((cx - w / 2 - left) / WELL_W, 6),
            "y": round((back - cy - h / 2) / WELL_H, 6),
            "w": round(w / WELL_W, 6),
            "h": round(h / WELL_H, 6),
            "legend": legend,
        }
        for cx, cy, w, h, _, legend in key_layout()
    ]
    with open(KEYBOARD, "w", encoding="utf-8") as out:
        json.dump({"well": [round(WELL_W, 6), round(WELL_H, 6)], "keys": keys}, out, ensure_ascii=False, indent=1)
        out.write("\n")


def laptop(mats):
    root = empty("Laptop")

    shell = solid(shape("base", rect(W, D, CORNER, steps=16)), mats["aluminum"], BASE_T, 0.02, z=BASE_T / 2)
    well = flat(shape("well", rect(WELL_W, WELL_H, 0.03, cy=WELL_BACK - WELL_H / 2)), mats["well"], BASE_T + LAYER)
    # The keys stand on the well: their bottoms are hidden under them.
    keys = solid(shape("keys", *key_outlines()), mats["keys"], KEY_T, 0.0016, z=BASE_T + LAYER + KEY_T / 2, bevel_res=1)
    pad = flat(shape("trackpad", rect(1.30, 0.74, 0.05, cy=-D / 2 + 0.11 + 0.37)), mats["trackpad"], BASE_T + LAYER)
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=24,
        radius=0.03,
        depth=W - 0.74,
        location=(0, PIVOT_Y + 0.012, BASE_T - 0.004),
        rotation=(0, math.radians(90), 0),
    )
    hinge = bpy.context.view_layer.objects.active
    hinge.data.materials.append(mats["hinge"])
    base = join("LaptopBase", [shell, well, keys, pad, hinge])

    # The lid, modelled lying screen-up with the hinge edge on y = 0 and its
    # body below z = 0, then stood up onto the hinge.
    lid_shell = to_mesh(
        solid(shape("lid", rect(W, LID_H, CORNER, cy=LID_H / 2, steps=16)), mats["aluminum"], LID_T, 0.014, z=-LID_T / 2)
    )
    paint_caps(lid_shell, up=mats["bezel"])
    top_bezel = LID_H - SCREEN_BOTTOM - SCREEN_H
    cam = flat(
        shape("camera", circle(0.013, 0, LID_H - top_bezel / 2, steps=20)),
        mats["lens"],
        LAYER,
    )
    logo = avocado(mats["logo"], 0.46)
    # Turn it over to face out of the back, its top towards the hinge: with the
    # lid shut it stands upright for someone in front, where the page's camera
    # starts (a Mac's logo is the other way up, for people facing the open lid).
    logo.data.transform(Matrix.Rotation(math.radians(180), 4, "X"))
    logo.data.transform(Matrix.Translation((0, LID_H / 2, -LID_T)))
    lid = join("LaptopLid", [lid_shell, cam, logo])
    shown = screen(
        "LaptopScreen",
        rect(SCREEN_W, SCREEN_H, 0.022, cy=SCREEN_BOTTOM + SCREEN_H / 2, steps=6),
        mats["screen"],
        LAYER,
    )
    stand_up(lid, shown)
    pivot = empty("LidPivot", (0, PIVOT_Y, PIVOT_Z), parent=root)
    adopt(root, base)
    adopt(pivot, lid, shown)
    return root, pivot


# ── the phone ────────────────────────────────────────────────────────────────


def phone(mats):
    root = empty("Phone")
    body = to_mesh(solid(shape("phone", rect(PW, PH, PR, cy=PH / 2, steps=14)), mats["frame"], PT, 0.016))
    paint_caps(body, up=mats["glass"], down=mats["back"])
    top = PH / 2 + PSH / 2
    island = flat(shape("island", rect(0.19, 0.055, 0.0275, cy=top - 0.03 - 0.0275, steps=8)), mats["island"], PT / 2 + 2 * LAYER)
    parts = [body, island]
    # Buttons: action, volume up and down on the left, power on the right.
    for side, cy, length in ((-1, 1.21, 0.07), (-1, 1.07, 0.12), (-1, 0.92, 0.12), (1, 1.02, 0.18)):
        cx = side * (PW / 2 - 0.004)
        parts.append(solid(shape("button", rect(0.022, length, 0.008, cx, cy, steps=4)), mats["frame"], 0.022, 0.006, bevel_res=2))
    # The camera block on the back, top left as you look at the back.
    bx, by = PW / 2 - 0.035 - 0.145, PH - 0.035 - 0.145
    parts.append(solid(shape("bump", rect(0.29, 0.29, 0.075, bx, by, steps=8)), mats["back"], 0.016, 0.005, z=-PT / 2 - 0.002))
    for lx, ly in ((bx - 0.065, by + 0.065), (bx + 0.065, by - 0.065)):
        parts.append(solid(shape("lens", circle(0.052, lx, ly, steps=28)), mats["lens"], 0.016, 0.005, z=-PT / 2 - 0.008))
    shell = join("PhoneBody", parts)
    shown = screen("PhoneScreen", rect(PSW, PSH, PR - (PW - PSW) / 2, cy=PH / 2, steps=12), mats["screen"], PT / 2 + LAYER)
    stand_up(shell, shown)
    adopt(root, shell, shown)
    return root


# ── output ───────────────────────────────────────────────────────────────────


def tree(root):
    out = [root]
    for child in root.children:
        out += tree(child)
    return out


def export(roots):
    bpy.ops.object.select_all(action="DESELECT")
    for root in roots:
        for obj in tree(root):
            obj.select_set(True)
    os.makedirs(LANDING, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=GLB,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        # The page decodes it with three's MeshoptDecoder.
        export_meshopt_compression_enable=True,
    )


def screen_preview(name, image_file):
    """An emissive copy of the screen with a capture on it, for the renders
    only (the page brings its own screen material)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0, 0, 0, 1)
    bsdf.inputs["Roughness"].default_value = 0.15
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(os.path.join(LANDING, image_file))
    mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.0
    return mat


def look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def render_previews(pivot, phone_root):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.035, 0.045, 0.08, 1)
    bg.inputs[1].default_value = 1.0
    scene.world = world

    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.2
    sun.data.angle = math.radians(12)
    sun.rotation_euler = (math.radians(42), math.radians(-28), math.radians(-12))
    scene.collection.objects.link(sun)
    top = bpy.data.objects.new("top", bpy.data.lights.new("top", "AREA"))
    top.data.energy = 900
    top.data.size = 7
    top.location = (0, -1.5, 6)
    scene.collection.objects.link(top)
    rim = bpy.data.objects.new("rim", bpy.data.lights.new("rim", "AREA"))
    rim.data.energy = 700
    rim.data.size = 4
    rim.data.color = (0.35, 0.5, 1.0)
    rim.location = (1.5, 4, 3)
    look_at(rim, (0.5, 0, 0.8))
    scene.collection.objects.link(rim)

    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    cam.data.lens = 60
    cam.location = (0.9, -9.8, 3.7)
    look_at(cam, (0.55, 0, 0.82))
    scene.collection.objects.link(cam)
    scene.camera = cam

    for engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = engine
            break
        except TypeError:
            continue
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1000

    laptop_screen = bpy.data.objects["LaptopScreen"]
    phone_screen = bpy.data.objects["PhoneScreen"]
    plain = laptop_screen.data.materials[0]
    laptop_screen.data.materials[0] = screen_preview("preview-laptop", "laptop-bandeja.webp")
    phone_screen.data.materials[0] = screen_preview("preview-phone", "phone-bandeja.webp")

    # End pose: lid leaning back, the phone standing at the laptop's right.
    pivot.rotation_euler = (math.radians(-20), 0, 0)
    phone_root.location = (2.12, -0.55, 0.02)
    phone_root.rotation_euler = (math.radians(-4), 0, math.radians(-20))
    scene.render.filepath = os.path.join(HERE, "devices-open.png")
    bpy.ops.render.render(write_still=True)

    # Start pose: lid shut, phone lying screen-up in front of where it stands.
    laptop_screen.data.materials[0] = plain
    phone_screen.data.materials[0] = plain
    pivot.rotation_euler = (math.radians(90), 0, 0)
    phone_root.location = (2.0, -0.2, PT / 2)
    phone_root.rotation_euler = (math.radians(-90), 0, math.radians(-8))
    scene.render.filepath = os.path.join(HERE, "devices-closed.png")
    bpy.ops.render.render(write_still=True)

    # The avocado up close, from above the shut lid, as the page first shows it.
    # The chrome would only mirror the dark world here, so it goes matte.
    top.hide_render = True
    rim.hide_render = True
    bsdf = bpy.data.materials["Aluminum"].node_tree.nodes["Principled BSDF"]
    finish = [bsdf.inputs[k].default_value for k in ("Metallic", "Roughness")]
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.6
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 0.75
    cam.location = (0, PIVOT_Y - LID_H / 2, 2)
    cam.rotation_euler = (0, 0, 0)
    scene.render.resolution_x = 900
    scene.render.resolution_y = 900
    scene.render.filepath = os.path.join(HERE, "devices-logo.png")
    bpy.ops.render.render(write_still=True)
    bsdf.inputs["Metallic"].default_value, bsdf.inputs["Roughness"].default_value = finish
    top.hide_render = rim.hide_render = False


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = {
        # Polished like chrome: the page gives it a studio to mirror.
        "aluminum": material("Aluminum", "#eceff3", roughness=0.1, metallic=1.0),
        "well": material("KeyboardWell", "#101114", roughness=0.7),
        "keys": material("Keys", "#1a1b1f", roughness=0.5),
        # Satin, so it reads as a pad on the mirror.
        "trackpad": material("Trackpad", "#b7bbc2", roughness=0.38, metallic=1.0),
        "hinge": material("Hinge", "#2a2c31", roughness=0.45, metallic=0.8),
        "bezel": material("Bezel", "#050507", roughness=0.1),
        "screen": material("Screen", "#000000", roughness=0.12),
        "lens": material("Lens", "#0a0c12", roughness=0.06),
        # Like a Mac's logo: polished, and only a little darker than the lid.
        "logo": material("Logo", "#c9ced6", roughness=0.03, metallic=1.0),
        "frame": material("PhoneFrame", "#5b6987", roughness=0.3, metallic=1.0),
        "glass": material("PhoneGlass", "#040405", roughness=0.08),
        "back": material("PhoneBack", "#2b3858", roughness=0.32),
        "island": material("Island", "#000000", roughness=0.25),
    }
    laptop_root, pivot = laptop(mats)
    phone_root = phone(mats)
    export([laptop_root, phone_root])
    write_keyboard()
    for root in (laptop_root, phone_root):
        verts = sum(len(o.data.vertices) for o in tree(root) if o.type == "MESH")
        print("DEVICES", root.name, "verts:", verts)
    print("DEVICES glb KB:", os.path.getsize(GLB) // 1024)
    render_previews(pivot, phone_root)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "devices.blend"))
    print("DEVICES OK")


main()
