"""sunny_town: colorful Roblox-style town square with paved crossroads, crosswalks, 6 two-story shops,
City Hall tower, central fountain, sticky-mud hazard zone, lampposts, traffic signals, benches,
hydrants, trash bins, planters, summer trees, and skyline — great for both ground acting and high aerials.
"""
import math
import bpy
import sets as S
import sets_school as K
from sets import Batch, mat, emit_mat, _noise_mat, plane, occluder


def build(rng, lk):
    grass = _noise_mat("st_grass", "#4ade80", "#16a34a", scale=18.0, rough=0.78, bump=0.25, detail=5)
    plane("st_grass", -1200, -1200, 1200, 1200, -0.05, grass)

    asphalt = _noise_mat("st_road", "#334155", "#1e293b", scale=14.0, rough=0.75, bump=0.2, detail=4)
    sidewalk = _noise_mat("st_walk", "#e2e8f0", "#cbd5e1", scale=10.0, rough=0.65, bump=0.15, detail=4)
    plaza = _noise_mat("st_plaza", "#f1f5f9", "#d6dee8", scale=9.0, rough=0.6, bump=0.18, detail=4)
    stripe_w = mat("st_white", "#f8fafc", 0.5)
    stripe_y = mat("st_yellow", "#facc15", 0.45)
    wood = mat("st_wood", "#8b5a2b", 0.72)
    metal = mat("st_metal", "#475569", 0.35)
    red = mat("st_red", "#ef4444", 0.5)
    blue = mat("st_blue", "#2563eb", 0.55)
    teal = mat("st_teal", "#0d9488", 0.55)
    orange = mat("st_orange", "#f97316", 0.55)
    purple = mat("st_purple", "#7c3aed", 0.55)
    cream = mat("st_cream", "#fffbeb", 0.6)
    pink = mat("st_pink", "#ec4899", 0.55)
    water = mat("st_water", "#38bdf8", 0.2)
    mud_m = _noise_mat("st_mud", "#451a03", "#78350f", scale=7.0, rough=0.35, bump=0.35, detail=5)
    win_glow = emit_mat("st_win", "#bae6fd", 0.9)
    lamp_glow = emit_mat("st_lamp", "#fef08a", 2.6)
    sig_r = emit_mat("st_sig_r", "#ef4444", 3.0)
    sig_g = emit_mat("st_sig_g", "#22c55e", 2.5)

    G = Batch("st_ground")
    # Paved avenues (+x/-x and +y/-y) extending to horizon and crisp sidewalks surrounding central plaza
    G.box((0, 0, -0.02), (520, 26, 0.06), asphalt)
    G.box((0, 0, -0.02), (26, 520, 0.06), asphalt)
    G.box((0, 0, 0.03), (58, 42, 0.08), plaza)
    for sx, sy in ((-46, -28), (46, -28), (-46, 28), (46, 28)):
        G.box((sx, sy, 0.04), (56, 32, 0.12), sidewalk)
    # Bold zebra crosswalks at all 4 plaza approaches
    for cx in range(-10, 12, 4):
        G.box((cx, -24, 0.06), (1.8, 5.5, 0.04), stripe_w)
        G.box((cx, 24, 0.06), (1.8, 5.5, 0.04), stripe_w)
    for cy in range(-10, 12, 4):
        G.box((-33, cy, 0.06), (5.5, 1.8, 0.04), stripe_w)
        G.box((33, cy, 0.06), (5.5, 1.8, 0.04), stripe_w)
    # Double yellow road dividers down avenues
    for dx in (-75, -52, 52, 75):
        G.box((dx, 0.4, 0.05), (18, 0.35, 0.03), stripe_y)
        G.box((dx, -0.4, 0.05), (18, 0.35, 0.03), stripe_y)
    # Sticky-Mud Hazard Zone on East Plaza (x=14, y=-6) with yellow curb ring
    G.box((14, -6, 0.07), (9.5, 7.5, 0.05), stripe_y)
    G.box((14, -6, 0.10), (8.2, 6.2, 0.05), mud_m)
    G.build(shadows=False)

    B = Batch("st_buildings")
    # 1. City Hall Clock Tower (north backdrop, -0, -34)
    B.box((0, -36, 9.0), (24, 14, 18), cream)
    B.box((0, -36, 18.8), (26, 16, 1.8), blue)
    B.box((0, -36, 24.5), (9.5, 9.5, 11.0), cream)
    B.box((0, -36, 31.0), (11.0, 11.0, 2.2), red)
    B.box((0, -31.1, 25.0), (4.6, 0.4, 4.6), stripe_w)
    B.box((0, -28.8, 5.5), (6.5, 0.6, 11.0), metal)
    B.box((0, -28.6, 12.6), (16.0, 0.5, 2.6), stripe_y)

    # 2. Colorful 2-story Shops lining all plaza sides (great ground framing + aerial color!)
    shops = [
        (-28, -32, 16, 13, 14, cream, red, "PIZZA"),
        (28, -32, 16, 13, 13, cream, teal, "TOYS"),
        (-46, -18, 14, 15, 15, cream, orange, "BAKERY"),
        (46, -18, 14, 15, 16, cream, purple, "JUICE"),
        (-36, 30, 18, 13, 14, cream, blue, None),
        (36, 30, 18, 13, 15, cream, pink, None),
        (-56, 18, 14, 14, 12, cream, teal, None),
        (56, 18, 14, 14, 13, cream, orange, None),
    ]
    for sx, sy, sw, sd, sh, wc, ac, _ in shops:
        B.box((sx, sy, sh / 2), (sw, sd, sh), wc)
        B.box((sx, sy, sh + 1.0), (sw + 1.4, sd + 1.4, 2.0), ac)
        # Awning + storefront windows + upper floor windows
        face_y = sy + (sd / 2 + 0.15 if sy < 0 else -(sd / 2 + 0.15))
        B.box((sx, face_y, 5.2), (sw * 0.86, 2.4, 0.9), ac)
        B.box((sx - sw * 0.25, face_y, 2.8), (sw * 0.3, 0.2, 3.2), win_glow)
        B.box((sx + sw * 0.25, face_y, 2.8), (sw * 0.3, 0.2, 3.2), win_glow)
        B.box((sx - sw * 0.25, face_y, sh * 0.72), (sw * 0.24, 0.2, 2.6), win_glow)
        B.box((sx + sw * 0.25, face_y, sh * 0.72), (sw * 0.24, 0.2, 2.6), win_glow)
        if _:
            B.box((sx, face_y + (0.2 if sy < 0 else -0.2), 7.2), (sw * 0.65, 0.4, 2.1), stripe_y)

    # Central Snail Statue Fountain (left-back of action stage (-15, -14))
    B.box((-15, -14, 0.6), (8.0, 8.0, 1.2), sidewalk)
    B.box((-15, -14, 1.3), (6.4, 6.4, 0.4), water)
    B.box((-15, -14, 2.8), (2.2, 2.2, 3.0), metal)
    B.box((-15, -14, 4.9), (2.8, 2.8, 1.8), stripe_y)

    # 14+ Street Furniture Props: Streetlamps, Benches, Hydrants, Traffic Lights, Cones, Mailbox, Planters
    B.build()

    # Street Furniture wrapped individually in occluder() so poles/trees never slice foreground camera angles
    for idx_l, (lx, ly) in enumerate(((-20, -19), (20, -19), (-20, 19), (20, 19), (-36, -6), (36, 6))):
        LB = Batch(f"st_lamp_{idx_l}")
        LB.box((lx, ly, 4.8), (0.45, 0.45, 9.6), metal)
        LB.box((lx, ly, 9.9), (1.3, 1.3, 0.8), lamp_glow)
        occluder(LB.build())
    for idx_b, (bx, by) in enumerate(((-22, -13), (22, -13), (-24, 13), (24, 13))):
        BB = Batch(f"st_bench_{idx_b}")
        BB.box((bx, by, 1.0), (4.6, 1.6, 0.4), wood)
        BB.box((bx, by - 0.6, 1.8), (4.6, 0.35, 1.4), wood)
        BB.box((bx - 1.8, by, 0.5), (0.4, 1.4, 1.0), metal)
        BB.box((bx + 1.8, by, 0.5), (0.4, 1.4, 1.0), metal)
        occluder(BB.build())
    # Red fire hydrants + Blue mailbox + Trash bins + Hazard cones around mud pit
    for hx, hy in ((-18, -8), (18, 10)):
        HB = Batch("st_hyd")
        HB.box((hx, hy, 1.1), (0.9, 0.9, 2.2), red)
        HB.box((hx, hy, 2.3), (1.2, 0.6, 0.5), red)
        occluder(HB.build())
    MB = Batch("st_mail")
    MB.box((-19, 8, 1.7), (1.5, 1.2, 3.4), blue)
    occluder(MB.build())
    for idx_s, (sx, sy) in enumerate(((-14, -22), (14, 22))):
        SB = Batch(f"st_sig_{idx_s}")
        SB.box((sx, sy, 5.5), (0.5, 0.5, 11.0), metal)
        SB.box((sx + (2.5 if sx < 0 else -2.5), sy, 10.2), (5.0, 0.4, 0.4), metal)
        SB.box((sx + (3.6 if sx < 0 else -3.6), sy, 9.6), (1.2, 0.8, 2.8), metal)
        SB.box((sx + (3.6 if sx < 0 else -3.6), sy + 0.45, 10.3), (0.6, 0.15, 0.6), sig_r)
        SB.box((sx + (3.6 if sx < 0 else -3.6), sy + 0.45, 9.1), (0.6, 0.15, 0.6), sig_g)
        occluder(SB.build())

    OUT = Batch("st_outer")
    for tx, ty in ((-10, -20), (10, -20)):
        OUT.box((tx, ty, 1.3), (1.2, 1.2, 2.6), teal)
    for cx, cy in ((9.2, -9.6), (18.8, -9.6), (9.2, -2.4), (18.8, -2.4)):
        OUT.cone((cx, cy, 0.08), 0.75, 0.15, 1.7, orange, sides=8)

    # Lush summer trees + colorful outer neighborhood blocks so aerial shots fill edge-to-edge!
    outer_colors = (red, blue, teal, orange, purple, pink)
    outer_houses = [
        (-78, -28), (-78, 28), (78, -28), (78, 28),
        (-28, -74), (28, -74), (-28, 74), (28, 74),
        (-78, -68), (78, -68), (-78, 68), (78, 68),
        (-118, -28), (118, -28), (-118, 28), (118, 28),
    ]
    for idx_h, (hx, hy) in enumerate(outer_houses):
        rc = outer_colors[idx_h % len(outer_colors)]
        OUT.box((hx, hy, 6.0), (16, 14, 12), cream)
        OUT.box((hx, hy, 13.0), (17.5, 15.5, 2.2), rc)
        OUT.box((hx, hy + (7.2 if hy < 0 else -7.2), 6.5), (10, 0.3, 4.0), win_glow)

    leaf_a = mat("st_leaf_a", "#22c55e", 0.65)
    leaf_b = mat("st_leaf_b", "#16a34a", 0.68)
    for tx, ty in ((-26, -6), (26, 4), (-26, 10), (26, -16), (-42, -2), (42, -2), (-42, 20), (42, -20),
                   (-10, 34), (10, 34), (-56, -42), (56, -42), (-56, 42), (56, 42), (-96, -18), (96, 18)):
        sc = rng.uniform(0.95, 1.35)
        OUT.box((tx, ty, 2.6 * sc), (1.3 * sc, 1.3 * sc, 5.2 * sc), wood)
        OUT.box((tx, ty, 6.2 * sc), (5.2 * sc, 5.2 * sc, 4.0 * sc), leaf_a)
        OUT.box((tx, ty, 8.8 * sc), (3.5 * sc, 3.5 * sc, 2.2 * sc), leaf_b)
    OUT.build()

    # Signpost at mud corner (back-right, away from center crosswalk paths!)
    SIGN = Batch("st_sign")
    SIGN.box((14, -10.5, 2.0), (0.3, 0.3, 4.0), metal)
    SIGN.box((14, -10.5, 4.2), (8.2, 0.35, 1.8), stripe_y)
    occluder(SIGN.build())

    K.text("CITY HALL", (0, -28.2, 12.6), 1.6, "#111827")
    K.text("PIZZA", (-28, -25.1, 7.2), 1.4, "#111827")
    K.text("TOYS", (28, -25.1, 7.2), 1.4, "#111827")
    K.text("NO RUNNING!", (14, -10.3, 4.2), 0.95, "#dc2626")
