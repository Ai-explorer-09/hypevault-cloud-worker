"""Background life: extras walking the set's lanes and idle groups chatting (core/setinfo.py lanes / spots).

    import crowd
    crowd.walkers(S, t0, t1, n=6, seed=1)                 # extras walk the set's lanes, both directions
    crowd.groups(S, t0, t1, n=3, seed=2)                  # idle extras at the set's spots: alive, look, gesture
    crowd.walkers(S, t0, t1, lanes=[(-40, -5, 40, -5)], gait="scurry")   # explicit lanes / gait (fire drill)

Times are scene-local seconds. Extras are named x0, x1 ... (never collide with story actors). They start spread
along the lane so some are in frame on the first frame, walk at their own pace, and keep walking past the end of
the segment (lanes are long). Main actors stay inside info["stage"]; lanes sit outside the acting line.
"""
import random

import setinfo
import walk as W
import act as A
import sit as SI

EXTRAS = [
    "ben", "zoe", "theo", "nora", "kai", "lily", "milo", "ivy", "dex", "pip",
    "skye", "tess", "remy", "fogg", "gary", "holly", "rosa", "teacher", "principal",
    "lunchlady", "pizza_guy", "doctor", "mom", "dad",
]
_count = {}


def _name(S):
    k = _count.get(id(S), 0)
    _count[id(S)] = k + 1
    return "x%d" % k


def _pick(rng, avatars, avoid):
    pool = [a for a in (avatars or EXTRAS) if a not in avoid] or EXTRAS
    return rng.choice(pool)


def _free_spot(x, y, taken, min_d=4.0):
    return all(((x - ox) ** 2 + (y - oy) ** 2) >= (min_d * min_d) for ox, oy in taken)


def _path_clear(cx, cy, ex, ey, taken, min_d=5.0):
    steps = max(4, int(math.hypot(ex - cx, ey - cy) / 2.2) + 1)
    for k in range(steps + 1):
        u = k / steps
        px, py = cx + (ex - cx) * u, cy + (ey - cy) * u
        if not _free_spot(px, py, taken, min_d=min_d):
            return False
    return True


def _add_path(cx, cy, ex, ey, taken):
    steps = max(4, int(math.hypot(ex - cx, ey - cy) / 2.2) + 1)
    for k in range(steps + 1):
        u = k / steps
        taken.append((cx + (ex - cx) * u, cy + (ey - cy) * u))


import math  # noqa: E402


def walkers(S, t0, t1, n=6, seed=1, lanes=None, avatars=None, gait="walk", avoid=("red", "mia"), speed=4.6,
            keep_out=None):
    """n extras on parallel non-crossing directional lanes with full swept-path collision checks so
    30+ crowd members never clip into each other or enter the cast stage."""
    info = setinfo.get(S.set)
    lanes = lanes or info["lanes"]
    if not lanes:
        return []
    rng = random.Random(seed)
    out = []
    dur = t1 - t0
    taken = getattr(S, "_crowd_taken", None)
    if taken is None:
        taken = [(a.value("root.x", t0), a.value("root.y", t0)) for a in S.actors]
        S._crowd_taken = taken

    for i in range(n):
        lane_idx = i % len(lanes)
        sub_band = i // max(1, len(lanes))
        x0, y0, x1, y1 = lanes[lane_idx]
        dx_l, dy_l = x1 - x0, y1 - y0
        L_l = max(1e-6, (dx_l * dx_l + dy_l * dy_l) ** 0.5)
        nx, ny = -dy_l / L_l, dx_l / L_l
        ring = (sub_band + 1) // 2
        offset = ring * 6.0 * (-1 if sub_band % 2 == 1 else 1)
        x0 += nx * offset
        y0 += ny * offset
        x1 += nx * offset
        y1 += ny * offset
        if sub_band % 2 == 1:
            x0, y0, x1, y1 = x1, y1, x0, y0

        L = max(8.0, speed * (dur + 1.0))
        dx, dy = x1 - x0, y1 - y0
        d_l = max(1e-6, (dx * dx + dy * dy) ** 0.5)
        ux, uy = dx / d_l, dy / d_l

        sx, sy, ex, ey = None, None, None, None
        for _ in range(90):
            u = rng.uniform(0.05, 0.92)
            cx, cy = x0 + dx * u, y0 + dy * u
            cex, cey = cx + ux * L, cy + uy * L
            if keep_out:
                hits_ko = False
                for ks in range(7):
                    ku = ks / 6.0
                    kx, ky = cx + (cex - cx) * ku, cy + (cey - cy) * ku
                    if (keep_out[0] - 4.5) <= kx <= (keep_out[2] + 4.5) and (keep_out[1] - 4.5) <= ky <= (keep_out[3] + 4.5):
                        hits_ko = True
                        break
                if hits_ko:
                    continue
            if _path_clear(cx, cy, cex, cey, taken, min_d=4.8):
                sx, sy, ex, ey = cx, cy, cex, cey
                break
        if sx is None:
            continue
        _add_path(sx, sy, ex, ey, taken)
        yaw = W._heading(sx, sy, ex, ey) if hasattr(W, "_heading") else 0.0
        a = S.actor(_name(S), avatar=_pick(rng, avatars, avoid), x=sx, y=sy, yaw=yaw)
        W.walk(a, t0 + rng.uniform(0.0, 0.15), ex, ey, scene=S, gait=gait, stop_at_end=False)
        if rng.random() < 0.5:
            a.face(t0, rng.choice(("happy", "neutral", "smug", "grin")))
        a.extra = True
        out.append(a)
    return out


