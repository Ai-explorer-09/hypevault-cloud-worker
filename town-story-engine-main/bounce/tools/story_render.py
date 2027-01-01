"""Render a segmented story clip end to end.

    python bounce/tools/story_render.py <clip_dir> [--res 540x960] [--samples 12] [--quality preview|final]
                                        [--segs 0,3,5] [--only-post]

<clip_dir>/story.py defines SEGMENTS and build(index); timings.json holds word times; audio/vo.wav the voice.
Steps: each segment -> run.py (frames in <clip>/segs/<i>/frames) -> joined into <clip>/frames (absolute numbering)
-> word captions (1-2 words, just below the middle) -> sfx.json from the segments' "sfx" effects + impacts
-> audio mix (audio_tools/mix.py) -> <clip>/out.mp4.
"""
import argparse
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.dirname(HERE)
ROOT = os.path.dirname(B)
sys.path.insert(0, HERE)
import post  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("clip")
ap.add_argument("--res", default="540x960")
ap.add_argument("--upscale", default=None, help="optional WxH upscale after render (before captions)")
ap.add_argument("--fps", type=int, default=None, help="override story FPS (e.g. 15 or 24)")
ap.add_argument("--samples", type=int, default=12)
ap.add_argument("--quality", default=None)
ap.add_argument("--segs", default=None)
ap.add_argument("--shard", default=None, help="Optional IDX/TOTAL shard (e.g. 0/6) to split rendering cleanly")
ap.add_argument("--only-render", action="store_true", help="Render selected segments and exit before frame joining/post")
ap.add_argument("--only-post", action="store_true")
ap.add_argument("--ambience", dest="ambience", action="store_true", default=True, help="add subtle per-set ambience beds")
ap.add_argument("--no-ambience", dest="ambience", action="store_false", help="disable per-set ambience beds")
ap.add_argument("--jobs", type=int, default=3, help="segments rendered at the same time")
ap.add_argument("--grade", default="vivid", help="colour grade preset from grade.py, or none")
ap.add_argument("--music-db", default="15", help="music bed level under the voice, dB")
args = ap.parse_args()
clip = os.path.abspath(args.clip)

spec = importlib.util.spec_from_file_location("story", os.path.join(clip, "story.py"))
story = importlib.util.module_from_spec(spec)
spec.loader.exec_module(story)
FPS = int(args.fps or story.FPS)
segs = list(range(len(story.SEGMENTS))) if not args.segs else [int(s) for s in args.segs.split(",")]
if args.shard:
    s_idx_sh, s_tot_sh = [int(v) for v in args.shard.split("/")]
    segs = [i for i in segs if i % s_tot_sh == s_idx_sh]
_upscale = tuple(int(v) for v in args.upscale.split("x")) if args.upscale else None


def _frames_of(t0, t1):
    return int(round(t0 * FPS)), int(round(t1 * FPS))

