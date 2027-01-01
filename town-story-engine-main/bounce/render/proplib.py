"""Prop library (Blender side): chunky, bevelled, Roblox-style props built from code. Sizes and hand grips:
core/propinfo.py. Every builder makes its parts around a root empty: base at z = 0, front facing +y, 1 unit = 1 stud.

    root = build("cookie_jar")            # -> empty with the parts parented to it
"""
import math
import random

import bmesh
import bpy

import sets as S

_MATS = {}


def _m(color, rough=0.5, emit=0.0, spec=0.35, metal=0.0):
    key = (color, rough, emit, metal)
    if key not in _MATS:
        m = S.mat("prop_%s" % color.strip("#"), color, rough, emit, spec)
        if metal > 0:
            try:
                bsdf = m.node_tree.nodes.get("Principled BSDF")
                if bsdf:
                    bsdf.inputs["Metallic"].default_value = metal
            except Exception:
                pass
        _MATS[key] = m
    return _MATS[key]


class Kit:
    def __init__(self, name):
        self.root = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(self.root)
        self.name = name

    def _ob(self, bm, color, loc, rot, rough, emit, bevel, smooth, metal=0.0):
        me = bpy.data.meshes.new(self.name)
        bm.to_mesh(me)
        bm.free()
        if smooth:
            for p in me.polygons:
                p.use_smooth = True
        me.materials.append(_m(color, rough, emit, metal=metal))
        ob = bpy.data.objects.new(self.name + "_part", me)
        bpy.context.scene.collection.objects.link(ob)
        ob.parent = self.root
        ob.location = loc
        ob.rotation_euler = tuple(math.radians(a) for a in rot)
        if bevel:
            md = ob.modifiers.new("bevel", "BEVEL")
            md.width = bevel
            md.segments = 2
            md.limit_method = "ANGLE"
        return ob

    def box(self, size, loc, color, rot=(0, 0, 0), rough=0.5, emit=0.0, bevel=0.05, metal=0.0):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=size, verts=bm.verts)
        return self._ob(bm, color, loc, rot, rough, emit, min(bevel, min(size) * 0.3), False, metal=metal)

    def cyl(self, r, h, loc, color, rot=(0, 0, 0), r2=None, sides=24, rough=0.5, emit=0.0, bevel=0.03, metal=0.0):
        """Cylinder / frustum centred on loc (axis = local z before rot)."""
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=sides, radius1=r,
                              radius2=r if r2 is None else r2, depth=h)
        return self._ob(bm, color, loc, rot, rough, emit, min(bevel, h * 0.3, r * 0.3), True, metal=metal)

    def torus(self, R, r, loc, color, rot=(0, 0, 0), seg=28, ring=10, rough=0.6, emit=0.0, metal=0.0):
        bm = bmesh.new()
        rows = []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            row = []
            for j in range(ring):
                b = 2 * math.pi * j / ring
                x = (R + r * math.cos(b)) * math.cos(a)
                y = (R + r * math.cos(b)) * math.sin(a)
                z = r * math.sin(b)
                row.append(bm.verts.new((x, y, z)))
            rows.append(row)
        for i in range(seg):
            for j in range(ring):
                a, b = rows[i][j], rows[(i + 1) % seg][j]
                c, d = rows[(i + 1) % seg][(j + 1) % ring], rows[i][(j + 1) % ring]
                bm.faces.new((a, b, c, d))
        return self._ob(bm, color, loc, rot, rough, emit, 0.0, True, metal=metal)

    def sphere(self, r, loc, color, scale=(1, 1, 1), rough=0.5, emit=0.0, metal=0.0):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=r)
        bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
        return self._ob(bm, color, loc, (0, 0, 0), rough, emit, 0.0, True, metal=metal)


# ------------------------------------------------------------------ hand props

def controller(k):
    k.box((1.1, 0.55, 0.32), (0, 0, 0.16), "#2b2f3a", bevel=0.12)
    for sx in (-1, 1):
        k.box((0.36, 0.5, 0.36), (sx * 0.52, -0.15, 0.16), "#2b2f3a", rot=(0, 0, sx * 18), bevel=0.14)
    k.cyl(0.11, 0.12, (-0.28, 0.08, 0.36), "#111318")                           # sticks
    k.cyl(0.11, 0.12, (0.12, -0.1, 0.36), "#111318")
    for (x, y, c) in ((0.38, 0.14, "#ef4444"), (0.48, 0.04, "#3b82f6"), (0.28, 0.04, "#22c55e"), (0.38, -0.06, "#facc15")):
        k.cyl(0.05, 0.06, (x, y, 0.34), c, bevel=0.01)
    k.box((0.3, 0.12, 0.04), (0, 0.12, 0.33), "#60a5fa", emit=0.8, bevel=0.01)  # light bar


def mug(k):
    k.cyl(0.32, 0.8, (0, 0, 0.4), "#f8fafc", sides=24)
    k.cyl(0.27, 0.05, (0, 0, 0.78), "#5b3a1e", bevel=0.0)                       # coffee
    k.torus(0.2, 0.06, (0.36, 0, 0.42), "#f8fafc", rot=(90, 0, 0))
    k.cyl(0.325, 0.12, (0, 0, 0.5), "#ef4444", bevel=0.01)                      # stripe


def knife(k):
    k.box((0.16, 0.8, 0.12), (0, -0.55, 0.06), "#3a2416", bevel=0.05)            # handle
    k.box((0.2, 0.08, 0.16), (0, -0.13, 0.06), "#9ca3af", bevel=0.02)            # bolster
    k.box((0.22, 1.05, 0.03), (0, 0.45, 0.06), "#e5e7eb", rough=0.2, bevel=0.01)  # blade
    k.box((0.12, 0.25, 0.03), (0.04, 0.95, 0.06), "#e5e7eb", rot=(0, 0, 20), rough=0.2, bevel=0.01)


def soda(k):
    k.cyl(0.26, 0.95, (0, 0, 0.475), "#dc2626", sides=24, rough=0.3)
    k.cyl(0.2, 0.05, (0, 0, 0.97), "#d1d5db", rough=0.25)
    k.cyl(0.265, 0.25, (0, 0, 0.55), "#f8fafc", bevel=0.0)                       # label band


def toothbrush(k):
    k.box((0.12, 1.2, 0.1), (0, 0, 0.05), "#38bdf8", bevel=0.04)
    k.box((0.16, 0.32, 0.12), (0, 0.55, 0.15), "#f8fafc", bevel=0.03)            # bristles
    k.box((0.14, 0.2, 0.05), (0, 0.6, 0.24), "#7dd3fc", bevel=0.02)             # toothpaste


def ticket(k):
    k.box((1.0, 0.03, 0.5), (0, 0, 0.25), "#fbbf24", bevel=0.01)
    k.box((0.04, 0.035, 0.5), (0.3, 0, 0.25), "#b45309", bevel=0.0)
    k.box((0.5, 0.035, 0.12), (-0.15, 0, 0.32), "#7c2d12", bevel=0.0)


def remote(k):
    k.box((0.52, 1.55, 0.24), (0, 0, 0.12), "#dc2626", bevel=0.08)
    k.cyl(0.11, 0.06, (0, 0.52, 0.25), "#facc15", emit=0.9, bevel=0.01)
    k.cyl(0.04, 0.36, (0, 0.88, 0.16), "#facc15", emit=1.2, rot=(90, 0, 0), bevel=0.01)
    for i in range(3):
        for j in range(2):
            k.box((0.11, 0.11, 0.04), (-0.11 + j * 0.22, 0.14 - i * 0.22, 0.25), "#f8fafc", bevel=0.01)


def remote_floor(k):
    remote(k)


def cookie(k):
    k.cyl(0.28, 0.12, (0, 0, 0.06), "#c98a4b", sides=20, bevel=0.04)
    rng = random.Random(3)
    for _ in range(5):
        k.box((0.06, 0.06, 0.04), (rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15), 0.13), "#3b2314", bevel=0.01)


def pizza_slice(k):
    me = bmesh.new()
    v = [me.verts.new(p) for p in ((-0.5, 0.7, 0), (0.5, 0.7, 0), (0, -0.7, 0))]
    me.faces.new(v)
    ret = bmesh.ops.extrude_face_region(me, geom=me.faces[:])
    for vv in [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]:
        vv.co.z = 0.08
    k._ob(me, "#f59e0b", (0, 0, 0), (0, 0, 0), 0.6, 0.0, 0.02, False)
    k.box((1.0, 0.18, 0.14), (0, 0.66, 0.07), "#d97706", bevel=0.06)             # crust
    for (x, y) in ((-0.15, 0.3), (0.15, 0.25), (0.0, -0.05), (0.05, 0.45)):
        k.cyl(0.09, 0.03, (x, y, 0.1), "#b91c1c", bevel=0.0)                     # pepperoni


def homework(k):
    k.box((1.3, 1.7, 0.08), (0, 0, 0.04), "#2563eb", bevel=0.03)                 # notebook cover
    k.box((1.2, 1.6, 0.04), (0.02, 0, 0.09), "#f8fafc", bevel=0.01)
    for i in range(6):
        k.box((1.0, 0.025, 0.005), (0.05, 0.6 - i * 0.22, 0.112), "#93c5fd", bevel=0.0)
    k.box((0.08, 0.9, 0.08), (0.3, -0.1, 0.16), "#facc15", rot=(0, 0, 30), bevel=0.02)  # pencil


def homework_desk(k):
    for i, (dx, dy, r) in enumerate(((0, 0, 0), (0.25, 0.1, 12), (-0.3, -0.05, -9))):
        k.box((1.2, 1.55, 0.02), (dx, dy, 0.012 + i * 0.022), "#f8fafc", rot=(0, 0, r), bevel=0.0)
    k.box((0.08, 0.9, 0.08), (0.5, 0.2, 0.1), "#facc15", rot=(0, 0, 30), bevel=0.02)


