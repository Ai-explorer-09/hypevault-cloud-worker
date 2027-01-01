"""After the Blender render: burn flashes + captions, contact sheets, MP4.

Caption look measured on the references (groceries f150, shower f60, at 540x960):
  title  white semibold (Builder Sans-like; we use Segoe UI Variable Semibold Display, tracked -3.5 %), black
         stroke 3 px, faint soft shadow; cap height 22.5 px (4.17 % of width), first baseline at 20 % of height,
         line pitch 39 px, wrapped at 72 % of width. Never animates.
  sub    speaker line "Name: two words": same style at 0.7x cap height, baseline 33.5 px under the title's last
         baseline (or at the single-line position when there is no title). Hard cuts.
  voice  spoken-word caption (slap video): bold grotesk (Arial Bold), white, pop-in 0.78 -> 1.0 in 3 frames
  scream same, red #e8303a
  big    large centre-low text (legacy)
Flash effects (S.effect(t, "flash", color="#ffffff", half=3, peak=1.0)): one full frame at t, then an exponential
fade with a half-life of `half` 30-fps frames (slap f278: 170 -> 157 -> 147 -> 131 ...).
"""
import glob
import math
import os
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WINF = os.environ.get("WINDIR", r"C:\Windows") + r"\Fonts"
TITLE_FONTS = [(os.path.join(WINF, "SegUIVar.ttf"), "Semibold Display"), (os.path.join(WINF, "seguisb.ttf"), None),
               (os.path.join(ROOT, "assets", "fonts", "Montserrat-800.ttf"), None)]
VOICE_FONTS = [(os.path.join(WINF, "arialbd.ttf"), None)] + TITLE_FONTS
# sizes relative to frame width (W) / height (H), from the 540x960 measurements
STYLES = {
    "title": dict(fonts=TITLE_FONTS, cap=22.5 / 540, base=192.5 / 960, pitch=39 / 960, stroke=3 / 540,
                  track=-0.035, wrap=0.72, color=(255, 255, 255)),
    "sub": dict(fonts=TITLE_FONTS, cap=16.0 / 540, base=226.0 / 960, below=33.5 / 960, pitch=30 / 960,
                stroke=2.6 / 540, track=-0.03, wrap=0.8, color=(255, 255, 255)),
    "voice": dict(fonts=VOICE_FONTS, cap=30.0 / 540, base=228 / 960, pitch=50 / 960, stroke=2.5 / 540, track=0.0,
                  wrap=0.8, color=(255, 255, 255), pop=True),
    "scream": dict(fonts=VOICE_FONTS, cap=34.0 / 540, base=230 / 960, pitch=54 / 960, stroke=2.5 / 540,
                   track=0.0, wrap=0.8, color=(232, 48, 58), pop=True),
    "big": dict(fonts=TITLE_FONTS, cap=30.0 / 540, base=0.64, pitch=56 / 960, stroke=4 / 540, track=-0.02,
                wrap=0.85, color=(255, 255, 255)),
}
# "word": one spoken word at a time, lowercase, rounded heavy (user reference "nobody", 2026-11-18):
# Fredoka Bold, white, thick black stroke, soft drop shadow, pops in.
WORD_FONTS = [(os.path.join(ROOT, "assets", "fonts", "Fredoka-var.ttf"), (700, 100))] + TITLE_FONTS
HINDI_FONTS = [(os.path.join(WINF, "NirmalaB.ttf"), None), (os.path.join(WINF, "Nirmala.ttc"), None)] + TITLE_FONTS
STYLES["word"] = dict(fonts=WORD_FONTS, cap=27.0 / 540, base=0.75, pitch=44 / 960, stroke=4.5 / 540, track=0.0,
                      wrap=0.84, color=(250, 204, 21), pop=True)
STYLES["word_hot"] = dict(fonts=WORD_FONTS, cap=29.0 / 540, base=0.75, pitch=44 / 960, stroke=4.8 / 540, track=0.0,
                          wrap=0.84, color=(255, 86, 86), pop=True)
STYLES["word_hi"] = dict(fonts=HINDI_FONTS, cap=27.0 / 540, base=0.75, pitch=46 / 960, stroke=4.5 / 540, track=0.0,
                         wrap=0.84, color=(250, 204, 21), pop=True)
