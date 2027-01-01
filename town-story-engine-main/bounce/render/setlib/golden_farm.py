"""golden_farm: giant 40-stud golden haystack mountain behind bustling town square (Hay Shop, Tool Shop, Barn)."""
import math
import sets as S
import sets_school as K
from sets import Batch, mat, emit_mat, _noise_mat, plane


def build(rng, lk):
    grass = _noise_mat("gf_grass", "#4ade80", "#16a34a", scale=15.0, rough=0.75, bump=0.25, detail=5)
    plane("gf_grass", -900, -900, 900, 900, 0.0, grass)
    cobble = _noise_mat("gf_cobble", "#e2e8f0", "#94a3b8", scale=12.0, rough=0.65, bump=0.2, detail=4)
    hay = _noise_mat("gf_hay", "#facc15", "#ca8a04", scale=8.0, rough=0.85, bump=0.45, detail=5)
    barn_r = mat("gf_barn", "#dc2626", 0.65)
    wood = mat("gf_wood", "#78350f", 0.72)
    white = mat("gf_white", "#ffffff", 0.5)
    gold = emit_mat("gf_gold", "#fde047", 1.8)
    blue = mat("gf_blue", "#1d4ed8", 0.55)

    G = Batch("gf_ground")
    G.box((0, -1, 0.04), (36, 26, 0.08), cobble)
    G.build()

    B = Batch("gf_world")
    # Towering stepped Golden Haystack Mountain in background (-34)
    for k in range(9):
        w = 42.0 - k * 4.2
        d = 28.0 - k * 2.8
        B.box((0, -36, 2.2 + k * 4.0), (w, d, 4.2), hay)

    # Tool Shop Stall (Left)
    B.box((-16, -15, 3.0), (9.0, 5.0, 6.0), wood)
    B.box((-16, -14.2, 6.6), (10.0, 6.5, 1.0), barn_r)
    B.box((-16, -14.0, 7.8), (8.6, 0.4, 1.8), gold)

    # Hay Bank Stall (Right)
    B.box((16, -15, 3.5), (9.5, 5.5, 7.0), white)
    B.box((16, -14.2, 7.6), (10.5, 6.5, 1.1), blue)
    B.box((16, -14.0, 8.8), (8.6, 0.4, 1.8), gold)

    # Big Red Barn (Far Right)
    B.box((32, -24, 7.0), (16, 14, 14), barn_r)
    B.box((32, -24, 15.2), (17, 15, 2.4), wood)
    B.box((32, -16.9, 5.0), (6.0, 0.3, 10.0), white)

    # Scattered small hay bales in square edges
    for hx, hy in ((-11, -10), (-8, -12), (9, -11), (12, -9)):
        B.box((hx, hy, 1.1), (2.6, 2.0, 2.2), hay)

    # White Farm Fence flanking foreground edges + Vibrant Summer Oak Trees (no winter snowy pines!)
    for fx in range(-28, 30, 5):
        if abs(fx) < 18:
            continue
        B.box((fx, -12, 1.2), (4.8, 0.3, 0.4), white)
        B.box((fx, -12, 0.6), (4.8, 0.3, 0.4), white)

    leaf_g = mat("gf_leaf", "#16a34a", 0.65)
    leaf_b = mat("gf_leaf_b", "#22c55e", 0.62)
    for i in range(18):
        ang = rng.uniform(0, 2 * math.pi)
        rad = rng.uniform(38, 85)
        px, py = math.cos(ang) * rad, math.sin(ang) * rad
        if py > -4 and abs(px) < 28:
            continue
        sc = rng.uniform(0.9, 1.4)
        B.box((px, py, 2.8 * sc), (1.4 * sc, 1.4 * sc, 5.6 * sc), wood)
        B.box((px, py, 6.6 * sc), (5.5 * sc, 5.5 * sc, 4.2 * sc), leaf_g)
        B.box((px, py, 9.2 * sc), (3.8 * sc, 3.8 * sc, 2.4 * sc), leaf_b)
    B.build()

    K.text("TOOL SHOP", (-16, -13.6, 7.8), 1.35, "#111827")
    K.text("HAY BANK", (16, -13.6, 8.8), 1.35, "#111827")