# ------------------------------------------------------------------ table / floor props

def lamp(k):
    k.cyl(0.55, 0.15, (0, 0, 0.075), "#374151", bevel=0.05)
    k.cyl(0.08, 2.2, (0, 0, 1.25), "#9ca3af")
    k.cyl(0.65, 0.8, (0, 0, 2.7), "#fde68a", r2=0.38, rough=0.8, emit=0.6)
    k.sphere(0.2, (0, 0, 2.45), "#fff7d6", emit=2.0)


def lamp_broken(k):
    k.cyl(0.55, 0.15, (-0.6, 0.2, 0.075), "#374151", bevel=0.05)                  # base on its side
    k.cyl(0.08, 2.0, (0.2, -0.1, 0.12), "#9ca3af", rot=(0, 90, 25))               # pole lying down
    k.cyl(0.65, 0.8, (1.2, -0.4, 0.45), "#fde68a", r2=0.38, rot=(80, 0, 40), rough=0.8)   # shade tipped over
    rng = random.Random(7)
    for _ in range(6):                                                             # bulb glass shards
        s = rng.uniform(0.1, 0.22)
        k.box((s, s * 0.7, 0.03), (rng.uniform(-1.2, 1.4), rng.uniform(-1.0, 1.0), 0.02), "#e0f2fe",
              rot=(0, 0, rng.uniform(0, 90)), rough=0.15, bevel=0.0)


def mud(k):
    k.cyl(1.4, 0.04, (0, 0, 0.02), "#5b3a1e", sides=14, rough=0.9, bevel=0.0)
    k.cyl(0.8, 0.045, (1.2, 0.6, 0.022), "#4a2e17", sides=11, rough=0.9, bevel=0.0)
    for i in range(4):                                                              # muddy footprints leading off
        side = 0.35 if i % 2 else -0.35
        k.box((0.45, 0.75, 0.02), (1.6 + i * 0.75, -0.6 + side * 0.3, 0.012), "#5b3a1e", rot=(0, 0, -70), rough=0.9,
              bevel=0.0)


def cookie_jar(k):
    k.cyl(0.6, 1.2, (0, 0, 0.6), "#bfe3f5", rough=0.15, sides=28)                  # glass
    k.cyl(0.66, 0.2, (0, 0, 1.3), "#b45309", sides=28)                             # lid
    k.sphere(0.16, (0, 0, 1.48), "#92400e")
    k.box((0.7, 0.04, 0.35), (0, 0.6, 0.65), "#fef3c7", bevel=0.02)                # label
    k.box((0.5, 0.045, 0.08), (0, 0.61, 0.7), "#b45309", bevel=0.0)


def plates_broken(k):
    rng = random.Random(11)
    for _ in range(9):
        s = rng.uniform(0.3, 0.7)
        x, y = rng.uniform(-1.4, 1.4), rng.uniform(-1.1, 1.1)
        k.box((s, s * 0.6, 0.05), (x, y, 0.03), "#f8fafc", rot=(rng.uniform(-8, 8), 0, rng.uniform(0, 180)), rough=0.7,
              bevel=0.01)
        k.box((s * 0.9, 0.04, 0.055), (x, y + s * 0.25, 0.035), "#2563eb", rot=(0, 0, rng.uniform(0, 180)), bevel=0.0)
    k.cyl(0.5, 0.06, (1.0, -0.8, 0.03), "#f8fafc", r2=0.4, rough=0.7)               # one plate still whole


def tray(k):
    k.box((1.8, 1.3, 0.1), (0, 0, 0.05), "#ff7a59", bevel=0.05)
    for sx in (-1, 1):
        k.box((0.08, 1.3, 0.16), (sx * 0.86, 0, 0.12), "#e8663f", bevel=0.03)
    k.cyl(0.35, 0.08, (-0.45, 0.15, 0.14), "#f8fafc", rough=0.6)                     # plate
    k.sphere(0.24, (-0.45, 0.15, 0.24), "#fbbf24", scale=(1, 1, 0.5))               # mac and cheese
    k.box((0.55, 0.4, 0.22), (0.35, 0.25, 0.21), "#7cb342", bevel=0.06)              # salad cup
    k.box((0.3, 0.3, 0.45), (0.45, -0.35, 0.32), "#f8fafc", bevel=0.05)              # milk carton
    k.box((0.31, 0.31, 0.12), (0.45, -0.35, 0.4), "#3b82f6", bevel=0.02)
    k.box((0.5, 0.35, 0.1), (-0.3, -0.35, 0.15), "#c98a4b", bevel=0.04)              # cookie


def plate_stack(k):
    for i in range(5):
        k.cyl(0.75, 0.08, (0, 0, 0.05 + i * 0.1), "#f8fafc", r2=0.65, rough=0.7)
        k.cyl(0.76, 0.02, (0, 0, 0.08 + i * 0.1), "#60a5fa", bevel=0.0)


def pizza_box(k):
    k.box((2.4, 2.4, 0.3), (0, 0, 0.15), "#d4a373", rough=0.8)
    k.box((2.4, 0.06, 2.4), (0, -1.2, 1.3), "#d4a373", rot=(-15, 0, 0), rough=0.8)  # open lid
    k.box((1.2, 0.07, 0.5), (0, -1.22, 1.6), "#dc2626", rot=(-15, 0, 0), rough=0.8)
    k.cyl(1.05, 0.08, (0, 0, 0.34), "#d97706")
    k.cyl(0.95, 0.06, (0, 0, 0.39), "#f59e0b")
    for a in range(8):
        r = 0.55 if a % 2 else 0.3
        k.cyl(0.13, 0.04, (r * math.cos(a), r * math.sin(a), 0.43), "#b91c1c", bevel=0.0)


def nest(k):
    for i in range(3):
        k.torus(0.7 - i * 0.05, 0.16, (0, 0, 0.18 + i * 0.13), ("#7a5230", "#8b6238", "#6b4423")[i])
    k.cyl(0.62, 0.12, (0, 0, 0.12), "#6b4423")
    for (x, y) in ((-0.18, 0.1), (0.15, 0.12), (0.0, -0.18)):
        k.sphere(0.17, (x, y, 0.32), "#bfdbfe", scale=(1, 1, 1.3))                   # eggs


def night_light(k):
    k.box((0.5, 0.15, 0.5), (0, 0, 0.25), "#f8fafc", bevel=0.06)
    k.sphere(0.2, (0, 0.1, 0.3), "#fff3a0", scale=(1, 0.6, 1), emit=4.0)


def console(k):
    k.box((3.0, 1.4, 1.2), (0, 0, 0.6), "#8b5a2b", rough=0.7)                    # TV stand
    k.box((2.8, 0.25, 1.6), (0, -0.2, 2.0), "#111318", rough=0.3, bevel=0.06)     # TV
    k.box((2.5, 0.05, 1.35), (0, -0.06, 2.0), "#38bdf8", emit=1.2, bevel=0.0)     # game on screen
    k.box((1.6, 0.06, 0.35), (0, -0.04, 2.25), "#22c55e", emit=1.4, bevel=0.0)
    k.box((0.9, 0.8, 0.25), (0.6, 0.1, 1.33), "#f8fafc", bevel=0.06)              # console


def skateboard(k):
    k.box((0.8, 2.6, 0.08), (0, 0, 0.36), "#7c3aed", bevel=0.04)
    k.box((0.78, 2.4, 0.01), (0, 0, 0.405), "#1f2937", bevel=0.0)                 # grip tape
    for y in (-0.85, 0.85):
        k.box((0.6, 0.12, 0.12), (0, y, 0.26), "#9ca3af", bevel=0.02)
        for x in (-0.33, 0.33):
            k.cyl(0.12, 0.12, (x, y, 0.13), "#facc15", rot=(0, 90, 0))


def bike(k):
    for y in (-1.6, 1.6):
        k.torus(0.8, 0.12, (0, y, 0.92), "#111318", rot=(0, 90, 0))
        k.cyl(0.08, 0.2, (0, y, 0.92), "#9ca3af", rot=(0, 90, 0))
        for a in range(0, 180, 45):                                                   # spokes
            k.box((0.03, 1.5, 0.03), (0, y, 0.92), "#d1d5db", rot=(a, 0, 0), bevel=0.0)
    col = "#ef4444"
    k.box((0.14, 2.1, 0.14), (0, 0.1, 1.75), col, rot=(-8, 0, 0), bevel=0.05)        # top tube
    k.box((0.14, 1.8, 0.14), (0, -0.6, 1.25), col, rot=(38, 0, 0), bevel=0.05)        # down tube
    k.box((0.14, 0.14, 1.3), (0, -0.55, 1.55), col, rot=(-15, 0, 0), bevel=0.05)      # seat tube
    k.box((0.14, 0.14, 1.2), (0, 1.35, 1.45), col, rot=(18, 0, 0), bevel=0.05)        # fork
    k.box((0.4, 0.8, 0.14), (0, -0.75, 2.27), "#1f2937", bevel=0.06)                   # seat
    k.box((1.4, 0.12, 0.12), (0, 1.15, 2.2), "#1f2937", bevel=0.04)                    # handlebar
    k.cyl(0.18, 0.2, (0, -0.1, 0.92), "#9ca3af", rot=(0, 90, 0))                        # pedals hub


def swing_set(k):
    wood, rope = "#8b5a2b", "#d6c4a8"
    for x in (-4.8, 4.8):
        for dy in (-1.6, 1.6):
            k.box((0.35, 0.35, 7.3), (x, dy * 0.5, 3.4), wood, rot=(math.degrees(math.atan2(dy, 7.0)) * -1, 0, 0),
                  bevel=0.06)
    k.box((10.0, 0.4, 0.4), (0, 0, 6.9), wood, bevel=0.06)
    for x in (-2.2, 2.2):
        for dx in (-0.55, 0.55):
            k.cyl(0.05, 5.2, (x + dx, 0, 4.25), rope, sides=8)
        k.box((1.4, 0.6, 0.12), (x, 0, 1.6), "#ef4444" if x < 0 else "#3b82f6", bevel=0.04)   # seats