STYLES["word_hi_hot"] = dict(fonts=HINDI_FONTS, cap=29.0 / 540, base=0.75, pitch=46 / 960, stroke=4.8 / 540, track=0.0,
                             wrap=0.84, color=(255, 86, 86), pop=True)
_font_cache = {}
_font_lock = threading.Lock()


def _setvar(f, var):
    if isinstance(var, (list, tuple)):
        f.set_variation_by_axes(list(var))
    elif var:
        f.set_variation_by_name(var)


def _font(style, cap_px):
    """Font whose capital H is cap_px tall."""
    key = (style, cap_px)
    with _font_lock:
        if key in _font_cache:
            return _font_cache[key]
        for path, var in STYLES[style]["fonts"]:
            if not os.path.exists(path):
                continue
            try:
                f = ImageFont.truetype(path, 100)
                _setvar(f, var)
                b = f.getbbox("H")
                size = max(6, int(round(100 * cap_px / (b[3] - b[1]))))
                f = ImageFont.truetype(path, size)
                _setvar(f, var)
                _font_cache[key] = f
                return f
            except Exception:
                continue
    raise RuntimeError("no caption font found")


def _advances(font, text, track_px):
    """x offset of every character (kerning from prefix lengths) plus tracking."""
    xs = []
    for i in range(len(text)):
        xs.append(font.getlength(text[:i]) + i * track_px)
    width = font.getlength(text) + max(0, len(text) - 1) * track_px
    return xs, width


def _wrap(font, text, track_px, max_w):
    lines = []
    for para in text.split("\n"):
        words, cur = para.split(" "), ""
        for w in words:
            t = (cur + " " + w).strip()
            if cur and _advances(font, t, track_px)[1] > max_w:
                lines.append(cur)
                cur = w
            else:
                cur = t
        lines.append(cur)
    return lines


def _layout(img, text, style, baseline_px=None, scale=1.0):
    """-> list of (line, x, baseline_y, font, track_px, stroke) and the last baseline."""
    W, H = img.size
    st = STYLES[style]
    cap = st["cap"] * W * scale
    font = _font(style, round(cap * 4) / 4)
    track = st["track"] * font.size
    sw = max(1, int(round(st["stroke"] * W * scale)))
    lines = _wrap(font, text, track, st["wrap"] * W)
    y = baseline_px if baseline_px is not None else st["base"] * H
    out = []
    safe_margin = 0.06 * W
    for i, ln in enumerate(lines):
        w = _advances(font, ln, track)[1]
        if w > W - 2 * safe_margin and w > 1:
            fit_scale = (W - 2 * safe_margin) / w
            font = _font(style, max(8.0, round(cap * fit_scale * 4) / 4))
            track = st["track"] * font.size
            w = _advances(font, ln, track)[1]
        x = max(safe_margin, min(W - safe_margin - w, (W - w) / 2))
        out.append((ln, x, y + i * st["pitch"] * H, font, track, sw))
    return out, out[-1][2] if out else y


def _is_devanagari(text):
    return any("\u0900" <= c <= "\u097f" for c in text)


def _render(img, items, color, shadow=True):
    W, H = img.size
    if shadow:
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(sh)
        for ln, x, y, font, track, sw in items:
            if _is_devanagari(ln) or track == 0:
                d.text((x + sw * 0.5, y + sw * 1.2), ln, font=font, anchor="ls", fill=(0, 0, 0, 110),
                       stroke_width=sw, stroke_fill=(0, 0, 0, 110))
            else:
                xs, _ = _advances(font, ln, track)
                for ch, cx in zip(ln, xs):
                    d.text((x + cx + sw * 0.5, y + sw * 1.2), ch, font=font, anchor="ls", fill=(0, 0, 0, 110),
                           stroke_width=sw, stroke_fill=(0, 0, 0, 110))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(max(1.0, sw * 1.1))))
    d = ImageDraw.Draw(img)
    for pass_ in ("stroke", "fill"):           # all strokes first so neighbouring letters' strokes never cover fills
        for ln, x, y, font, track, sw in items:
            if _is_devanagari(ln) or track == 0:
                if pass_ == "stroke":
                    d.text((x, y), ln, font=font, anchor="ls", fill=(0, 0, 0, 255), stroke_width=sw,
                           stroke_fill=(0, 0, 0, 255))
                else:
                    d.text((x, y), ln, font=font, anchor="ls", fill=color + (255,))
            else:
                xs, _ = _advances(font, ln, track)
                for ch, cx in zip(ln, xs):
                    if pass_ == "stroke":
                        d.text((x + cx, y), ch, font=font, anchor="ls", fill=(0, 0, 0, 255), stroke_width=sw,
                               stroke_fill=(0, 0, 0, 255))
                    else:
                        d.text((x + cx, y), ch, font=font, anchor="ls", fill=color + (255,))


