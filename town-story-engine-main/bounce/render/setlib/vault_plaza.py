"""vault_plaza: glowing subterranean concourse with red carpet, cyan energy cores, crates, and giant steel DO NOT OPEN gate."""
import math
import sets as S
import sets_school as K
from sets import Batch, mat, emit_mat, _noise_mat, plane
from sets_school import checker_mat


def build(rng, lk):
    tile = checker_mat("vp_tile", "#1e293b", "#334155", 3.0, rough=0.38)
    plane("vp_tile", -900, -900, 900, 900, 0.0, tile)
    carpet = _noise_mat("vp_carpet", "#dc2626", "#991b1b", scale=12.0, rough=0.82, bump=0.15)
    steel = mat("vp_steel", "#475569", 0.35)
    dark = mat("vp_dark", "#0f172a", 0.5)
    trim = mat("vp_trim", "#94a3b8", 0.35)
    warn_y = mat("vp_warn_y", "#facc15", 0.45)
    crate = mat("vp_crate", "#b45309", 0.72)
    cyan = emit_mat("vp_cyan", "#22d3ee", 2.8)
    warm = emit_mat("vp_warm", "#fde047", 2.2)
    red_g = emit_mat("vp_red_g", "#ef4444", 2.6)

    G = Batch("vp_floor")
    G.box((0, -5, 0.03), (9.5, 36, 0.06), carpet)
    G.box((-4.9, -5, 0.04), (0.5, 36, 0.08), warn_y)
    G.box((4.9, -5, 0.04), (0.5, 36, 0.08), warn_y)
    G.build()

    B = Batch("vp_hall")
    # Giant industrial back wall (-24) + steel Vault Door + Console
    B.box((0, -26, 14), (72, 4, 28), steel)
    B.box((0, -23.6, 9.0), (16.5, 1.2, 18.0), dark)
    B.box((0, -22.9, 9.0), (13.0, 0.8, 15.0), trim)
    # Recessed cyan vault border strips (instead of center clutter)
    B.box((-7.2, -22.6, 9.0), (0.6, 0.6, 15.4), cyan)
    B.box((7.2, -22.6, 9.0), (0.6, 0.6, 15.4), cyan)
    B.box((0, -22.6, 16.8), (15.0, 0.6, 0.6), cyan)
    # Crimson wheel lock on vault door
    B.box((0, -22.2, 8.8), (4.5, 0.7, 0.9), red_g)
    B.box((0, -22.2, 8.8), (0.9, 0.7, 4.5), red_g)
    # Yellow-black hazard banner overhead
    B.box((0, -23.0, 19.6), (22.0, 0.8, 3.2), warn_y)
    B.box((0, -22.8, 19.6), (20.2, 0.9, 2.4), dark)

    # Full enclosed industrial ceiling at z=27.5 (prevents open blue sky above back walls)
    B.box((0, -4, 27.8), (54, 58, 2.0), dark)
    B.box((0, 26, 14), (54, 4, 28), steel)
    for cy in (-18, -8, 2, 12, 20):
        B.box((0, cy, 26.2), (46, 1.4, 1.4), steel)
        B.box((0, cy, 25.3), (18, 0.6, 0.4), cyan)
        B.box((-11, cy, 25.3), (3.2, 1.0, 0.5), warm)
        B.box((11, cy, 25.3), (3.2, 1.0, 0.5), warm)
    # Overhead red alarm sirens
    for sx in (-8.5, 8.5):
        B.box((sx, -20.5, 22.8), (1.8, 1.8, 1.8), red_g)

    # Two-tier Upper Catwalk Balconies, Glow Pillars & Guard Railings (cinematic multi-floor depth)
    for side in (-1, 1):
        B.box((side * 24, -4, 14), (4, 56, 28), steel)
        B.box((side * 21.2, -4, 10.5), (2.4, 48, 0.8), trim)
        B.box((side * 20.1, -4, 12.1), (0.25, 48, 0.25), warn_y)
        B.box((side * 21.2, -4, 18.2), (2.4, 48, 0.8), trim)
        B.box((side * 20.1, -4, 19.8), (0.25, 48, 0.25), cyan)
        for py in (-18, -6, 6, 16):
            B.box((side * 19.5, py, 9), (2.2, 2.2, 18), dark)
            B.box((side * 19.2, py, 9), (1.0, 1.0, 15), cyan)
            B.box((side * 14.0, py, 19.5), (4.0, 3.0, 0.6), warm)
            B.box((side * 21.0, py, 12.5), (1.4, 1.6, 3.2), dark)
            B.box((side * 20.8, py, 20.2), (1.4, 1.6, 3.2), cyan)

    # Stacked Cargo Crates & Pipes along side edges (clear of central action lane)
    for cx, cy, ch in ((-15, -14, 3.2), (-16, -10, 2.4), (15, -14, 3.6), (14, -10, 2.2), (-16, 4, 2.6), (16, 4, 2.6)):
        B.box((cx, cy, ch / 2), (3.2, 3.2, ch), crate)
    B.build()

    K.text("DO NOT OPEN!", (0, -22.1, 19.6), 1.65, "#facc15")
    K.text("SECTOR 60", (-14, -22.8, 12.5), 1.2, "#22d3ee")
    K.text("FLOOR 100", (14, -22.8, 12.5), 1.2, "#22d3ee")