def bleachers(k):
    for i in range(4):
        z = 0.9 + i * 1.0
        y = 2.0 - i * 1.3
        k.box((12.0, 1.0, 0.18), (0, y, z), "#cbd5e1", rough=0.3, bevel=0.03)              # bench plank
        k.box((12.0, 0.12, z - 0.1), (0, y + 0.55, (z - 0.1) / 2), "#64748b", bevel=0.0)      # riser
    for x in (-5.8, -2, 2, 5.8):
        k.box((0.2, 5.4, 0.2), (x, 0.0, 2.2), "#475569", rot=(-37, 0, 0), bevel=0.03)


def stairs(k):
    for i in range(6):
        k.box((5.0, 1.0, 0.5 * (i + 1)), (0, 2.5 - i * 1.0, 0.25 * (i + 1)), "#d6d3d1", rough=0.8, bevel=0.04)
    for x in (-2.6, 2.6):
        k.box((0.15, 6.4, 0.15), (x, 0, 3.4), "#9ca3af", rot=(-26, 0, 0), bevel=0.04)       # rails
        for i in range(4):
            k.box((0.12, 0.12, 1.2), (x, 2.2 - i * 1.6, 0.5 * (2 + i * 1.6) + 0.6), "#9ca3af", bevel=0.03)


# ------------------------------------------------------------------ cooties props (2026-11-19)

def marker(k):
    # chunky cartoon marker (about 1.7x real size, so it reads in a medium shot)
    k.cyl(0.24, 1.9, (0, 0, 0.95), "#f8fafc", sides=16, bevel=0.05)                    # barrel
    k.cyl(0.26, 0.7, (0, 0, 2.15), "#16a34a", sides=16, bevel=0.05)                     # cap
    k.cyl(0.25, 0.3, (0, 0, 0.6), "#16a34a", sides=16, bevel=0.03)                      # colour band
    k.cyl(0.11, 0.24, (0, 0, 2.62), "#16a34a", r2=0.04, sides=12, bevel=0.0)            # nib


def pool_noodle(k):
    k.cyl(0.32, 5.0, (0, 1.9, 0.32), "#f472b6", rot=(90, 0, 0), sides=10, rough=0.7, bevel=0.06)
    k.cyl(0.12, 5.02, (0, 1.9, 0.32), "#be185d", rot=(90, 0, 0), sides=10, bevel=0.0)   # hollow core


def oven_mitt(k):
    k.box((0.75, 0.6, 1.0), (0, 0, 0.5), "#ef4444", rough=0.9, bevel=0.22)
    k.box((0.3, 0.45, 0.55), (0.42, 0.05, 0.62), "#ef4444", rot=(0, 25, 0), rough=0.9, bevel=0.12)  # thumb
    k.box((0.8, 0.65, 0.25), (0, 0, 0.05), "#fde68a", rough=0.9, bevel=0.08)            # cuff


def mailbag(k):
    k.box((1.5, 0.6, 1.2), (0, 0, 0.6), "#1e3a8a", rough=0.8, bevel=0.15)
    k.box((1.52, 0.62, 0.45), (0, 0.02, 1.0), "#1e40af", rough=0.8, bevel=0.1)          # flap
    for i, c in enumerate(("#f8fafc", "#fde68a", "#f8fafc")):                            # letters poking out
        k.box((0.5, 0.06, 0.4), (-0.4 + i * 0.4, -0.1, 1.3), c, rot=(0, 0, 6 - i * 6), bevel=0.01)


def microphone(k):
    k.cyl(0.6, 0.12, (0, 0, 0.06), "#1f2937", sides=20)
    k.cyl(0.07, 4.2, (0, 0, 2.15), "#4b5563", sides=10, bevel=0.0)
    k.cyl(0.12, 0.6, (0, 0.1, 4.35), "#111827", rot=(-25, 0, 0), sides=12)
    k.sphere(0.2, (0, 0.25, 4.65), "#9ca3af", rough=0.3)


def soccer_ball(k):
    k.sphere(0.65, (0, 0, 0.65), "#f8fafc", rough=0.4)
    for i in range(12):                                   # small dark patches spread over the whole ball
        th = math.acos(1 - 2 * (i + 0.5) / 12)
        ph = math.pi * (1 + 5 ** 0.5) * i
        x, y, z = math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th)
        k.sphere(0.13, (0.6 * x, 0.6 * y, 0.65 + 0.6 * z), "#111827", rough=0.4)


def cereal_bowl(k):
    k.cyl(0.65, 0.5, (0, 0, 0.25), "#60a5fa", r2=0.8, sides=24, bevel=0.04)
    k.cyl(0.72, 0.06, (0, 0, 0.47), "#fef3c7", sides=24, bevel=0.0)                     # milk
    for i in range(9):
        a = i * 0.7
        k.torus(0.1, 0.04, (math.cos(a) * 0.4 * (i % 3) / 2, math.sin(a) * 0.4 * (i % 3) / 2, 0.52),
                ("#f59e0b", "#ef4444", "#22c55e")[i % 3], seg=10, ring=6)
    k.box((0.12, 1.1, 0.06), (0.35, 0.2, 0.62), "#d1d5db", rot=(20, 0, 30), rough=0.25, bevel=0.02)  # spoon


def wedding_arch(k):
    for x in (-3.4, 3.4):
        k.box((0.4, 0.4, 6.0), (x, 0, 3.0), "#f8fafc", bevel=0.08)
    for i in range(9):                                                                   # arched top
        a = math.radians(180 * i / 8)
        k.box((0.5, 0.5, 0.9), (-3.4 * math.cos(a), 0, 6.0 + 1.6 * math.sin(a)), "#f8fafc", rot=(0, -90 + 180 * i / 8, 0), bevel=0.08)
    for i in range(14):                                                                  # flowers
        a = math.radians(180 * i / 13)
        k.sphere(0.32, (-3.4 * math.cos(a), 0.25, 6.0 + 1.6 * math.sin(a)), ("#f9a8d4", "#fde68a", "#f8fafc")[i % 3])
    for x in (-3.4, 3.4):
        for j in range(4):
            k.sphere(0.28, (x, 0.25, 1.2 + j * 1.3), ("#f9a8d4", "#86efac")[j % 2])


def rocking_chair(k):
    wood = "#92400e"
    for x in (-0.9, 0.9):
        k.box((0.2, 2.6, 0.2), (x, 0, 0.15), wood, rot=(0, 0, 0), bevel=0.06)           # rockers
        k.box((0.2, 0.2, 1.4), (x, 0.8, 0.85), wood, bevel=0.05)
        k.box((0.2, 0.2, 3.4), (x, -0.8, 1.9), wood, rot=(-8, 0, 0), bevel=0.05)
        k.box((0.18, 1.6, 0.18), (x, 0.05, 2.3), wood, bevel=0.05)                     # arms
    k.box((2.0, 1.8, 0.25), (0, 0, 1.55), wood, bevel=0.06)                             # seat
    k.box((1.6, 0.18, 2.0), (0, -0.85, 2.9), wood, rot=(-8, 0, 0), bevel=0.06)          # back
    k.box((1.7, 1.5, 0.2), (0, 0.05, 1.75), "#dc2626", rough=0.9, bevel=0.08)           # cushion


def shelf_photo(k):
    k.box((3.0, 0.9, 0.18), (0, 0, 0), "#a16207", bevel=0.04)
    k.box((1.0, 0.12, 1.2), (-0.6, 0.0, 0.7), "#78350f", rot=(-8, 0, 0), bevel=0.04)    # frame
    k.box((0.8, 0.04, 1.0), (-0.6, 0.07, 0.7), "#93c5fd", rot=(-8, 0, 0), bevel=0.0)    # photo
    k.box((0.3, 0.05, 0.45), (-0.6, 0.1, 0.6), "#ef4444", rot=(-8, 0, 0), bevel=0.0)    # kid in the photo
    k.box((0.22, 0.05, 0.22), (-0.6, 0.1, 0.92), "#facc15", rot=(-8, 0, 0), bevel=0.0)


def sandbox(k):
    for (sx, sy, x, y) in ((9.0, 0.6, 0, 3.9), (9.0, 0.6, 0, -3.9), (0.6, 8.4, 4.2, 0), (0.6, 8.4, -4.2, 0)):
        k.box((sx, sy, 0.9), (x, y, 0.45), "#a16207", rough=0.8, bevel=0.08)
    k.box((7.8, 7.2, 0.5), (0, 0, 0.3), "#f2d48a", rough=1.0, bevel=0.0)                # sand
    k.box((1.0, 1.0, 0.8), (-2.5, 1.5, 0.75), "#ef4444", rot=(0, 0, 20), bevel=0.12)    # toy bucket
    k.box((0.4, 1.2, 0.15), (2.0, -1.8, 0.6), "#3b82f6", rot=(10, 0, -30), bevel=0.05)  # spade
    for i in range(5):                                                                   # mounds
        k.sphere(0.9, (-2.6 + i * 1.3, -0.6 + (i % 2) * 1.4, 0.45), "#ebc877", scale=(1, 1, 0.45), rough=1.0)


def slide(k):
    k.box((3.0, 3.0, 0.3), (0, -3.0, 5.0), "#f59e0b", bevel=0.08)                       # deck
    for (x, y) in ((-1.4, -4.4), (1.4, -4.4), (-1.4, -1.6), (1.4, -1.6)):
        k.cyl(0.18, 5.0, (x, y, 2.5), "#2563eb", sides=12)
    for i in range(6):                                                                   # ladder
        k.box((2.0, 0.2, 0.2), (0, -4.6, 0.8 * (i + 1)), "#2563eb", bevel=0.05)
    k.box((2.4, 8.0, 0.25), (0, 2.4, 2.6), "#ef4444", rot=(-35, 0, 0), bevel=0.06)       # chute
    for x in (-1.25, 1.25):
        k.box((0.18, 8.0, 0.6), (x, 2.4, 2.9), "#dc2626", rot=(-35, 0, 0), bevel=0.05)
    for x in (-1.4, 1.4):
        k.box((0.15, 3.0, 0.15), (x, -3.0, 6.2), "#2563eb", bevel=0.04)                 # rails