# ------------------------------------------------------------------ 1. render segments
if not args.only_post:
    from concurrent.futures import ThreadPoolExecutor
    import threading
    import time

    _done_segs: set[int] = set()
    _stop_mon = threading.Event()
    _t_start = time.time()

    def _progress_monitor():
        while not _stop_mon.wait(20.0):
            for idx_s in list(segs):
                if idx_s not in _done_segs and os.path.exists(os.path.join(clip, "segs", str(idx_s), ".done")):
                    _done_segs.add(idx_s)
            active = [i for i in segs if i not in _done_segs]
            if not active:
                break
            cur_i = active[0]
            f_dir = os.path.join(clip, "segs", str(cur_i), "frames")
            f_cnt = len(glob.glob(os.path.join(f_dir, "*.png"))) if os.path.isdir(f_dir) else 0
            f0, f1 = _frames_of(story.SEGMENTS[cur_i][1], story.SEGMENTS[cur_i][2])
            tot_f = max(1, f1 - f0)
            elapsed = int(time.time() - _t_start)
            print(
                f"[progress {elapsed}s] done {len(_done_segs)}/{len(segs)} segs | "
                f"seg {cur_i} ({story.SEGMENTS[cur_i][0]}): {f_cnt}/{tot_f} frames",
                flush=True,
            )

    def _is_cached(i):
        out = os.path.join(clip, "segs", str(i))
        f0, f1 = _frames_of(story.SEGMENTS[i][1], story.SEGMENTS[i][2])
        expected = max(1, f1 - f0)
        existing = sorted(glob.glob(os.path.join(out, "frames", "*.png")))
        return len(existing) >= expected and os.path.exists(os.path.join(out, "bake.json"))

    def render_seg(i):
        out = os.path.join(clip, "segs", str(i))
        if _is_cached(i):
            _done_segs.add(i)
            print("segment %d %s ok (cached)" % (i, story.SEGMENTS[i][0]), flush=True)
            return True
        cmd = [sys.executable, os.path.join(B, "run.py"), os.path.join(clip, "story.py"), "--fps", str(FPS),
               "--res", args.res, "--samples", str(args.samples), "--sheet-only", "--out", out]
        if args.quality:
            cmd += ["--quality", args.quality]
        env = dict(os.environ, SEG=str(i))
        r = subprocess.run(cmd, env=env, capture_output=True, text=True)
        ok = "done ->" in r.stdout
        _done_segs.add(i)
        print("segment %d %s %s" % (i, story.SEGMENTS[i][0], "ok" if ok else "FAILED"), flush=True)
        if not ok:
            print(r.stdout[-2000:], r.stderr[-2000:], flush=True)
        return ok

    uncached = []
    for i in segs:
        if _is_cached(i):
            _done_segs.add(i)
            print("segment %d %s ok (cached)" % (i, story.SEGMENTS[i][0]), flush=True)
        else:
            uncached.append(i)

    _mon_th = threading.Thread(target=_progress_monitor, daemon=True)
    _mon_th.start()
    try:
        if len(uncached) > 1 and max(1, args.jobs) == 1:
            sys.path.insert(0, ROOT)
            sys.path.insert(0, os.path.join(B, "core"))
            import settings as proj_settings  # noqa: E402
            import anim as anim_mod  # noqa: E402

            manifest = []
            for i in uncached:
                out = os.path.join(clip, "segs", str(i))
                fdir_seg = os.path.join(out, "frames")
                if os.path.isdir(fdir_seg):
                    for old_png in glob.glob(os.path.join(fdir_seg, "*.png")):
                        os.remove(old_png)
                os.makedirs(fdir_seg, exist_ok=True)
                os.environ["SEG"] = str(i)
                sc = story.build(i)
                data = sc.bake(FPS)
                bake_path = os.path.join(out, "bake.json")
                anim_mod.save(data, bake_path)
                manifest.append({"seg": i, "bake": bake_path, "outdir": fdir_seg})

            os.makedirs(os.path.join(clip, "segs"), exist_ok=True)
            manifest_path = os.path.join(clip, "segs", "batch_manifest.json")
            json.dump(manifest, open(manifest_path, "w", encoding="utf8"))

            bcmd = [
                proj_settings.blender_exe(), "-b", "--python",
                os.path.join(B, "render", "blender_batch.py"), "--",
                manifest_path, "--res", args.res, "--samples", str(args.samples), "--blur", "0.25", "--dof", "0",
            ]
            if args.quality:
                bcmd += ["--quality", args.quality]
            br = subprocess.run(bcmd, capture_output=True, text=True)
            results = []
            for i in uncached:
                ok = os.path.exists(os.path.join(clip, "segs", str(i), ".done"))
                _done_segs.add(i)
                results.append(ok)
                print("segment %d %s %s" % (i, story.SEGMENTS[i][0], "ok" if ok else "FAILED"), flush=True)
            if not all(results) or "BATCH_RENDERED" not in br.stdout:
                print(br.stdout[-2500:], br.stderr[-2500:], flush=True)
        else:
            with ThreadPoolExecutor(max(1, args.jobs)) as ex:
                results = list(ex.map(render_seg, uncached))
    finally:
        _stop_mon.set()
    if not all(results):
        sys.exit(1)
    if args.only_render:
        print(f"[story_render] Shard complete (--only-render): {len(segs)} segment(s) ready.", flush=True)
        sys.exit(0)

# ------------------------------------------------------------------ 2. join frames
fdir = os.path.join(clip, "frames")
os.makedirs(fdir, exist_ok=True)
for f in glob.glob(os.path.join(fdir, "*.png")):
    os.remove(f)
import foley  # noqa: E402
sfx, pairs, amb = [], [], []
prev_set = None
for i, (name, t0, t1, set_name, fn) in enumerate(story.SEGMENTS):
    f0, f1 = _frames_of(t0, t1)
    src = sorted(glob.glob(os.path.join(clip, "segs", str(i), "frames", "*.png")))
    need = max(1, f1 - f0)
    if len(src) != need:
        print("segment %d has %d frames, resampling to %d" % (i, len(src), need))
    for k in range(need):
        s_idx = min(len(src) - 1, int(k * len(src) / need)) if src else 0
        if src:
            pairs.append((src[s_idx], os.path.join(fdir, "%04d.png" % (f0 + k + 1))))
    bake = json.load(open(os.path.join(clip, "segs", str(i), "bake.json")))
    base = f0 / FPS
    fx, bed = foley.segment(bake, base, set_name, prev_set)
    sfx += fx
    if bed and args.ambience:          # ambience beds read as hiss/noise to the user: off unless asked for
        amb.append(bed)
    prev_set = set_name
    for e in bake.get("effects", []):
        if e["kind"] == "sfx":
            sfx.append([round(base + e["t"], 3), e["name"], e.get("gain", 1.0), e.get("dur")])
