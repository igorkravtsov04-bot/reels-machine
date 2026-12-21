"""Variant makers. All take a finished reel (subtitles already burned in) and
return a new 1080x1920 mp4 with a fresh hook on top. ffmpeg + Pillow only."""
import json, subprocess, os, math, wave, struct
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from fontTools.ttLib import TTFont

W, H = 1080, 1920


def sh(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def duration(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                         capture_output=True, text=True).stdout
    return float(out.strip())


# ---------- hook overlay ----------
def _fonts(root):
    cyr, lat = f"{root}/fonts/Oswald-700-cyr.ttf", f"{root}/fonts/Oswald-700-lat.ttf"
    return cyr, lat, set(TTFont(cyr).getBestCmap())


def _segs(t, size, cyr, lat, cm):
    fc, fl = ImageFont.truetype(cyr, size), ImageFont.truetype(lat, size)
    return [(c, fc if ord(c) in cm else fl) for c in t]


def _width(d, segs):
    return sum(d.textlength(c, font=f) for c, f in segs)


def _split(hook):
    w = hook.upper().split()
    if len(w) <= 2:
        return " ".join(w), ""
    best, bi = 1e9, 1
    for i in range(1, len(w)):
        diff = abs(len(" ".join(w[:i])) - len(" ".join(w[i:])))
        if diff < best:
            best, bi = diff, i
    return " ".join(w[:bi]), " ".join(w[bi:])


def hook_png(hook, out, cfg, root, full=False):
    cyr, lat, cm = _fonts(root)
    c1 = tuple(cfg.get("color_main", [255, 255, 255]))
    c2 = tuple(cfg.get("color_accent", [255, 88, 56]))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    l1, l2 = _split(hook)
    mx = 110
    lines = []
    for txt, col, size in [(l1, c1, 118), (l2, c2, 118)]:
        if not txt:
            continue
        while True:
            s = _segs(txt, size, cyr, lat, cm)
            if _width(d, s) <= W - 2 * mx or size <= 50:
                break
            size -= 4
        lines.append((s, col, size))
    block = sum(int(sz * 1.2) for _, _, sz in lines)
    if full:
        y = (H - block) // 2 - 80
        box = (mx - 40, y - 30, W - mx + 40, y + block + 30)
    else:
        # fixed plate over the zone where the old baked-in hook lives, so it never peeks out
        top, bot = cfg.get("plate_zone", [60, 690])
        box = (16, top, W - 16, bot)
        y = max(top, 40) + (bot - max(top, 40) - block) // 2
    plate = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(plate).rounded_rectangle(box, radius=40, fill=(10, 10, 13, 255))
    img.alpha_composite(plate)
    d = ImageDraw.Draw(img)
    for s, col, size in lines:
        x = (W - _width(d, s)) / 2
        for c, f in s:
            d.text((x, y), c, font=f, fill=col)
            x += d.textlength(c, font=f)
        y += int(size * 1.2)
    img.save(out)


# ---------- helpers ----------
BASE_V = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps=30"


def _encode(inputs, fc, out, vmap="[v]", amap="[a]"):
    sh(["ffmpeg", "-y", *inputs, "-filter_complex", fc, "-map", vmap, "-map", amap,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", "30", "-g", "60", "-profile:v", "high",
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart", out])


def _loudest_window(src, win):
    """Start time of the loudest `win`-second window (proxy for the strongest moment)."""
    tmp = src + ".rms.wav"
    sh(["ffmpeg", "-y", "-i", src, "-ac", "1", "-ar", "8000", "-f", "wav", tmp])
    with wave.open(tmp) as w:
        n = w.getnframes(); raw = w.readframes(n)
    os.remove(tmp)
    vals = struct.unpack(f"<{n}h", raw)
    sec = [math.sqrt(sum(v * v for v in vals[i:i + 8000]) / max(1, len(vals[i:i + 8000]))) for i in range(0, n, 8000)]
    if len(sec) <= win:
        return 0.0
    best, bi = -1, 0
    for i in range(0, len(sec) - win):
        s = sum(sec[i:i + win])
        if s > best:
            best, bi = s, i
    return float(bi)


# ---------- uniqueness layer ----------
def remix(src, out, seed, cfg):
    """Make every upload a technically different video (geometry, colour, speed, pitch, grain, trim),
    so Instagram's 'you already shared something similar' check sees a new clip. Applied BEFORE the hook overlay."""
    import random, hashlib
    r = random.Random(int(hashlib.md5(seed.encode()).hexdigest()[:12], 16))
    u = cfg.get("unique", {})
    sp = r.uniform(*u.get("speed", [1.04, 1.12]))          # playback speed
    p = r.uniform(*u.get("pitch", [1.02, 1.05]))            # voice pitch (tempo kept by atempo)
    z = r.uniform(*u.get("zoom", [1.07, 1.15]))             # punch-in
    ang = r.uniform(-1.3, 1.3) * math.pi / 180              # tiny tilt
    ox, oy = r.uniform(0.2, 0.8), r.uniform(0.25, 0.75)     # where the crop sits
    con, sat, gam, hue = r.uniform(1.0, 1.1), r.uniform(0.88, 1.22), r.uniform(0.94, 1.06), r.uniform(-7, 7)
    trim = r.uniform(0.25, 0.9)
    zw, zh = int(W * z) // 2 * 2, int(H * z) // 2 * 2
    eqa = r.choice(["equalizer=f=180:t=q:w=1:g=2.5", "equalizer=f=3500:t=q:w=1:g=2", "equalizer=f=900:t=q:w=1:g=-2"])
    fc = (f"[0:v]trim=start={trim},setpts=(PTS-STARTPTS)/{sp:.4f},{BASE_V},"
          f"rotate={ang:.5f}:ow=iw:oh=ih:fillcolor=black,scale={zw}:{zh},"
          f"crop={W}:{H}:{int((zw - W) * ox)}:{int((zh - H) * oy)},"
          f"eq=contrast={con:.3f}:saturation={sat:.3f}:gamma={gam:.3f},hue=h={hue:.2f},"
          f"noise=alls=5:allf=t,setsar=1[v];"
          f"[0:a]atrim=start={trim},asetpts=PTS-STARTPTS,aresample=44100,asetrate={int(44100 * p)},aresample=44100,"
          f"atempo={sp / p:.4f},{eqa},aformat=channel_layouts=stereo[a]")
    _encode(["-i", src], fc, out)


# ---------- formats ----------
def make(kind, src, out, hook, cfg, root, seed=None):
    if seed and cfg.get("unique", {}).get("on", True):
        rsrc = out + ".remix.mp4"
        remix(src, rsrc, seed, cfg)
        try:
            return _make(kind, rsrc, out, hook, cfg, root)
        finally:
            if os.path.exists(rsrc):
                os.remove(rsrc)
    return _make(kind, src, out, hook, cfg, root)


def _make(kind, src, out, hook, cfg, root):
    png = out + ".hook.png"
    dur = duration(src)
    skip = float(cfg.get("skip_start", 0.15))  # drop the baked-in cover frame
    hook_sec = float(cfg.get("hook_sec", 3.0))

    if kind == "full":
        hook_png(hook, png, cfg, root)
        fc = (f"[0:v]trim=start={skip},setpts=PTS-STARTPTS,{BASE_V}[b];"
              f"[b][1:v]overlay=0:0:enable='lt(t,{hook_sec})'[v];"
              f"[0:a]atrim=start={skip},asetpts=PTS-STARTPTS[a]")
        _encode(["-i", src, "-i", png], fc, out)

    elif kind == "short":
        hook_png(hook, png, cfg, root)
        L = int(cfg.get("short_len", 15))
        st = max(skip, _loudest_window(src, L))
        fc = (f"[0:v]trim=start={st}:duration={L},setpts=PTS-STARTPTS,{BASE_V}[b];"
              f"[b][1:v]overlay=0:0:enable='lt(t,{hook_sec})'[v];"
              f"[0:a]atrim=start={st}:duration={L},asetpts=PTS-STARTPTS[a]")
        _encode(["-i", src, "-i", png], fc, out)

    elif kind == "punch_first":
        hook_png(hook, png, cfg, root)
        P = min(5.0, dur / 4)
        a = dur - P
        fc = (f"[0:v]trim=start={a},setpts=PTS-STARTPTS,{BASE_V}[e];"
              f"[0:v]trim=start={skip}:end={a},setpts=PTS-STARTPTS,{BASE_V}[m];"
              f"[0:a]atrim=start={a},asetpts=PTS-STARTPTS[ea];"
              f"[0:a]atrim=start={skip}:end={a},asetpts=PTS-STARTPTS[ma];"
              f"[e][ea][m][ma]concat=n=2:v=1:a=1[cv][a];"
              f"[cv][1:v]overlay=0:0:enable='lt(t,{hook_sec})'[v]")
        _encode(["-i", src, "-i", png], fc, out)

    elif kind == "zoom_fast":
        hook_png(hook, png, cfg, root)
        sp = float(cfg.get("speed", 1.1))
        z = 1.08
        fc = (f"[0:v]trim=start={skip},setpts=(PTS-STARTPTS)/{sp},{BASE_V},"
              f"scale={int(W*z)}:{int(H*z)},crop={W}:{H}[b];"
              f"[b][1:v]overlay=0:0:enable='lt(t,{hook_sec})'[v];"
              f"[0:a]atrim=start={skip},asetpts=PTS-STARTPTS,atempo={sp}[a]")
        _encode(["-i", src, "-i", png], fc, out)

    elif kind == "title_card":
        hook_png(hook, png, cfg, root, full=True)
        T = 1.6
        fc = (f"[0:v]trim=start={skip}:duration=0.05,setpts=PTS-STARTPTS,{BASE_V},"
              f"boxblur=20:2,eq=brightness=-0.15,tpad=stop_mode=clone:stop_duration={T},trim=duration={T}[f];"
              f"[f][1:v]overlay=0:0[card];"
              f"[0:v]trim=start={skip},setpts=PTS-STARTPTS,{BASE_V}[b];"
              f"anullsrc=r=44100:cl=stereo,atrim=duration={T}[sa];"
              f"[0:a]aresample=44100,aformat=channel_layouts=stereo,atrim=start={skip},asetpts=PTS-STARTPTS[ba];"
              f"[card][sa][b][ba]concat=n=2:v=1:a=1[v][a]")
        _encode(["-i", src, "-i", png], fc, out)
    else:
        raise ValueError(kind)
    if os.path.exists(png):
        os.remove(png)