def jungle_gym(k):
    blue, yel = "#2563eb", "#facc15"
    for x in (-3.0, 0.0, 3.0):
        for y in (-1.5, 1.5):
            k.cyl(0.14, 5.0, (x, y, 2.5), blue, sides=10)
    for z in (1.6, 3.2, 4.8):
        for y in (-1.5, 1.5):
            k.cyl(0.11, 6.0, (0, y, z), yel, rot=(0, 90, 0), sides=10)
        for x in (-3.0, 0.0, 3.0):
            k.cyl(0.11, 3.0, (x, 0, z), yel, rot=(90, 0, 0), sides=10)


def exam_bed(k):
    k.box((2.6, 6.0, 0.5), (0, 0, 2.6), "#93c5fd", rough=0.7, bevel=0.12)                # padded top
    k.box((2.7, 6.1, 0.2), (0, 0, 2.3), "#e5e7eb", bevel=0.05)
    for (x, y) in ((-1.1, -2.6), (1.1, -2.6), (-1.1, 2.6), (1.1, 2.6)):
        k.box((0.25, 0.25, 2.2), (x, y, 1.1), "#9ca3af", bevel=0.04)
    k.box((2.4, 1.6, 0.2), (0, -2.3, 3.1), "#bfdbfe", rot=(-20, 0, 0), bevel=0.08)       # pillow end
    k.box((2.5, 5.8, 0.04), (0, 0.3, 2.87), "#f8fafc", rough=0.9, bevel=0.0)           # paper sheet


def medical_cabinet(k):
    k.box((4.0, 1.6, 3.2), (0, 0, 1.6), "#f8fafc", bevel=0.06)
    k.box((4.1, 1.7, 0.15), (0, 0, 3.25), "#cbd5e1", bevel=0.04)
    for x in (-1.0, 1.0):
        k.box((1.85, 0.06, 2.8), (x, 0.82, 1.6), "#e2e8f0", bevel=0.02)
        k.box((0.12, 0.1, 0.6), (x * 0.2, 0.88, 1.8), "#94a3b8", bevel=0.02)
    k.box((1.2, 0.1, 1.2), (0, 0.85, 4.6), "#f8fafc", bevel=0.04)                       # red cross sign
    k.box((0.8, 0.12, 0.25), (0, 0.9, 4.6), "#ef4444", bevel=0.0)
    k.box((0.25, 0.12, 0.8), (0, 0.9, 4.6), "#ef4444", bevel=0.0)
    k.cyl(0.3, 0.7, (1.3, 0, 3.7), "#fbbf24", sides=12)                                  # jar of lollipops
    for i in range(4):
        k.sphere(0.13, (1.15 + i * 0.1, 0.1 * (i % 2), 4.25), ("#ef4444", "#22c55e", "#3b82f6", "#f472b6")[i])



# ------------------------------------------------------------------ the maze (2026-11-20)

STONE, STONE2, GROOVE, IVY = "#8a8e93", "#9da0a3", "#55595e", "#2f8f3a"


def maze_door(k):
    """One leaf of the great gate: a 36-stud stone slab with iron bands (slides sideways to shut)."""
    k.box((7.4, 2.0, 36.0), (0, 0, 18.0), STONE, rough=0.9, bevel=0.1)
    for z in range(3, 36, 3):
        k.box((7.5, 2.06, 0.18), (0, 0, z), GROOVE, rough=0.9, bevel=0.0)
    for z in (6.0, 18.0, 30.0):
        k.box((7.6, 2.3, 0.8), (0, 0, z), "#3a3f47", rough=0.45, bevel=0.06)
        for x in (-2.8, 0.0, 2.8):
            k.sphere(0.28, (x, 1.18, z), "#2b2f36", rough=0.4)
    k.box((1.2, 0.3, 14.0), (2.4, 1.05, 22.0), IVY, rough=0.9, bevel=0.05)


def maze_slab(k):
    """A moving maze wall segment, 16 long x 3 thick x 36 tall (slides across a hall at night)."""
    k.box((16.0, 3.0, 36.0), (0, 0, 18.0), STONE, rough=0.9, bevel=0.1)
    for z in range(3, 36, 3):
        k.box((16.1, 3.06, 0.18), (0, 0, z), GROOVE, rough=0.9, bevel=0.0)
    k.box((16.6, 3.6, 0.8), (0, 0, 36.4), "#b9bcbf", rough=0.85, bevel=0.05)
    k.box((16.5, 3.5, 1.2), (0, 0, 0.6), "#3f7d36", rough=0.95, bevel=0.05)
    for (x, L) in ((-5.0, 16.0), (3.5, 11.0)):
        k.box((2.2, 3.4, L), (x, 0, 36 - L / 2), IVY, rough=0.9, bevel=0.05)


def door_leaf(k):
    """The tiny door's wooden leaf, hinged at x = 0 and extending to +x (swing it with path yaw)."""
    k.box((3.5, 0.3, 5.5), (1.8, 0, 2.75), "#7c4a24", rough=0.7, bevel=0.06)
    for z in (1.0, 4.4):
        k.box((3.6, 0.42, 0.35), (1.8, 0, z), "#3a3f47", rough=0.45, bevel=0.04)
    k.sphere(0.2, (3.1, 0.28, 2.7), "#facc15", rough=0.3)


def statue_broken(k):
    """A broken stone statue on a pedestal: legs and half a torso standing, the head on the ground."""
    k.box((4.0, 4.0, 2.4), (0, 0, 1.2), STONE2, rough=0.9, bevel=0.15)
    k.box((4.4, 4.4, 0.4), (0, 0, 2.5), STONE, rough=0.9, bevel=0.1)
    for x in (-0.6, 0.6):
        k.box((1.0, 1.0, 3.0), (x, 0, 4.2), STONE2, rough=0.9, bevel=0.1)
    k.box((2.4, 1.2, 2.0), (0, 0, 6.6), STONE2, rough=0.9, bevel=0.1)
    k.box((1.2, 1.1, 0.8), (-0.4, 0.1, 7.9), STONE2, rot=(0, 25, 10), rough=0.9, bevel=0.1)
    k.box((1.0, 1.0, 1.0), (1.5, 0.2, 3.2), STONE2, rot=(30, 10, 0), rough=0.9, bevel=0.1)
    k.box((1.6, 1.6, 1.6), (2.6, 2.0, 0.8), STONE2, rot=(15, 0, 35), rough=0.9, bevel=0.2)
    for x in (2.3, 2.9):
        k.box((0.3, 0.1, 0.3), (x, 2.75, 1.05), "#3b3f45", rot=(15, 0, 35), rough=0.9, bevel=0.0)
    k.box((1.5, 0.35, 6.0), (-1.4, 2.0, 4.0), IVY, rough=0.9, bevel=0.05)


def puddle(k):
    """A dark, shiny puddle with two ripple rings (the stomps make it ripple)."""
    k.cyl(2.2, 0.05, (0, 0, 0.04), "#1e3a5f", rough=0.05, bevel=0.0, sides=28)
    k.cyl(1.4, 0.06, (0.4, -0.5, 0.045), "#27507d", rough=0.04, bevel=0.0, sides=24)
    k.torus(1.0, 0.05, (0.3, 0.2, 0.08), "#9cc3e6", rough=0.1)
    k.torus(1.6, 0.04, (0.3, 0.2, 0.08), "#7ea7cf", rough=0.1)


def fallen_slab(k):
    """A big wall slab fallen against the wall behind it (-y), leaving a low gap underneath to hide in."""
    k.box((9.0, 1.6, 9.5), (0, -1.8, 3.6), STONE, rot=(-48, 0, 0), rough=0.9, bevel=0.12)
    for (x, y, sz) in ((-4.0, 1.2, 1.2), (4.2, 0.8, 1.0), (3.4, 2.0, 0.7), (-3.0, 2.1, 0.6)):
        k.box((sz, sz, sz), (x, y, sz / 2), STONE2, rot=(0, 0, 25), rough=0.9, bevel=0.1)
    k.box((2.0, 0.4, 5.0), (-2.5, -0.2, 6.0), IVY, rot=(-48, 0, 0), rough=0.9, bevel=0.05)


def _maze_lines(k, w, h, y, z0, color="#3b2f2f", seed=3):
    r = random.Random(seed)
    for i in range(7):
        horiz = r.random() < 0.5
        L = r.uniform(0.25, 0.7) * (w if horiz else h)
        x, z = r.uniform(-w / 2 + 0.1, w / 2 - 0.1), r.uniform(z0 - h / 2 + 0.1, z0 + h / 2 - 0.1)
        sx, sz = (L, 0.05) if horiz else (0.05, L)
        x = max(-w / 2 + sx / 2, min(w / 2 - sx / 2, x))
        z = max(z0 - h / 2 + sz / 2, min(z0 + h / 2 - sz / 2, z))
        k.box((sx, 0.02, sz), (x, y, z), color, rough=0.8, bevel=0.0)


def map_paper(k):
    """A hand-drawn paper map of the maze (held up in the fist, face toward +y)."""
    k.box((1.5, 0.04, 1.15), (0, 0, 0.58), "#f3e3bf", rough=0.85, bevel=0.0)
    _maze_lines(k, 1.4, 1.05, 0.03, 0.58)