def groups(S, t0, t1, n=3, seed=2, spots=None, avatars=None, avoid=("red", "mia")):
    """Idle extras placed strictly off road lanes and outside cast stage so nobody overlaps walkers."""
    info = setinfo.get(S.set)
    base_spots = list(spots or info["spots"])
    lanes = info.get("lanes") or []
    rng = random.Random(seed)
    rng.shuffle(base_spots)
    taken = getattr(S, "_crowd_taken", None)
    if taken is None:
        taken = [(a.value("root.x", t0), a.value("root.y", t0)) for a in S.actors]
        S._crowd_taken = taken

    def _near_lane(x, y):
        for lx0, ly0, lx1, ly1 in lanes:
            if abs(lx1 - lx0) > abs(ly1 - ly0):
                if min(lx0, lx1) - 3 <= x <= max(lx0, lx1) + 3 and abs(y - (ly0 + ly1) / 2) < 5.0:
                    return True
            else:
                if min(ly0, ly1) - 3 <= y <= max(ly0, ly1) + 3 and abs(x - (lx0 + lx1) / 2) < 5.0:
                    return True
        return False

    chosen = []
    for (x, y, yaw) in base_spots:
        if len(chosen) >= n:
            break
        if _free_spot(x, y, taken, min_d=4.8) and not _near_lane(x, y):
            chosen.append((x, y, yaw))
            taken.append((x, y))

    tries = 0
    while len(chosen) < n and tries < 360:
        tries += 1
        side = -1 if len(chosen) % 2 == 0 else 1
        gx = rng.uniform(-52.0, 52.0)
        gy = rng.uniform(-34.0, -21.0) if side < 0 else rng.uniform(21.0, 34.0)
        if abs(gx) < 20.0 and abs(gy) < 20.0:
            continue
        if _near_lane(gx, gy):
            continue
        if _free_spot(gx, gy, taken, min_d=5.2):
            gyaw = (0.0 if gy < 0 else 180.0) + rng.uniform(-35.0, 35.0)
            chosen.append((gx, gy, gyaw))
            taken.append((gx, gy))

    out = []
    for i, (x, y, yaw) in enumerate(chosen):
        a = S.actor(_name(S), avatar=_pick(rng, avatars, avoid), x=x, y=y, yaw=yaw)
        SI.hold(a, t0, t1, kind="alive")
        tt = t0 + rng.uniform(0.15, 0.7)
        while tt < t1 - 0.5:
            r = rng.random()
            if r < 0.30:
                A.look(a, tt, turn=rng.uniform(-42, 42), nod=rng.uniform(-8, 10))
            elif r < 0.50:
                A.nod(a, tt)
            elif r < 0.75:
                A.pose(a, tt, rng.choice(("shrug", "hips", "arms_crossed", "both_arms_up")))
            else:
                A.wave(a, tt, side="r" if i % 2 == 0 else "l")
            tt += rng.uniform(0.8, 1.5)
        a.face(t0, rng.choice(("happy", "neutral", "joy", "smug", "grin", "shock")))
        a.extra = True
        out.append(a)
    return out
