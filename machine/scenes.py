#!/usr/bin/env python3
"""scenes.py — original 3D reels from a script bank (no AI, no source video, no licensed music).
Script formats (projects/<name>/scripts.json):
  {"t":"chat","hook":["…"],"m":["l:текст","r:текст"],"end":["…","…"],"cap":"…"}
  {"t":"list","hook":["…","…"],"items":["x:…","v:…","1:…"],"end":[…],"cap":"…"}
  {"t":"num","hook":["…"],"a":["60","4 роки тому"],"b":["110","зараз"],"end":[…],"cap":"…"}
Test one:  python machine/scenes.py projects/igor <index> out.mp4   (or  --stills)"""
import json, pathlib, random, subprocess, sys
import numpy as np
from PIL import ImageFont
HERE = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(HERE / "engine"))
import music  # noqa: E402
FPS = 30
F = ImageFont.truetype(str(HERE / "engine/int.otf"), 100)
THEMES = [("dark", "red"), ("cream", "red"), ("wine", "cream"), ("red", "dark"), ("night", "red")]


def wrap(txt, ts, maxw):
    lines, cur = [], ""
    for w in txt.split():
        t = (cur + " " + w).strip()
        if cur and F.getlength(t) / 100 * ts * 1.38 > maxw: lines.append(cur); cur = w
        else: cur = t
    return lines + [cur]


GAP = lambda lines: 1.25 if len(lines) < 3 else 1.5


def head(lines, bg, y=7.0):
    base = "black" if bg == "cream" else "white"; o = []
    for i, l in enumerate(lines):
        big = 2.0 if len(lines) < 3 else 1.75
        o.append(dict(type="text", text=l.upper().replace("'", "’"), size=big, pos=[0, y - i * big * GAP(lines), 0], at=i * .25, stag=.02,
                      color=base if i < len(lines) - 1 or bg == "red" or len(lines) == 1 else "coral", anim=["drop", "spin", "up"][i % 3], **({"side": "grey"} if base == "black" else {})))
    return o, y - len(lines) * (2.0 if len(lines) < 3 else 1.75) * GAP(lines)


def build(sc, seed):
    r = random.Random(seed); bg, bg2 = r.choice(THEMES if sc["t"] != "num" else [x for x in THEMES if x[0] != "cream"]); objs, y = head(sc["hook"], bg); snd = [(0.0, "whoosh")]; t = 1.5
    if sc["t"] == "chat":
        ts = .6; rows = [(m[0], wrap(m[2:], ts, 7.0)) for m in sc["m"]]; hs = [len(l) * ts * 1.62 + .57 for _, l in rows]
        free = y + 6.3; gap = min(.55, max(.22, (free - sum(hs)) / max(1, len(hs)))); y += .25
        for (side, lines), h in zip(rows, hs):
            objs.append(dict(type="bubble", side=side, lines=lines, ts=ts, pos=[0, y - h / 2, 0], at=round(t, 2), sway=.05)); snd.append((t, "pop"))
            y -= h + gap; t += .75 + .042 * sum(map(len, lines))
    elif sc["t"] == "list":
        n = len(sc["items"]); h = min(1.75, (y + 6.6) / n - .3); y -= .1
        for i, it in enumerate(sc["items"]):
            k, txt = it.split(":", 1); objs.append(dict(type="tile", text=txt, mark=k, strike=False, w=9, h=h, ts=.52, color="coral" if k == "v" and bg != "red" else "white", pos=[0, y - h / 2, 0], at=round(t, 2), sway=.06, ph=i)); snd.append((t, "pop"))
            y -= h + .32; t += .8 + .035 * len(txt)
    else:
        a, b = float(sc["a"][0].strip("$₴% ").replace(" ", "")), float(sc["b"][0].strip("$₴% ").replace(" ", "")); m = max(a, b); H = lambda v: max(.5, 6.4 * v / m)
        objs += [dict(type="bar", h=H(a), color="white" if bg != "cream" else "black", label=sc["a"][0], sub=sc["a"][1].upper(), pos=[-2.3, -5, 0], at=t, ls=1.1, w=2.3), dict(type="bar", h=H(b), color="coral" if bg != "red" else "gold", label=sc["b"][0], sub=sc["b"][1].upper(), pos=[2.3, -5, 0], at=t + 1.3, ls=1.3, w=2.3)]
        snd += [(t, "pop"), (t + 1.3, "pop")]; t += 2.8
    cut = round(t + .5, 2); e, y2 = head(sc["end"], bg2, 3.4)
    if r.random() < .5: e.append(dict(type=r.choice(["coins", "confetti"]), at=.25, seed=seed % 97, pos=[0, 0, -2]))
    e.append(dict(type="tile", text=sc.get("cta", "Підпишись, далі буде"), w=7.6, h=1.25, ts=.5, color="black" if bg2 != "dark" else "white", pos=[0, y2 - .6, 0], at=1.1)); snd.append((cut, "whoosh")); snd.append((cut + 1.1, "pop"))
    d2 = 2.6 + .03 * sum(map(len, sc["end"]))
    return [(0, dict(bg=bg, dur=cut, cam=dict(push=1.6), objs=objs)), (cut, dict(bg=bg2, dur=d2, cam=dict(push=1.6), objs=e))], round(cut + d2, 2), snd, r


def sfx(kind):
    n = int((.09 if kind == "pop" else .34) * music.SR); t = np.arange(n) / music.SR
    if kind == "pop": return np.sin(2 * np.pi * (420 * t + 2600 * t * t)) * np.exp(-t / .025) * .5
    x = np.random.default_rng(1).standard_normal(n); return music.lp(x, 2600) * np.sin(np.pi * t / t[-1]) ** 2 * .55


def make(sc, out, seed, stills=None):
    from r3d import R3D
    parts, dur, snd, r = build(sc, seed); out = str(out); wav = out + ".wav"
    x = music.make(dur, seed, r.choice(["funny", "drive", "party", "dark"])) * .5
    for t, k in snd:
        s = sfx(k); i = int(max(0, t) * music.SR); s = s[:max(0, len(x) - i)]; x[i:i + len(s)] += s[:, None] * .7
    music.save(np.tanh(x), wav)
    with R3D() as R:
        if stills:
            res = []
            for a, sp in parts: R.load(sp); f = f"{out}_{a}.jpg"; pathlib.Path(f).write_bytes(R.frame(sp["dur"] - .1)); res.append(f)
            return res
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-r", str(FPS), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a", "-af", "loudnorm=I=-15:TP=-1.5,aresample=48000",
                              "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", out], stdin=subprocess.PIPE)
        cur = None
        for i in range(int(dur * FPS)):
            t = i / FPS; k = 1 if t >= parts[1][0] else 0
            if k != cur: R.load(parts[k][1]); cur = k
            p.stdin.write(R.frame(t - parts[k][0] + (.4 if k == 0 else .12)))   # +.4: the hook is already on screen in the first frame
        p.stdin.close()
        if p.wait(): raise RuntimeError("ffmpeg failed")
    return out


if __name__ == "__main__":
    sc = json.loads((pathlib.Path(sys.argv[1]) / "scripts.json").read_text())[int(sys.argv[2])]
    print(make(sc, sys.argv[3], 1000 + int(sys.argv[2]), "--stills" in sys.argv))