def map_stack(k):
    """A tall wobbly stack of paper maps (stack several to reach a ceiling)."""
    r = random.Random(9)
    z = 0.0
    while z < 9.6:
        t = r.uniform(0.25, 0.6)
        k.box((2.4, 1.8, t), (r.uniform(-0.15, 0.15), r.uniform(-0.12, 0.12), z + t / 2),
              r.choice(("#f3e3bf", "#efe0bb", "#f8ecd0", "#e9d6aa")), rot=(0, 0, r.uniform(-6, 6)), rough=0.9, bevel=0.0)
        z += t
    k.box((2.0, 0.02, 1.4), (0.1, 0.92, 9.0), "#f3e3bf", rot=(70, 0, 8), rough=0.9, bevel=0.0)


def map_pile(k):
    """Maps spread on a desk, the same corner circled in red on every one (top at z ~0.3)."""
    r = random.Random(4)
    for i in range(6):
        x, y = r.uniform(-1.1, 1.1), r.uniform(-0.6, 0.6)
        k.box((1.5, 1.15, 0.04), (x, y, 0.05 + i * 0.045), "#f3e3bf", rot=(0, 0, r.uniform(-20, 20)), rough=0.9, bevel=0.0)
        k.torus(0.18, 0.025, (x + 0.45, y - 0.3, 0.09 + i * 0.045), "#dc2626", rough=0.6)


def pizza_box_open(k):
    """An open pizza box, lid up, completely empty except crumbs."""
    k.box((2.4, 2.4, 0.3), (0, 0, 0.15), "#d4a373", rough=0.8)
    k.box((2.2, 2.2, 0.04), (0, 0, 0.31), "#c08a5a", rough=0.85, bevel=0.0)
    k.box((2.4, 0.06, 2.4), (0, -1.2, 1.3), "#d4a373", rot=(-15, 0, 0), rough=0.8)
    k.box((1.2, 0.07, 0.5), (0, -1.22, 1.6), "#dc2626", rot=(-15, 0, 0), rough=0.8)
    for (x, y) in ((0.3, 0.2), (-0.5, -0.1), (0.1, -0.6)):
        k.box((0.12, 0.12, 0.06), (x, y, 0.35), "#b45309", rough=0.9, bevel=0.0)


def finish_ribbon(k):
    """Two posts with a finish banner on top and a ribbon across (race finish line)."""
    for x in (-4.0, 4.0):
        k.box((0.35, 0.35, 4.6), (x, 0, 2.3), "#f8fafc", rough=0.5, bevel=0.05)
    k.box((8.4, 0.2, 1.0), (0, 0, 4.3), "#16a34a", rough=0.6, bevel=0.05)
    k.box((8.0, 0.06, 0.14), (0, 0, 2.7), "#ef4444", rough=0.6, bevel=0.0)
    for x in range(-3, 4):
        k.box((0.45, 0.22, 0.45), (x * 1.1, 0.02, 4.3), "#111827" if x % 2 else "#ffffff", rough=0.6, bevel=0.0)


def gold_coin(k):
    k.cyl(0.4, 0.12, (0, 0, 0.42), "#facc15", rot=(90, 0, 0), sides=28, rough=0.18, emit=0.2, metal=0.92)
    k.torus(0.38, 0.04, (0, 0, 0.42), "#fbbf24", rot=(90, 0, 0), rough=0.16, metal=0.95)
    k.cyl(0.24, 0.15, (0, 0, 0.42), "#f59e0b", rot=(90, 0, 0), sides=24, rough=0.22, metal=0.9)


def balloon(k):
    k.cyl(0.025, 1.35, (0, 0, 0.68), "#e5e7eb", sides=10, bevel=0.0)
    k.sphere(0.55, (0, 0, 1.85), "#ef4444", scale=(0.95, 0.95, 1.15), rough=0.2)
    k.sphere(0.14, (0.18, 0.32, 2.08), "#fca5a5", rough=0.15, emit=0.3)


def lantern(k):
    k.box((0.72, 0.72, 0.16), (0, 0, 0.08), "#374151", rough=0.45)
    k.cyl(0.28, 0.75, (0, 0, 0.54), "#fef08a", rough=0.2, emit=1.8, sides=16)
    k.box((0.76, 0.76, 0.16), (0, 0, 0.98), "#374151", rough=0.45)
    k.cyl(0.22, 0.25, (0, 0, 1.18), "#d97706", r2=0.06, sides=12)


def umbrella(k):
    k.cyl(0.06, 2.5, (0, 0, 1.25), "#78350f", sides=12)
    k.torus(0.18, 0.055, (0.16, 0, 0.12), "#78350f", rot=(90, 0, 0))
    k.cyl(1.3, 0.65, (0, 0, 2.55), "#ef4444", r2=0.1, sides=12, rough=0.4)
    k.cyl(1.26, 0.66, (0, 0, 2.54), "#facc15", r2=0.1, sides=6, rough=0.4)


def trophy(k):
    k.box((0.56, 0.56, 0.22), (0, 0, 0.11), "#78350f", rough=0.5)
    k.cyl(0.12, 0.32, (0, 0, 0.38), "#facc15", sides=16, rough=0.2)
    k.cyl(0.2, 0.55, (0, 0, 0.8), "#fbbf24", r2=0.42, sides=20, rough=0.2, emit=0.25)
    for sx in (-1, 1):
        k.torus(0.16, 0.045, (sx * 0.36, 0, 0.86), "#facc15", rot=(90, 0, 0))


def magic_book(k):
    k.box((0.95, 1.25, 0.22), (0, 0, 0.11), "#4338ca", rough=0.45, bevel=0.04)
    k.box((0.86, 1.15, 0.16), (0.04, 0, 0.11), "#fef3c7", rough=0.85, bevel=0.01)
    k.box((0.4, 0.4, 0.05), (0, 0, 0.23), "#facc15", rough=0.2, emit=0.6)


def samosa(k):
    k.cyl(0.42, 0.42, (0, 0, 0.21), "#d97706", r2=0.05, sides=3, rough=0.75, bevel=0.05)


def laddu(k):
    k.sphere(0.28, (0, 0, 0.28), "#f59e0b", rough=0.75)
    k.sphere(0.18, (0.06, 0.05, 0.32), "#fbbf24", rough=0.7)


def teapot(k):
    k.cyl(0.38, 0.58, (0, 0, 0.3), "#38bdf8", sides=20, rough=0.25)
    k.cyl(0.28, 0.12, (0, 0, 0.62), "#e0f2fe", r2=0.1, sides=18)
    k.cyl(0.08, 0.42, (0.4, 0, 0.4), "#38bdf8", rot=(0, 52, 0), sides=12)
    k.torus(0.18, 0.05, (-0.4, 0, 0.34), "#0284c7", rot=(90, 0, 0))


def kite(k):
    k.box((1.35, 0.08, 1.35), (0, 0, 1.15), "#ec4899", rot=(0, 45, 0), rough=0.45, bevel=0.02)
    k.box((1.05, 0.1, 1.05), (0, 0, 1.15), "#facc15", rot=(0, 45, 0), rough=0.45, bevel=0.01)
    for t in range(4):
        k.box((0.22, 0.06, 0.16), (0.08 * (1 if t % 2 else -1), 0, 0.2 + t * 0.15), "#38bdf8", rot=(0, 20 * (-1 if t % 2 else 1), 0))


def alarm_clock(k):
    k.cyl(0.75, 0.55, (0, 0, 0.9), "#dc2626", rot=(90, 0, 0), sides=24, rough=0.3)
    k.cyl(0.62, 0.6, (0, 0.04, 0.9), "#f8fafc", rot=(90, 0, 0), sides=24, rough=0.3)
    for sx in (-1, 1):
        k.sphere(0.28, (sx * 0.58, 0, 1.68), "#facc15", rough=0.25)
    k.box((0.1, 0.08, 0.42), (0, 0.34, 1.02), "#111827")
    k.box((0.32, 0.08, 0.08), (0.14, 0.34, 0.9), "#111827")


def dragon_egg(k):
    k.sphere(0.72, (0, 0, 1.0), "#059669", scale=(0.88, 0.88, 1.32), rough=0.35)
    for z, r in ((0.6, 0.66), (1.0, 0.72), (1.45, 0.55)):
        k.torus(r, 0.07, (0, 0, z), "#facc15", rough=0.25, emit=0.45)


def bucket(k):
    k.cyl(0.62, 1.35, (0, 0, 0.68), "#94a3b8", r2=0.75, sides=24, rough=0.28, metal=0.85)
    k.torus(0.75, 0.045, (0, 0, 1.35), "#cbd5e1", rough=0.2, metal=0.9)
    k.torus(0.78, 0.035, (0, 0, 1.36), "#475569", rot=(28, 0, 0), rough=0.3, metal=0.85)
    k.cyl(0.68, 0.08, (0, 0, 1.24), "#bae6fd", sides=24, rough=0.06, emit=0.85)


def mirror(k):
    k.box((2.4, 0.35, 5.0), (0, 0, 2.55), "#b45309", rough=0.28, bevel=0.12, metal=0.75)
    k.box((2.18, 0.37, 4.7), (0, 0.01, 2.6), "#facc15", rough=0.2, bevel=0.05, metal=0.88)
    k.box((1.95, 0.39, 4.4), (0, 0.03, 2.62), "#dbeafe", rough=0.04, emit=0.25, bevel=0.02)
    k.box((2.8, 0.9, 0.25), (0, 0, 0.12), "#78350f", rough=0.55)


def piggy_bank(k):
    k.box((1.9, 1.3, 1.2), (0, 0, 0.75), "#f472b6", rough=0.28, bevel=0.25)
    k.cyl(0.32, 0.26, (1.0, 0, 0.72), "#f9a8d4", rot=(0, 90, 0), sides=18, rough=0.3)
    for z in (0.68, 0.76):
        k.sphere(0.05, (1.14, 0.11 if z < 0.72 else -0.11, z), "#be185d")
    k.box((0.5, 0.12, 0.08), (0, 0, 1.36), "#111827")
    k.cyl(0.24, 0.05, (0, 0, 1.42), "#facc15", rot=(0, 15, 0), rough=0.18, metal=0.9)
    for sx in (-0.55, 0.55):
        for sy in (-0.38, 0.38):
            k.cyl(0.18, 0.35, (sx, sy, 0.18), "#db2777")


