"""ocean_island: vivid coastal island plaza surrounded by turquoise sea, foamy waves, wooden pier, and boats."""
import math
import bpy
import sets as S
import sets_school as K
from sets import Batch, mat, emit_mat, _noise_mat, plane, occluder


def build(rng, lk):
    sea = _noise_mat("ocean_sea", "#0ea5e9", "#0284c7", scale=14.0, rough=0.14, bump=0.28, detail=5)
    plane("ocean_sea", -900, -900, 900, 900, -0.55, sea)

    cobble = _noise_mat("island_cobble", "#f4c862", "#d9a038", scale=14.0, rough=0.65, bump=0.25, detail=4)
    turf = _noise_mat("island_grass", "#4ade80", "#22c55e", scale=12.0, rough=0.75, bump=0.2, detail=4)
    foam = mat("ocean_foam", "#e0f2fe", 0.35)
    crest = mat("ocean_crest", "#7dd3fc", 0.25)
    wood = mat("dock_wood", "#8b5a2b", 0.72)
    roof_r = mat("cot_roof_r", "#ef4444", 0.5)
    roof_b = mat("cot_roof_b", "#2563eb", 0.5)
    wall_c = mat("cot_wall", "#fffbeb", 0.6)
    wall_p = mat("cot_pastel", "#dbeafe", 0.6)
    trim = mat("isl_trim", "#ffffff", 0.45)
    glow = emit_mat("isl_lamp", "#fde047", 2.4)
    tower_r = mat("lhouse_r", "#dc2626", 0.55)
    stripe_y = mat("stall_y", "#facc15", 0.5)

    G = Batch("island_ground")
    # Compact harbor island ending cleanly at y=-11 and x=+18 so blue sea, waves & dock fill camera views!
    G.box((-3, 2, -0.25), (42, 26, 0.55), cobble)
    G.box((-16, -2, -0.22), (16, 16, 0.50), turf)
    # Shoreline white foam border + rolling blue/white ocean waves visible behind harbor
    G.box((-3, -11.4, -0.45), (44, 1.4, 0.14), foam)
    G.box((18.4, 2, -0.45), (1.4, 26, 0.14), foam)
    for wy, wx, ww in ((-17, 6, 14), (-22, -4, 18), (-26, 18, 22), (-14, 28, 16), (-32, 0, 26), (-38, -22, 24)):
        G.box((wx, wy, -0.42), (ww, 1.6, 0.22), crest)
        G.box((wx + 1.2, wy + 0.5, -0.30), (ww * 0.72, 0.65, 0.14), foam)
    # Wooden harbor dock jutting right out over the sea at y=-15..-9 (directly behind actors!)
    G.box((8, -14.5, -0.05), (22, 7.5, 0.35), wood)
    G.box((22, -7.0, -0.05), (12, 6.5, 0.35), wood)
    for px in range(-2, 20, 5):
        G.box((px, -11.0, -0.7), (0.7, 0.7, 1.8), wood)
        G.box((px, -18.0, -0.7), (0.7, 0.7, 1.8), wood)
    G.build(shadows=False)

    B = Batch("island_town")
    # Coastal Lighthouse on far-left headland (-24, -18) so open water fills center & right horizon
    for lvl, col in enumerate((wall_c, tower_r, wall_c, tower_r, wall_c)):
        w = 6.8 - lvl * 0.42
        B.box((-24, -18, 2.0 + lvl * 4.0), (w, w, 4.0), col)
    B.box((-24, -18, 21.5), (4.2, 4.2, 2.4), glow)
    B.box((-24, -18, 23.2), (5.6, 5.6, 1.1), tower_r)

    # Seaside Cottages flanking LEFT & FAR-LEFT only (never blocking sea view behind harbor!)
    houses = [
        (-13, -15, 9.5, 8, 7.5, wall_c, roof_r),
        (-25, 0, 9.5, 10, 8.0, wall_p, roof_b),
    ]
    for hx, hy, hw, hd, hh, wc, rc in houses:
        B.box((hx, hy, hh / 2), (hw, hd, hh), wc)
        B.box((hx, hy, hh + 0.9), (hw + 1.0, hd + 1.0, 1.8), rc)
        B.box((hx, hy + hd / 2 + 0.1, hh * 0.45), (2.2, 0.15, 2.8), wood)
        B.box((hx - hw * 0.28, hy + hd / 2 + 0.1, hh * 0.62), (2.0, 0.12, 1.8), glow)
        B.box((hx + hw * 0.28, hy + hd / 2 + 0.1, hh * 0.62), (2.0, 0.12, 1.8), glow)

    # Harbor Shop Stall on left-mid plaza (-5, -13.5) with colorful stripes
    B.box((-5, -13.5, 2.8), (8.5, 4.0, 5.6), wood)
    B.box((-5, -12.2, 6.1), (9.5, 5.2, 1.0), stripe_y)
    B.box((-5, -11.9, 7.0), (8.0, 0.4, 1.6), roof_b)

    # Moored Harbor Boats & Sailboats right beside the dock + open sea!
    dock_boats = [
        (5, -22, 1.0, roof_r),
        (18, -20, 1.15, stripe_y),
        (29, -11, 1.0, roof_b),
        (-6, -28, 1.1, trim),
        (32, -26, 1.2, roof_r),
        (-28, -32, 1.15, stripe_y),
    ]
    for bx, by, sc, sail_c in dock_boats:
        B.box((bx, by, -0.1), (7.6 * sc, 3.4 * sc, 1.5 * sc), wood)
        B.box((bx, by, 3.6 * sc), (0.42 * sc, 0.42 * sc, 6.8 * sc), wood)
        B.box((bx + 1.4 * sc, by, 4.5 * sc), (3.4 * sc, 0.25, 4.3 * sc), sail_c)

    # Beach Umbrellas & Market Crates on left/far plaza edges
    for ux, uy, uc in ((-11.5, -7.5, roof_r), (-16.5, 6.0, roof_b)):
        B.box((ux, uy, 2.4), (0.3, 0.3, 4.8), trim)
        B.box((ux, uy, 4.9), (4.0, 4.0, 0.5), uc)
    for cx, cy in ((-8.5, -9.5), (-11.0, -9.5)):
        B.box((cx, cy, 0.7), (1.5, 1.5, 1.4), wood)
    B.build()

    # Tropical Palms & Harbor Lampposts wrapped individually in occluder() so they never block close shots
    palm_trunk = mat("palm_trunk", "#92400e", 0.78)
    palm_leaf = mat("palm_leaf", "#16a34a", 0.62)
    palm_leaf_b = mat("palm_leaf_b", "#22c55e", 0.60)
    coconut = mat("palm_coco", "#451a03", 0.7)
    for idx_p, (px, py, ph) in enumerate(((-15, -9, 9.6), (-19, 8, 9.0), (14, -7, 9.8))):
        PB = Batch(f"palm_{idx_p}")
        for seg in range(5):
            lean = seg * 0.24 * (1 if px > 0 else -1)
            PB.box((px + lean, py, 1.0 + seg * (ph / 5.0)), (1.0 - seg * 0.08, 1.0 - seg * 0.08, ph / 5.0 + 0.2), palm_trunk)
        top_x = px + 4 * 0.24 * (1 if px > 0 else -1)
        top_z = ph + 0.4
        PB.box((top_x, py, top_z), (6.4, 1.8, 0.8), palm_leaf)
        PB.box((top_x, py, top_z + 0.25), (1.8, 6.4, 0.8), palm_leaf_b)
        PB.box((top_x, py, top_z + 0.9), (3.8, 3.8, 0.85), palm_leaf_b)
        PB.box((top_x - 0.6, py + 0.5, top_z - 0.6), (0.7, 0.7, 0.7), coconut)
        occluder(PB.build())

    pole_m = mat("pole", "#1e293b", 0.5)
    for idx_l, (lx, ly) in enumerate(((-12, -4), (15, -4))):
        LB = Batch(f"isl_lamp_{idx_l}")
        LB.box((lx, ly, 4.0), (0.45, 0.45, 8.0), pole_m)
        LB.box((lx, ly, 8.3), (1.3, 1.3, 1.2), glow)
        occluder(LB.build())

    K.text("HARBOR", (-5, -9.4, 7.0), 1.25, "#111827")
    K.sea_backdrop = True