if args.grade != "none":
    import grade
    import threading
    import time

    _tot_p = len(pairs)
    _stop_g = threading.Event()
    _tg0 = time.time()

    def _g_mon():
        while not _stop_g.wait(20.0):
            done_g = len(glob.glob(os.path.join(fdir, "*.png")))
            print(f"[post {int(time.time()-_tg0)}s] grading+upscaling: {done_g}/{_tot_p} frames", flush=True)

    _gm = threading.Thread(target=_g_mon, daemon=True)
    _gm.start()
    try:
        grade.grade_files(pairs, args.grade, upscale=_upscale)
    finally:
        _stop_g.set()
    print(f"[post {int(time.time()-_tg0)}s] graded {_tot_p} frames", flush=True)
else:
    if _upscale:
        import cv2
        for s, d in pairs:
            im = cv2.imread(s, cv2.IMREAD_COLOR)
            if (im.shape[1], im.shape[0]) != _upscale:
                im = cv2.resize(im, _upscale, interpolation=cv2.INTER_CUBIC)
            cv2.imwrite(d, im, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    else:
        for s, d in pairs:
            shutil.copyfile(s, d)
sfx.sort(key=lambda e: e[0])
json.dump(sfx, open(os.path.join(clip, "sfx.json"), "w"))
json.dump(amb, open(os.path.join(clip, "amb.json"), "w"))

# ------------------------------------------------------------------ 3. one-word-at-a-time ENGLISH ONLY captions (6% @ 68%)
tm = json.load(open(os.path.join(clip, "timings.json"), encoding="utf8"))
words, times = tm["words"], tm["times"]
RED_WORDS = {
    "illegal", "mud", "jail", "trap", "crashed", "crash", "slammed", "stopped", "stop", "sirens", "whistle",
    "exploded", "explosion", "trapped", "attack", "panic", "scream", "screamed", "fell", "dropped", "tripped",
    "crushed", "danger", "warning", "dead", "never", "locked", "zero", "smashed", "boom", "impossible",
    "sticky", "muddy", "cheated", "busted", "arrested", "splat", "flipped", "sank", "stuck", "forbidden",
    "fire", "burning", "cursed", "banned", "vanished", "vanish", "disappeared", "crime", "punishment", "stolen",
    "monster", "shark", "volcano", "lava", "flood", "earthquake", "screaming", "terrified", "broke", "broken",
}
YELLOW_WORDS = {
    "sam", "eleven", "grandma", "mayor", "mom", "doctor", "max", "zoe", "remote", "cookie", "jar",
    "snail", "turtle", "secret", "wait", "actually", "twist", "fastest", "slowest", "follow", "more",
    "hundred", "fifty", "thirty", "skateboard", "pizza", "bike", "island", "boat", "dock", "school",
    "playground", "hospital", "farm", "plaza", "button", "gravity", "rule", "running", "run", "sprint",
    "thousand", "million", "gold", "golden", "magic", "winner", "king", "queen", "hero", "money",
    "coins", "truth", "miracle", "balloon", "dragon", "kite", "mirror", "clock", "samosa", "ladder",
}
plan_path = os.path.join(clip, "plan.json")
if os.path.exists(plan_path):
    try:
        _pl = json.load(open(plan_path, encoding="utf8"))
        RED_WORDS.update(str(w).strip().lower() for w in (_pl.get("highlight_red") or []) if str(w).strip())
        YELLOW_WORDS.update(str(w).strip().lower() for w in (_pl.get("highlight_yellow") or []) if str(w).strip())
    except Exception:
        pass
caps = []
is_hi = bool(glob.glob(os.path.join(clip, "beats_hi.json")))
if words and len(times) >= len(words):
    for k, raw_w in enumerate(words):
        disp = raw_w.strip('".,!?;:¿¡।').strip()
        if not disp:
            continue
        t0 = float(times[k][0])
        t1 = float(times[k + 1][0]) if k + 1 < len(times) else float(tm["duration"])
        if t1 <= t0:
            t1 = t0 + 0.05
        low = disp.lower()
        if low in RED_WORDS:
            st_name, col = "word_red", "red"
        elif low in YELLOW_WORDS:
            st_name, col = "word_yellow", "yellow"
        else:
            st_name, col = "word", "white"
        caps.append([t0, t1, disp, st_name, {"color": col}])
ass_path = os.path.join(clip, "captions.ass")
post.write_ass(caps, ass_path, is_hi=False)

# ------------------------------------------------------------------ 4. audio + encode
subprocess.run([sys.executable, os.path.join(ROOT, "audio_tools", "mix.py"), "%.3f" % tm["duration"]], cwd=clip,
               check=True, env=dict(os.environ, MUSIC_DB=args.music_db))
silent = os.path.join(clip, "silent.mp4")
post.encode(fdir, silent, FPS, ass_path=ass_path)
out = os.path.join(clip, "out.mp4")
subprocess.run([
    "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", silent, "-i", os.path.join(clip, "audio", "final_audio.wav"),
    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", "-shortest", out,
], check=True)
post.sheet_from_mp4(out, clip, FPS, per=FPS * 3, cols=8, w=120)
print("done ->", out)