def shoe(k):
    k.box((0.56, 1.18, 0.14), (0, 0.02, 0.07), "#f8fafc", bevel=0.05, rough=0.45)
    k.box((0.52, 0.96, 0.34), (0, -0.06, 0.28), "#2563eb", bevel=0.14, rough=0.4)
    k.sphere(0.27, (0, 0.42, 0.24), "#f8fafc", scale=(1.0, 1.1, 0.75), rough=0.35)
    for y in (0.05, 0.18, 0.3):
        k.box((0.36, 0.05, 0.04), (0, y, 0.46), "#ffffff", bevel=0.01)


def bag(k):
    k.box((1.2, 0.68, 1.45), (0, 0, 0.75), "#dc2626", bevel=0.18, rough=0.5)
    k.box((0.92, 0.26, 0.72), (0, 0.42, 0.5), "#b91c1c", bevel=0.1, rough=0.5)
    k.box((0.76, 0.08, 0.05), (0, 0.56, 0.8), "#facc15", bevel=0.01, metal=0.85)
    k.torus(0.22, 0.05, (0, -0.05, 1.54), "#1f2937", rot=(0, 90, 0))


def key(k):
    k.torus(0.2, 0.05, (0, -0.35, 0.08), "#facc15", rough=0.18, metal=0.95)
    k.cyl(0.055, 0.72, (0, 0.18, 0.08), "#facc15", rot=(90, 0, 0), sides=14, rough=0.18, metal=0.95)
    k.box((0.18, 0.09, 0.06), (0.11, 0.46, 0.08), "#fbbf24", metal=0.95, rough=0.2)
    k.box((0.14, 0.09, 0.06), (0.09, 0.32, 0.08), "#fbbf24", metal=0.95, rough=0.2)


def crown(k):
    k.cyl(0.55, 0.26, (0, 0, 0.13), "#facc15", sides=24, rough=0.16, metal=0.95)
    k.sphere(0.46, (0, 0, 0.34), "#991b1b", scale=(1.0, 1.0, 0.72), rough=0.8)
    for i in range(6):
        a = 2 * math.pi * i / 6
        x, y = 0.5 * math.cos(a), 0.5 * math.sin(a)
        k.cyl(0.11, 0.4, (x, y, 0.42), "#facc15", r2=0.02, sides=6, rough=0.16, metal=0.95)
        k.sphere(0.075, (x * 1.04, y * 1.04, 0.32), "#ef4444" if i % 2 == 0 else "#3b82f6", rough=0.1, emit=0.25)


def glasses(k):
    for sx in (-1, 1):
        k.torus(0.22, 0.045, (sx * 0.28, 0.42, 0.18), "#111827", rot=(90, 0, 0), rough=0.2)
        k.cyl(0.19, 0.03, (sx * 0.28, 0.42, 0.18), "#bae6fd", rot=(90, 0, 0), rough=0.05, emit=0.15)
        k.box((0.05, 0.78, 0.05), (sx * 0.49, 0.02, 0.2), "#111827")
    k.box((0.18, 0.05, 0.05), (0, 0.42, 0.2), "#111827")


def hat(k):
    k.cyl(0.68, 0.07, (0, 0, 0.04), "#1f2937", sides=28, rough=0.65)
    k.cyl(0.42, 0.65, (0, 0, 0.38), "#1f2937", r2=0.38, sides=24, rough=0.65)
    k.cyl(0.43, 0.12, (0, 0, 0.15), "#dc2626", sides=24, rough=0.35)


def pillow(k):
    k.box((1.5, 1.1, 0.42), (0, 0, 0.22), "#f8fafc", bevel=0.18, rough=0.8)
    k.box((1.52, 1.12, 0.06), (0, 0, 0.22), "#93c5fd", bevel=0.02, rough=0.6)


def candle(k):
    k.cyl(0.26, 0.07, (0, 0, 0.035), "#d97706", sides=20, rough=0.2, metal=0.9)
    k.cyl(0.13, 0.72, (0, 0, 0.42), "#fef3c7", sides=18, rough=0.4)
    k.sphere(0.1, (0, 0, 0.94), "#fb923c", scale=(0.65, 0.65, 1.6), emit=2.8)
    k.sphere(0.05, (0, 0, 0.9), "#fef08a", scale=(0.6, 0.6, 1.2), emit=4.0)


def ice_cream(k):
    k.cyl(0.28, 0.85, (0, 0, 0.42), "#d97706", r2=0.04, rot=(180, 0, 0), sides=16, rough=0.75)
    k.sphere(0.29, (0, 0, 0.92), "#f9a8d4", rough=0.45)
    k.sphere(0.24, (0, 0.03, 1.16), "#fef3c7", rough=0.45)
    k.sphere(0.075, (0, 0.04, 1.38), "#dc2626", rough=0.15)


def mango(k):
    k.sphere(0.28, (0, 0, 0.26), "#f59e0b", scale=(0.88, 1.22, 0.85), rough=0.35)
    k.sphere(0.22, (0, 0.14, 0.3), "#ef4444", scale=(0.75, 0.8, 0.75), rough=0.35)
    k.box((0.04, 0.16, 0.03), (0.08, 0.32, 0.38), "#16a34a", rot=(10, 0, 35))


def banana(k):
    k.cyl(0.11, 0.55, (0, -0.18, 0.18), "#facc15", rot=(70, 0, 0), sides=14, rough=0.35)
    k.cyl(0.11, 0.55, (0, 0.2, 0.18), "#facc15", rot=(-70, 0, 0), sides=14, rough=0.35)
    k.box((0.06, 0.1, 0.06), (0, -0.46, 0.26), "#78350f")


def roti(k):
    k.cyl(0.46, 0.04, (0, 0, 0.02), "#cbd5e1", sides=24, rough=0.2, metal=0.85)
    k.cyl(0.38, 0.07, (0, 0, 0.07), "#e6b87d", sides=24, rough=0.85)


def torch(k):
    k.cyl(0.11, 0.85, (0, 0, 0.45), "#374151", sides=18, rough=0.35, metal=0.7)
    k.cyl(0.2, 0.25, (0, 0, 0.96), "#1f2937", r2=0.12, sides=18, rough=0.3, metal=0.7)
    k.cyl(0.17, 0.04, (0, 0, 1.09), "#fef08a", sides=18, rough=0.1, emit=3.2)


def letter(k):
    k.box((1.08, 0.74, 0.05), (0, 0, 0.03), "#fefce8", bevel=0.01, rough=0.7)
    k.box((0.76, 0.04, 0.055), (0, 0.16, 0.03), "#cbd5e1", rot=(0, 0, 22))
    k.box((0.76, 0.04, 0.055), (0, 0.16, 0.03), "#cbd5e1", rot=(0, 0, -22))
    k.cyl(0.1, 0.035, (0, 0.0, 0.065), "#dc2626", sides=16, rough=0.25)


def bottle(k):
    k.cyl(0.22, 0.78, (0, 0, 0.4), "#93c5fd", sides=20, rough=0.08)
    k.cyl(0.19, 0.45, (0, 0, 0.26), "#38bdf8", sides=18, rough=0.06, emit=0.25)
    k.cyl(0.09, 0.34, (0, 0, 0.95), "#93c5fd", r2=0.21, sides=18, rough=0.08)
    k.cyl(0.095, 0.12, (0, 0, 1.16), "#92400e", sides=14, rough=0.75)


def soap(k):
    k.box((0.68, 0.44, 0.22), (0, 0, 0.11), "#f472b6", bevel=0.08, rough=0.22)
    for (x, y, r) in ((0.18, 0.1, 0.09), (-0.16, -0.08, 0.07), (0.04, -0.14, 0.06)):
        k.sphere(r, (x, y, 0.24), "#f0f9ff", rough=0.05, emit=0.45)


def pencil(k):
    k.cyl(0.075, 1.1, (0, 0, 0.56), "#facc15", sides=6, rough=0.4)
    k.cyl(0.078, 0.12, (0, 0, 1.15), "#cbd5e1", sides=12, rough=0.2, metal=0.9)
    k.cyl(0.074, 0.16, (0, 0, 1.28), "#f472b6", sides=14, rough=0.7)
    k.cyl(0.075, 0.22, (0, 0, -0.1), "#fde68a", r2=0.01, rot=(180, 0, 0), sides=12)
    k.sphere(0.025, (0, 0, -0.2), "#111827")


def cup(k):
    k.cyl(0.38, 0.05, (0, 0, 0.03), "#f8fafc", r2=0.24, sides=24, rough=0.2)
    k.cyl(0.24, 0.36, (0, 0, 0.23), "#f8fafc", r2=0.3, sides=24, rough=0.2)
    k.torus(0.14, 0.035, (0.29, 0, 0.25), "#f8fafc", rot=(90, 0, 0), rough=0.2)
    k.cyl(0.24, 0.04, (0, 0, 0.37), "#78350f", sides=20, rough=0.1)


def whistle(k):
    k.cyl(0.16, 0.26, (0, 0.08, 0.18), "#e2e8f0", rot=(0, 90, 0), sides=20, rough=0.15, metal=0.92)
    k.box((0.18, 0.38, 0.18), (0, -0.18, 0.22), "#cbd5e1", rough=0.15, metal=0.92)
    k.torus(0.09, 0.02, (0, 0.26, 0.18), "#94a3b8", rot=(90, 0, 0), metal=0.92)


def broom(k):
    k.cyl(0.07, 3.3, (0, 0, 2.55), "#92400e", sides=14, rough=0.6)
    k.cyl(0.46, 0.95, (0, 0, 0.48), "#eab308", r2=0.15, sides=16, rough=0.85)
    k.cyl(0.24, 0.12, (0, 0, 0.9), "#dc2626", sides=16, rough=0.45)