def _render_phrase(img, tokens, active_idx, hot_flags, style, scale=1.0):
    """Draw a 2-4 word mobile-safe centered phrase with crisp white context and highlighted spoken word."""
    W, H = img.size
    st = STYLES[style]
    cap = st["cap"] * W * scale
    font = _font(style, round(cap * 4) / 4)
    sw = max(2, int(round(st["stroke"] * W * scale)))
    max_w = st["wrap"] * W

    # Wrap tokens into lines (up to 2 lines cleanly) while tracking original token index
    lines = []
    cur = []
    for idx, tok in enumerate(tokens):
        cand = " ".join([t for _, t in cur] + [tok])
        if cur and font.getlength(cand) > max_w:
            lines.append(cur)
            cur = [(idx, tok)]
        else:
            cur.append((idx, tok))
    if cur:
        lines.append(cur)

    # Fit scale down gracefully if a single long phrase line exceeds safe bounds
    longest = max((font.getlength(" ".join(t for _, t in ln)) for ln in lines), default=0.0)
    safe_margin = 0.06 * W
    if longest > W - 2 * safe_margin and longest > 1:
        font = _font(style, max(10.0, round(cap * ((W - 2 * safe_margin) / longest) * 4) / 4))

    sp_w = font.getlength(" ")
    y0 = st["base"] * H - (len(lines) - 1) * st["pitch"] * H * 0.5
    draws = []
    for li, ln in enumerate(lines):
        total_w = sum(font.getlength(t) for _, t in ln) + max(0, len(ln) - 1) * sp_w
        cx = (W - total_w) / 2.0
        cy = y0 + li * st["pitch"] * H
        for tidx, tok in ln:
            if tidx == active_idx:
                col = (255, 86, 86, 255) if (tidx < len(hot_flags) and hot_flags[tidx]) else (250, 204, 21, 255)
            else:
                col = (255, 255, 255, 255)
            draws.append((tok, cx, cy, col))
            cx += font.getlength(tok) + sp_w

    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    for tok, x, y, _ in draws:
        sd.text((x + sw * 0.4, y + sw * 1.1), tok, font=font, anchor="ls", fill=(0, 0, 0, 145),
                stroke_width=sw, stroke_fill=(0, 0, 0, 145))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(max(1.2, sw * 1.0))))

    d = ImageDraw.Draw(img)
    for pass_ in ("stroke", "fill"):
        for tok, x, y, col in draws:
            if pass_ == "stroke":
                d.text((x, y), tok, font=font, anchor="ls", fill=(0, 0, 0, 255), stroke_width=sw,
                       stroke_fill=(0, 0, 0, 255))
            else:
                d.text((x, y), tok, font=font, anchor="ls", fill=col)


def _draw_caps(img, live, t, fps):
    """live: [(t0, t1, text, style[, meta])] -> draws titles/phrases cleanly."""
    last_title_base = None
    order = {"title": 0, "big": 1, "voice": 2, "scream": 2, "sub": 3}
    for c in sorted(live, key=lambda c: order.get(c[3], 9)):
        t0, t1, text, style = c[:4]
        meta = c[4] if len(c) > 4 and isinstance(c[4], dict) else None
        is_hi = (meta and meta.get("hi")) or _is_devanagari(text)
        if style in ("word", "word_hot") and is_hi:
            style = "word_hi_hot" if style == "word_hot" else "word_hi"
        style = style if style in STYLES else "title"
        st = STYLES[style]
        scale = 1.0
        if st.get("pop") and (not meta or meta.get("active", 0) == 0):
            k = (t - t0) * 30.0
            if k < 3:
                u = min(1.0, max(0.0, k / 3.0))
                scale = 0.84 + 0.16 * (1 - (1 - u) ** 2)
        if meta and "tokens" in meta:
            _render_phrase(img, meta["tokens"], meta.get("active", 0), meta.get("hot", []), style, scale=scale)
            continue
        base = None
        if style == "sub" and last_title_base is not None:
            base = last_title_base + st["below"] * img.size[1]
        items, lb = _layout(img, text, style, base, scale)
        if style == "title":
            last_title_base = lb
        _render(img, items, st["color"])