def cake(k):
    k.cyl(1.15, 0.14, (0, 0, 0.07), "#f8fafc", sides=28, rough=0.25)
    k.cyl(0.98, 0.65, (0, 0, 0.45), "#fef3c7", sides=28, rough=0.5)
    k.cyl(0.72, 0.52, (0, 0, 1.02), "#f9a8d4", sides=24, rough=0.45)
    k.cyl(1.01, 0.12, (0, 0, 0.74), "#ec4899", sides=28, rough=0.35)
    for i in range(5):
        a = 2 * math.pi * i / 5
        x, y = 0.46 * math.cos(a), 0.46 * math.sin(a)
        k.cyl(0.045, 0.35, (x, y, 1.44), "#38bdf8" if i % 2 else "#facc15", sides=10)
        k.sphere(0.055, (x, y, 1.66), "#fb923c", scale=(0.7, 0.7, 1.4), emit=2.6)


def fridge(k):
    k.box((3.2, 2.5, 7.2), (0, 0, 3.65), "#e2e8f0", bevel=0.18, rough=0.22)
    k.box((3.24, 0.08, 0.08), (0, 1.25, 4.9), "#64748b", bevel=0.01)
    k.box((0.12, 0.18, 1.4), (-1.15, 1.38, 6.0), "#94a3b8", rough=0.18, metal=0.9)
    k.box((0.12, 0.18, 2.4), (-1.15, 1.38, 3.2), "#94a3b8", rough=0.18, metal=0.9)
    k.box((0.55, 0.06, 0.25), (0.8, 1.27, 6.3), "#38bdf8", emit=0.9, bevel=0.01)


def bell(k):
    k.box((1.9, 0.32, 0.25), (0, 0, 2.55), "#78350f", rough=0.65)
    k.cyl(0.95, 1.45, (0, 0, 1.45), "#facc15", r2=0.45, sides=28, rough=0.16, metal=0.95)
    k.torus(0.94, 0.09, (0, 0, 0.74), "#eab308", rough=0.18, metal=0.95)
    k.sphere(0.22, (0, 0, 0.6), "#b45309", rough=0.25, metal=0.9)


def car(k):
    k.box((4.6, 9.2, 1.45), (0, 0, 1.35), "#ef4444", bevel=0.25, rough=0.22)
    k.box((4.1, 4.6, 1.3), (0, -0.4, 2.65), "#ef4444", bevel=0.22, rough=0.22)
    k.box((3.8, 4.8, 0.95), (0, -0.4, 2.62), "#93c5fd", bevel=0.12, rough=0.08, emit=0.18)
    for sx in (-1.55, 1.55):
        k.sphere(0.32, (sx, 4.6, 1.45), "#fef08a", rough=0.1, emit=2.0)
        k.sphere(0.26, (sx, -4.6, 1.45), "#dc2626", rough=0.2, emit=1.1)
    for sx in (-2.35, 2.35):
        for sy in (-2.8, 2.8):
            k.cyl(0.85, 0.55, (sx, sy, 0.85), "#111827", rot=(0, 90, 0), sides=22, rough=0.75)
            k.cyl(0.48, 0.6, (sx, sy, 0.85), "#cbd5e1", rot=(0, 90, 0), sides=18, rough=0.2, metal=0.9)


def boat(k):
    k.box((3.8, 8.2, 1.1), (0, 0, 0.65), "#92400e", bevel=0.25, rough=0.65)
    k.box((3.2, 6.8, 0.8), (0, 0, 0.92), "#78350f", bevel=0.1, rough=0.7)
    for y in (-1.5, 1.2):
        k.box((3.4, 0.75, 0.16), (0, y, 1.15), "#b45309", bevel=0.03)
    k.box((0.5, 0.5, 1.6), (0, 3.9, 1.05), "#d97706", rot=(15, 0, 0), bevel=0.1)


def well(k):
    k.cyl(2.1, 2.1, (0, 0, 1.05), "#94a3b8", sides=20, rough=0.88)
    k.torus(2.05, 0.25, (0, 0, 2.1), "#64748b", rough=0.85)
    k.cyl(1.75, 0.1, (0, 0, 1.75), "#38bdf8", sides=20, rough=0.08, emit=0.35)
    for sx in (-1.85, 1.85):
        k.box((0.35, 0.35, 4.6), (sx, 0, 4.2), "#78350f", rough=0.7)
    k.box((4.4, 3.6, 0.45), (0, 0, 6.6), "#b45309", rot=(0, 0, 0), bevel=0.1)
    k.cyl(0.22, 3.8, (0, 0, 5.2), "#92400e", rot=(0, 90, 0))


def ladder(k):
    for sx in (-0.85, 0.85):
        k.box((0.2, 0.25, 8.0), (sx, 0, 4.0), "#b45309", bevel=0.04, rough=0.6)
    for r in range(7):
        k.cyl(0.08, 1.65, (0, 0, 0.9 + r * 1.05), "#d97706", rot=(0, 90, 0), sides=12)


def suitcase(k):
    k.box((2.3, 1.0, 1.6), (0, 0, 0.85), "#92400e", bevel=0.15, rough=0.45)
    k.torus(0.26, 0.06, (0, 0, 1.72), "#451a03", rot=(0, 90, 0))
    for sx in (-0.7, 0.7):
        k.box((0.22, 1.06, 1.64), (sx, 0, 0.85), "#d97706", bevel=0.02, metal=0.85)


def gift_box(k):
    k.box((1.7, 1.7, 1.5), (0, 0, 0.75), "#ef4444", bevel=0.08, rough=0.35)
    k.box((1.82, 1.82, 0.28), (0, 0, 1.52), "#dc2626", bevel=0.06, rough=0.35)
    k.box((0.28, 1.86, 1.7), (0, 0, 0.85), "#facc15", bevel=0.02, metal=0.6)
    k.box((1.86, 0.28, 1.7), (0, 0, 0.85), "#facc15", bevel=0.02, metal=0.6)


def fan(k):
    k.cyl(0.85, 0.16, (0, 0, 0.08), "#cbd5e1", sides=24, rough=0.25, metal=0.85)
    k.cyl(0.14, 3.6, (0, 0, 1.9), "#94a3b8", sides=16, rough=0.2, metal=0.9)
    k.torus(0.88, 0.06, (0, 0.15, 4.1), "#e2e8f0", rot=(90, 0, 0), metal=0.85)
    k.cyl(0.2, 0.25, (0, 0.15, 4.1), "#3b82f6", rot=(90, 0, 0), sides=16)
    for k_b in range(3):
        k.box((0.26, 0.06, 1.4), (0, 0.18, 4.1), "#60a5fa", rot=(0, k_b * 120, 0), bevel=0.02)


def radio(k):
    k.box((2.1, 0.9, 1.35), (0, 0, 0.7), "#1f2937", bevel=0.14, rough=0.35)
    for sx in (-0.58, 0.58):
        k.cyl(0.36, 0.94, (sx, 0.04, 0.68), "#374151", rot=(90, 0, 0), sides=20, metal=0.7)
    k.box((0.55, 0.06, 0.28), (0, 0.46, 0.92), "#facc15", emit=0.9)
    k.cyl(0.03, 1.2, (0.85, -0.2, 1.8), "#e2e8f0", rot=(0, -18, 0), metal=0.95)


def drum(k):
    k.cyl(1.0, 1.3, (0, 0, 0.7), "#dc2626", sides=28, rough=0.3)
    for z in (0.12, 1.32):
        k.torus(1.0, 0.06, (0, 0, z), "#facc15", rough=0.18, metal=0.95)
    k.cyl(0.95, 0.06, (0, 0, 1.34), "#fefce8", sides=28, rough=0.6)


def scale(k):
    k.box((1.2, 0.8, 0.2), (0, 0, 0.1), "#78350f", rough=0.5)
    k.cyl(0.1, 1.8, (0, 0, 1.0), "#facc15", sides=16, rough=0.18, metal=0.95)
    k.box((2.1, 0.12, 0.12), (0, 0, 1.85), "#facc15", metal=0.95)
    for sx in (-0.9, 0.9):
        k.cyl(0.45, 0.08, (sx, 0, 1.15), "#eab308", r2=0.32, sides=20, rough=0.18, metal=0.95)


def pot(k):
    k.cyl(0.9, 1.3, (0, 0, 0.65), "#b45309", r2=1.05, sides=24, rough=0.55)
    k.torus(1.02, 0.09, (0, 0, 1.28), "#92400e", rough=0.55)
    k.cyl(0.94, 0.08, (0, 0, 1.18), "#fef08a", sides=20, rough=0.12, emit=0.5)


def scooter(k):
    k.box((0.9, 2.8, 0.16), (0, 0, 0.42), "#3b82f6", bevel=0.06, rough=0.3)
    k.cyl(0.08, 2.5, (0, 1.2, 1.65), "#e2e8f0", rot=(-12, 0, 0), sides=14, metal=0.9)
    k.box((1.2, 0.14, 0.14), (0, 0.95, 2.85), "#ef4444", bevel=0.04)
    for sy in (-1.2, 1.25):
        k.cyl(0.35, 0.2, (0, sy, 0.35), "#111827", rot=(0, 90, 0), sides=20)


def sofa(k):
    k.box((6.2, 2.6, 1.1), (0, 0, 0.65), "#dc2626", bevel=0.2, rough=0.75)
    k.box((6.2, 0.7, 1.8), (0, -1.0, 2.0), "#b91c1c", bevel=0.2, rough=0.75)
    for sx in (-2.75, 2.75):
        k.box((0.75, 2.6, 1.85), (sx, 0, 1.15), "#b91c1c", bevel=0.18, rough=0.75)
    for x in (-1.6, 1.6):
        k.box((1.1, 0.55, 0.9), (x, -0.35, 1.65), "#facc15", rot=(-12, 0, 0), bevel=0.18, rough=0.8)