def _flash_alpha(effects, t):
    a, col = 0.0, (255, 255, 255)
    for e in effects:
        if e.get("kind") != "flash":
            continue
        dt = (t - e["t"]) * 30.0
        if dt < -1e-6:
            continue
        v = e.get("peak", 1.0) * 0.5 ** (dt / max(0.1, e.get("half", 3.0)))
        if dt > e.get("frames", 30):
            v = 0.0
        if v > a:
            a, c = v, e.get("color", "#ffffff").lstrip("#")
            col = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return (a if a >= 0.02 else 0.0), col


def captions(fdir, data):
    """Burn flash effects and captions into the rendered frames (in place)."""
    caps = data.get("captions") or []
    flashes = [e for e in (data.get("effects") or []) if e.get("kind") == "flash"]
    if not caps and not flashes:
        return
    fps = data["fps"]

    def _cap_one(f):
        t = (int(os.path.basename(f)[:-4]) - 1) / fps
        live = [c for c in caps if c[0] <= t + 1e-6 < c[1]]
        fa, fcol = _flash_alpha(flashes, t)
        if not live and fa <= 0:
            return
        img = Image.open(f).convert("RGBA")
        if fa > 0:
            img = Image.blend(img, Image.new("RGBA", img.size, fcol + (255,)), min(1.0, fa))
        if live:
            _draw_caps(img, live, t, fps)
        cv2.imwrite(f, np.asarray(img.convert("RGB"))[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 1])

    files = sorted(glob.glob(os.path.join(fdir, "*.png")))
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as ex:
        list(ex.map(_cap_one, files))


def sheet(fdir, out, fps, per=None, cols=6, w=180):
    files = sorted(glob.glob(os.path.join(fdir, "*.png")))
    per = per or fps
    for s in range(0, len(files), per):
        chunk = files[s:s + per]
        tiles = []
        for f in chunk:
            im = cv2.imread(f)
            h = int(im.shape[0] * w / im.shape[1])
            im = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)
            n = int(os.path.basename(f)[:-4])
            bar = np.zeros((14, w, 3), np.uint8)
            cv2.putText(bar, "%d %.2fs" % (n, (n - 1) / fps), (2, 11), cv2.FONT_HERSHEY_PLAIN, 0.8, (80, 255, 255), 1)
            tiles.append(np.vstack([bar, im]))
        while len(tiles) % cols:
            tiles.append(np.zeros_like(tiles[0]))
        rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
        cv2.imwrite(os.path.join(out, "sheet_%02d.jpg" % (s // per + 1)), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])


def sheet_from_mp4(mp4, out, fps, per=None, cols=8, w=120):
    """Build inspection contact sheets directly from final MP4 (includes libass burned captions)."""
    cap = cv2.VideoCapture(mp4)
    if not cap.isOpened():
        return
    for old in glob.glob(os.path.join(out, "sheet_*.jpg")):
        try:
            os.remove(old)
        except OSError:
            pass
    per = per or (fps * 3)
    sheet_idx = 0
    tiles = []
    n = 0
    while True:
        ok, im = cap.read()
        if not ok:
            break
        n += 1
        h = int(im.shape[0] * w / im.shape[1])
        thumb = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)
        bar = np.zeros((14, w, 3), np.uint8)
        cv2.putText(bar, "%d %.2fs" % (n, (n - 1) / fps), (2, 11), cv2.FONT_HERSHEY_PLAIN, 0.8, (80, 255, 255), 1)
        tiles.append(np.vstack([bar, thumb]))
        if len(tiles) >= per:
            sheet_idx += 1
            while len(tiles) % cols:
                tiles.append(np.zeros_like(tiles[0]))
            rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
            cv2.imwrite(os.path.join(out, "sheet_%02d.jpg" % sheet_idx), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
            tiles = []
    if tiles:
        sheet_idx += 1
        while len(tiles) % cols:
            tiles.append(np.zeros_like(tiles[0]))
        rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
        cv2.imwrite(os.path.join(out, "sheet_%02d.jpg" % sheet_idx), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
    cap.release()


def _ass_time(sec):
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60.0
    cs = int(round((s - int(s)) * 100))
    si = int(s)
    if cs >= 100:
        cs = 0
        si += 1
    return "%d:%02d:%02d.%02d" % (h, m, si, cs)


def _ass_esc(txt):
    return str(txt).replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def write_ass(caps, ass_path, is_hi=False):
    """Write mobile-safe 1080x1920 one-word-at-a-time ASS subtitles:
    ENGLISH ONLY in both videos, extra-bold rounded font (Arial Rounded MT Bold),
    ~6% height (Fontsize 138 -> ~115px), centered at ~68% from top (x=540, y=1306),
    white base + yellow/red key words, thick black outline, drop shadow, crisp pop animation."""
    font_name = "Arial Rounded MT Bold"
    ar_font = os.path.join(ROOT, "assets", "fonts", "ARLRDBD.TTF")
    if not os.path.exists(ar_font):
        font_name = "Montserrat ExtraBold" if os.path.exists(os.path.join(ROOT, "assets", "fonts", "Montserrat-800.ttf")) else "Arial"
    fsize = 138
    header = "\n".join([
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1080",
        "PlayResY: 1920",
        "WrapStyle: 1",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Word,{font_name},{fsize},&H00FFFFFF,&H00FFFFFF,&H00000000,&HB8000000,-1,0,0,0,100,100,0,0,1,11.0,4.8,5,40,40,40,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])
    lines = [header]
    for c in caps:
        t0, t1, text, style = c[0], c[1], c[2], c[3]
        meta = c[4] if len(c) > 4 and isinstance(c[4], dict) else {}
        esc = _ass_esc(text)
        if style == "word_red" or meta.get("color") == "red":
            col = "&H004444FF&"      # BGR vivid red
            pop = "{\\an5\\pos(540,1306)\\c%s\\fscx86\\fscy86\\t(0,65,\\fscx118\\fscy118)\\t(65,135,\\fscx106\\fscy106)}" % col
        elif style == "word_yellow" or meta.get("color") == "yellow":
            col = "&H0015CCFA&"      # BGR bright yellow-gold
            pop = "{\\an5\\pos(540,1306)\\c%s\\fscx86\\fscy86\\t(0,65,\\fscx116\\fscy116)\\t(65,135,\\fscx105\\fscy105)}" % col
        else:
            col = "&H00FFFFFF&"      # pure white
            pop = "{\\an5\\pos(540,1306)\\c%s\\fscx84\\fscy84\\t(0,65,\\fscx112\\fscy112)\\t(65,135,\\fscx100\\fscy100)}" % col
        lines.append("Dialogue: 0,%s,%s,Word,,0,0,0,,%s%s" % (_ass_time(t0), _ass_time(t1), pop, esc))
    with open(ass_path, "w", encoding="utf-8-sig") as fh:
        fh.write("\n".join(lines) + "\n")
    return ass_path


def encode(fdir, mp4, fps, ass_path=None):
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-framerate", str(fps), "-i", os.path.join(fdir, "%04d.png")]
    run_cwd = None
    if ass_path and os.path.exists(ass_path):
        run_cwd = os.path.dirname(os.path.abspath(ass_path))
        ass_name = os.path.basename(ass_path)
        fonts_rel = os.path.relpath(os.path.join(ROOT, "assets", "fonts"), run_cwd).replace("\\", "/")
        cmd += ["-vf", f"ass={ass_name}:fontsdir={fonts_rel}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22", "-maxrate", "3800k", "-bufsize", "7600k", "-preset", "veryfast", os.path.abspath(mp4)]
    subprocess.run(cmd, cwd=run_cwd, check=True)