def dog(k):
    import os, sys
    rdir = os.path.dirname(os.path.abspath(__file__))
    if rdir not in sys.path:
        sys.path.insert(0, rdir)
    import creatures
    creatures.dog(k)


def cat(k):
    k.box((1.0, 2.1, 0.9), (0, 0, 1.2), "#f97316", bevel=0.25)
    k.box((0.95, 0.9, 0.85), (0, 1.2, 1.9), "#fb923c", bevel=0.28)
    for sx in (-1, 1):
        k.cyl(0.18, 0.36, (sx * 0.32, 1.2, 2.45), "#f97316", r2=0.02, sides=3)
        k.sphere(0.11, (sx * 0.24, 1.64, 2.02), "#22c55e", emit=0.35)
        for y in (-0.7, 0.7):
            k.box((0.28, 0.28, 0.8), (sx * 0.3, y, 0.4), "#f97316", bevel=0.08)
    k.box((0.18, 1.1, 0.18), (0, -1.35, 1.9), "#f97316", rot=(-55, 0, 0), bevel=0.06)


def cow(k):
    k.box((2.4, 4.6, 2.0), (0, 0, 2.2), "#f8fafc", bevel=0.35, rough=0.7)
    for (x, y, z) in ((-0.8, 0.6, 2.7), (0.9, -0.9, 2.5), (0.2, 0.1, 3.22)):
        k.box((0.95, 1.1, 0.22), (x, y, z), "#1f2937", bevel=0.05)
    k.box((1.5, 1.5, 1.4), (0, 2.8, 2.8), "#f8fafc", bevel=0.28)
    k.box((1.2, 0.7, 0.65), (0, 3.65, 2.5), "#f9a8d4", bevel=0.18)
    for sx in (-1, 1):
        k.cyl(0.1, 0.5, (sx * 0.65, 2.7, 3.7), "#fef3c7", r2=0.03, rot=(0, sx * 25, 0))
        for y in (-1.6, 1.6):
            k.box((0.55, 0.55, 1.4), (sx * 0.75, y, 0.7), "#1f2937", bevel=0.1)


def goat(k):
    k.box((1.5, 3.0, 1.5), (0, 0, 1.75), "#f1f5f9", bevel=0.28, rough=0.75)
    k.box((1.05, 1.25, 1.05), (0, 1.9, 2.45), "#e2e8f0", bevel=0.24)
    k.box((0.25, 0.35, 0.55), (0, 2.35, 1.75), "#cbd5e1", rot=(20, 0, 0), bevel=0.08)
    for sx in (-1, 1):
        k.cyl(0.11, 0.75, (sx * 0.32, 1.55, 3.2), "#78350f", r2=0.03, rot=(-25, sx * 15, 0))
        for y in (-1.0, 1.0):
            k.box((0.36, 0.36, 1.05), (sx * 0.45, y, 0.55), "#e2e8f0", bevel=0.08)


def duck(k):
    k.sphere(0.65, (0, 0, 0.75), "#fef08a", scale=(0.95, 1.35, 0.85), rough=0.45)
    k.sphere(0.42, (0, 0.7, 1.35), "#facc15", rough=0.45)
    k.box((0.46, 0.48, 0.16), (0, 1.18, 1.26), "#f97316", bevel=0.06)
    for sx in (-0.25, 0.25):
        k.sphere(0.08, (sx, 1.02, 1.48), "#111827")
        k.box((0.36, 0.5, 0.08), (sx * 1.1, 0.1, 0.05), "#f97316", bevel=0.02)


def dragon(k):
    k.box((2.6, 5.2, 2.2), (0, 0, 2.3), "#16a34a", bevel=0.35, rough=0.4)
    k.box((1.9, 2.2, 1.7), (0, 3.3, 4.2), "#15803d", bevel=0.3)
    for sx in (-1, 1):
        k.box((3.2, 2.0, 0.14), (sx * 2.4, -0.2, 3.4), "#22c55e", rot=(0, sx * -22, 0), bevel=0.04)
        k.sphere(0.24, (sx * 0.6, 4.35, 4.45), "#facc15", emit=1.6)
        k.cyl(0.18, 1.0, (sx * 0.55, 2.7, 5.4), "#facc15", r2=0.02, rot=(-30, 0, 0))
    k.box((0.5, 1.8, 0.6), (0, 5.2, 3.85), "#fb923c", rot=(8, 0, 0), emit=2.4, bevel=0.15)


def whale(k):
    k.sphere(3.0, (0, 0, 2.0), "#1d4ed8", scale=(1.0, 1.85, 0.7), rough=0.22)
    k.sphere(2.5, (0, 0.2, 1.35), "#dbeafe", scale=(0.95, 1.65, 0.45), rough=0.3)
    k.box((4.4, 1.6, 0.25), (0, -5.6, 2.2), "#1e40af", bevel=0.1)
    k.box((1.6, 0.9, 0.25), (0, 2.2, 4.2), "#93c5fd", emit=0.8)


def robot(k):
    k.box((2.0, 1.3, 2.2), (0, 0, 3.0), "#64748b", bevel=0.15, rough=0.25, metal=0.85)
    k.box((1.6, 1.4, 1.4), (0, 0, 4.9), "#94a3b8", bevel=0.18, rough=0.2, metal=0.9)
    k.box((1.2, 0.12, 0.36), (0, 0.72, 4.95), "#38bdf8", emit=2.2, bevel=0.02)
    k.cyl(0.05, 0.7, (0, 0, 5.95), "#94a3b8", metal=0.9)
    k.sphere(0.14, (0, 0, 6.32), "#ef4444", emit=2.0)
    for sx in (-1, 1):
        k.box((0.55, 0.55, 1.8), (sx * 1.4, 0, 3.0), "#475569", metal=0.8)
        k.box((0.6, 0.7, 1.8), (sx * 0.55, 0, 0.9), "#475569", metal=0.8)


def ghost(k):
    k.cyl(0.95, 3.2, (0, 0, 2.0), "#f8fafc", r2=0.85, sides=24, rough=0.2, emit=0.95)
    k.sphere(0.95, (0, 0, 3.55), "#f8fafc", rough=0.2, emit=0.95)
    for sx in (-0.34, 0.34):
        k.sphere(0.18, (sx, 0.88, 3.65), "#111827")
    k.sphere(0.22, (0, 0.9, 3.2), "#111827", scale=(1.0, 0.5, 1.4))


def scarecrow(k):
    k.cyl(0.14, 5.0, (0, 0, 2.5), "#78350f", rough=0.8)
    k.cyl(0.12, 3.0, (0, 0, 3.5), "#78350f", rot=(0, 90, 0), rough=0.8)
    k.box((1.3, 0.75, 1.8), (0, 0, 3.1), "#dc2626", bevel=0.1, rough=0.75)
    k.sphere(0.58, (0, 0, 4.45), "#facc15", rough=0.8)
    k.cyl(0.75, 0.1, (0, 0, 4.9), "#78350f", rough=0.8)
    k.cyl(0.45, 0.55, (0, 0, 5.2), "#78350f", r2=0.2, rough=0.8)


def chicken(k):
    k.sphere(0.65, (0, 0, 0.95), "#f8fafc", scale=(0.95, 1.25, 0.95), rough=0.6)
    k.sphere(0.38, (0, 0.55, 1.65), "#f8fafc", rough=0.6)
    k.box((0.22, 0.32, 0.16), (0, 0.92, 1.62), "#f97316", bevel=0.04)
    k.box((0.12, 0.38, 0.25), (0, 0.55, 2.08), "#ef4444", bevel=0.04)


def elephant(k):
    k.box((3.6, 5.2, 3.2), (0, 0, 3.2), "#94a3b8", bevel=0.45, rough=0.75)
    k.box((2.4, 2.2, 2.2), (0, 3.0, 3.8), "#94a3b8", bevel=0.4, rough=0.75)
    k.cyl(0.42, 2.6, (0, 4.4, 2.8), "#94a3b8", rot=(15, 0, 0), r2=0.25)
    for sx in (-1, 1):
        k.box((0.22, 1.8, 2.4), (sx * 1.35, 2.4, 3.9), "#cbd5e1", rot=(0, 0, sx * -20), bevel=0.1)
        k.cyl(0.14, 1.3, (sx * 0.65, 4.45, 3.2), "#fefce8", rot=(65, 0, 0), r2=0.03)
        for y in (-1.7, 1.7):
            k.cyl(0.55, 1.8, (sx * 1.15, y, 0.9), "#64748b", sides=16)


BUILDERS = {name: fn for name, fn in globals().items() if callable(fn) and name in (
    "controller mug knife soda toothbrush ticket remote remote_floor cookie pizza_slice homework homework_desk lamp "
    "lamp_broken mud cookie_jar plates_broken plate_stack tray pizza_box nest night_light console skateboard bike "
    "swing_set bleachers stairs marker pool_noodle oven_mitt mailbag microphone soccer_ball cereal_bowl wedding_arch "
    "rocking_chair shelf_photo sandbox slide jungle_gym exam_bed medical_cabinet maze_door maze_slab door_leaf "
    "statue_broken puddle fallen_slab map_paper map_stack map_pile pizza_box_open finish_ribbon "
    "gold_coin balloon lantern umbrella trophy magic_book samosa laddu teapot kite alarm_clock dragon_egg "
    "bucket mirror piggy_bank shoe bag key crown glasses hat pillow candle ice_cream mango banana roti torch "
    "letter bottle soap pencil cup whistle broom cake fridge bell car boat well ladder suitcase gift_box fan "
    "radio drum scale pot scooter sofa dog cat cow goat duck dragon whale robot ghost scarecrow chicken elephant").split()}


def build(name, parent=None):
    k = Kit("prop_" + name)
    BUILDERS[name](k)
    if parent is not None:
        k.root.parent = parent
    return k.root
