#!/usr/bin/env python3
"""Reels machine: takes the newest not-yet-used reel from an Instagram account,
makes N variants and publishes them as Trial Reels via the official Instagram API.

Runs headless (GitHub Actions). No AI, no paid services.

Usage:  python machine/run.py projects/igor [--dry-run]
Env:    IG_TOKEN_<PROJECT>  (or IG_TOKEN) — Instagram/Facebook access token
"""
import json, os, random, subprocess, sys, time, pathlib, datetime
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
GRAPH = "https://graph.facebook.com/v21.0"
sys.path.insert(0, str(ROOT / "machine"))
import variants  # noqa: E402


def log(*a):
    print(datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S"), *a, flush=True)


def token_for(name):
    t = os.environ.get(f"IG_TOKEN_{name.upper()}") or os.environ.get("IG_TOKEN")
    if not t:
        sys.exit(f"No token: set secret IG_TOKEN_{name.upper()}")
    return t


def api(method, path, token, **params):
    params["access_token"] = token
    r = requests.request(method, f"{GRAPH}/{path}", params=params, timeout=120)
    j = r.json()
    if "error" in j:
        raise RuntimeError(f"{path}: {j['error'].get('message')}")
    return j


def resolve_ig_id(cfg, token):
    """Find the IG business account id by username via the pages the token can see."""
    if cfg.get("ig_user_id") and cfg["ig_user_id"] != "SET_ME":
        return cfg["ig_user_id"]
    j = api("GET", "me/accounts", token, fields="name,instagram_business_account{id,username}", limit=100)
    for p in j.get("data", []):
        ig = p.get("instagram_business_account")
        if ig and ig.get("username", "").lower() == cfg["ig_username"].lower():
            log("ig id", ig["id"], "via page", p["name"])
            return ig["id"]
    sys.exit(f"Instagram @{cfg['ig_username']} not visible to this token")


def pick_source(cfg, token, state):
    """Newest reel not used yet; if all are used, the one used longest ago (old videos get reused)."""
    used = state.get("used", [])
    reels, after = [], None
    for _ in range(int(cfg.get("history_pages", 8))):  # up to ~200 reels back
        params = dict(fields="id,media_type,media_url,caption,timestamp,permalink", limit=25)
        if after:
            params["after"] = after
        j = api("GET", f"{cfg['ig_user_id']}/media", token, **params)
        reels += [m for m in j.get("data", []) if m.get("media_type") == "VIDEO" and m.get("media_url")]
        after = j.get("paging", {}).get("cursors", {}).get("after")
        if not after or not j.get("paging", {}).get("next"):
            break
    if not reels:
        return None
    reels.sort(key=lambda m: m["timestamp"], reverse=True)
    # never take the machine's own output as a source
    mine = set(state.get("mine", [])) | {l.get("media") for l in state.get("log", []) if l.get("media")}
    hooks = set(state.get("_hooks", []))
    def own(m):
        first = (m.get("caption") or "").strip().split("\n")[0].strip()
        return m["id"] in mine or first in hooks
    reels = [m for m in reels if not own(m)]
    if not reels:
        return None
    # priority: never-used newest first, then the ones used longest ago
    fresh = [m for m in reels if m["id"] not in used]
    old = sorted([m for m in reels if m["id"] in used], key=lambda m: used.index(m["id"]))
    return fresh + old


def download(url, dst):
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(dst, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)


def host_publicly(paths):
    """Put the variant files on an orphan 'media' branch of this (public) repo and
    return raw URLs: Meta applies trial_params only to standard (video_url) uploads."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        raise RuntimeError("GITHUB_REPOSITORY not set (run inside GitHub Actions)")
    tmp = ROOT / "work" / "media_branch"
    subprocess.run(["rm", "-rf", str(tmp)], check=True)
    tmp.mkdir(parents=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%S")
    names = []
    for p in paths:
        n = f"{stamp}_{pathlib.Path(p).name}"
        subprocess.run(["cp", str(p), str(tmp / n)], check=True)
        names.append(n)
    g = lambda *a: subprocess.run(["git", "-C", str(tmp), *a], check=True, stdout=subprocess.DEVNULL)
    g("init", "-q"); g("checkout", "-q", "-b", "media")
    g("config", "user.name", "reels-machine"); g("config", "user.email", "reels-machine@users.noreply.github.com")
    g("add", "-A"); g("commit", "-q", "-m", "media")
    url = subprocess.run(["git", "-C", str(ROOT), "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
    hdr = subprocess.run(["git", "-C", str(ROOT), "config", "--get-all", "http.https://github.com/.extraheader"], capture_output=True, text=True).stdout.strip()
    push = ["git", "-C", str(tmp)] + (["-c", f"http.https://github.com/.extraheader={hdr}"] if hdr else []) + ["push", "-q", "-f", url, "media"]
    subprocess.run(push, check=True)
    time.sleep(20)  # let raw.githubusercontent.com catch up
    return [f"https://raw.githubusercontent.com/{repo}/media/{n}" for n in names]


def publish_trial(cfg, token, video_url, caption):
    """Create a REELS container as a Trial Reel from a public video_url, wait, publish."""
    params = dict(media_type="REELS", video_url=video_url, caption=caption)
    if cfg.get("trial", True):
        params["trial_params"] = json.dumps({"graduation_strategy": cfg.get("graduation", "MANUAL")})
    else:
        params["share_to_feed"] = "false"
    c = api("POST", f"{cfg['ig_user_id']}/media", token, **params)
    cid = c["id"]
    for _ in range(60):  # wait for processing, up to ~10 min
        s = api("GET", cid, token, fields="status_code,status")
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") == "ERROR":
            raise RuntimeError(f"processing error: {s.get('status')}")
        time.sleep(10)
    p = api("POST", f"{cfg['ig_user_id']}/media_publish", token, creation_id=cid)
    return p["id"]


def main_scenes(proj, cfg, state, state_f, today, dry):
    """Original 3D reels from scripts.json: one per run, at most per_day a day, min_gap_h apart.
    Every script is new footage-free content, so Instagram has nothing to flag as a repeat."""
    import scenes
    bank = json.loads((proj / "scripts.json").read_text())
    done = [l for l in state.get("log", []) if l.get("media")]
    now = datetime.datetime.now(datetime.timezone.utc)
    if "--force" not in sys.argv and not dry:
        if sum(l["t"].startswith(today) for l in done) >= int(cfg.get("per_day", 2)):
            log("daily limit reached, skip"); return
        if done and (now - datetime.datetime.fromisoformat(done[-1]["t"])).total_seconds() < cfg.get("min_gap_h", 5) * 3600:
            log("too soon after the last one, skip"); return
        from zoneinfo import ZoneInfo
        h = now.astimezone(ZoneInfo(cfg.get("tz", "Europe/Kyiv"))).hour
        if not cfg.get("hour_from", 9) <= h < cfg.get("hour_to", 22):
            log("quiet hours, skip"); return
    used = state.setdefault("scripts_used", [])            # keyed by hook, so the bank can be edited freely
    key = lambda s: " ".join(s["hook"])
    fresh = [s for s in bank if key(s) not in used]
    if not fresh:
        log("BANK IS EMPTY: add new scripts to", proj / "scripts.json"); return   # never repost: repeats get no reach
    # alternate formats: do not show the same template twice in a row
    last_t = state.get("last_type"); sc = next((s for s in fresh if s["t"] != last_t), fresh[0])
    work = ROOT / "work" / proj.name; work.mkdir(parents=True, exist_ok=True)
    out = work / "scene.mp4"; seed = random.Random(key(sc) + today).randrange(1, 10 ** 6)
    scenes.make(sc, out, seed); log("made", sc["t"], "|", key(sc), "| left", len(fresh) - 1)
    if dry:
        return
    token = token_for(proj.name); cfg["ig_user_id"] = resolve_ig_id(cfg, token)
    url = host_publicly([out])[0]; cap = f"{sc['cap']}\n\n{cfg.get('hashtags', '')}".strip()[:2150]
    rec = {"src": "scene", "fmt": sc["t"], "hook": key(sc)}
    try:
        try:
            mid = publish_trial(cfg, token, url, cap)
        except Exception as e1:
            log("retry", e1); time.sleep(120); mid = publish_trial(cfg, token, url, cap)
        log("published", mid); rec["media"] = mid; used.append(key(sc)); state["last_type"] = sc["t"]
        state.setdefault("mine", []).append(mid)
    except Exception as e:
        log("FAILED", e); rec["error"] = str(e)[:300]
    rec["t"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    state["log"] = (state.get("log", []) + [rec])[-300:]
    state_f.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    if "error" in rec:
        sys.exit(1)


def main():
    proj = pathlib.Path(sys.argv[1])
    dry = "--dry-run" in sys.argv
    local_src = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--source=")), None)
    cfg = json.loads((proj / "config.json").read_text())
    hooks = [h.strip() for h in (proj / "hooks.txt").read_text().splitlines() if h.strip() and not h.startswith("#")]
    state_f = proj / "state.json"
    state = json.loads(state_f.read_text()) if state_f.exists() else {"used": [], "hook_i": 0, "log": []}
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    if cfg.get("mode") == "scenes":
        return main_scenes(proj, cfg, state, state_f, today, dry)
    if not local_src and "--force" not in sys.argv and any(l.get("media") and l["t"].startswith(today) for l in state.get("log", [])):
        log("already published today, skip"); return
    work = ROOT / "work" / proj.name
    work.mkdir(parents=True, exist_ok=True)

    if local_src:
        src = {"id": "local", "caption": cfg.get("default_caption", "")}
        src_path = pathlib.Path(local_src)
        token = None
    else:
        token = token_for(proj.name)
        cfg["ig_user_id"] = resolve_ig_id(cfg, token)
        state["_hooks"] = hooks
        cands = pick_source(cfg, token, state)
        state.pop("_hooks", None)
        if not cands:
            log("no reels found"); return

    n = int(next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--count=")), cfg.get("per_day", 3)))
    fmts = cfg.get("formats", ["full", "short", "punch_first", "zoom_fast", "title_card"])
    # one variant per DIFFERENT source reel (posting 5 cuts of one reel in an hour = "you already shared this")
    if local_src:
        plan = [(src, src_path)] * n
    else:
        plan = []
        for i, m in enumerate(cands[:n]):
            sp_ = work / f"src_{i}.mp4"; download(m["media_url"], sp_); plan.append((m, sp_))
            log("source", m.get("permalink"))
    outs = []
    for i, (s_, sp_) in enumerate(plan):
        k = fmts[(state.get("fmt_i", 0)) % len(fmts)]; state["fmt_i"] = state.get("fmt_i", 0) + 1
        hook = hooks[state["hook_i"] % len(hooks)]
        state["hook_i"] += 1
        out = work / f"v_{i}_{k}.mp4"
        variants.make(k, str(sp_), str(out), hook, cfg, str(ROOT), seed=f"{s_['id']}|{hook}|{today}")
        outs.append((k, hook, out, s_))
        log("made", k, "|", hook, "| src", s_["id"])

    urls = host_publicly([o for _, _, o, _ in outs]) if not dry else [None] * len(outs)
    for i, ((k, hook, out, src), vurl) in enumerate(zip(outs, urls)):
        base_cap = (src.get("caption") or cfg.get("default_caption", "")).strip()
        cap = f"{hook}\n\n{base_cap}"[:2150]
        if dry:
            log("DRY", k, out); continue
        try:
            try:
                mid = publish_trial(cfg, token, vurl, cap)
            except Exception as e1:  # Meta sometimes rejects an upload transiently: retry once
                log("retry", k, e1)
                time.sleep(180)
                mid = publish_trial(cfg, token, vurl, cap)
            log("published", k, mid)
            state.setdefault("mine", []).append(mid)
            state["log"].append({"t": datetime.datetime.now(datetime.timezone.utc).isoformat(), "src": src["id"], "fmt": k, "hook": hook, "media": mid})
        except Exception as e:  # keep going with other variants
            log("FAILED", k, e)
            state["log"].append({"t": datetime.datetime.now(datetime.timezone.utc).isoformat(), "src": src["id"], "fmt": k, "error": str(e)[:300]})
        if i < len(outs) - 1:
            time.sleep(int(cfg.get("gap_sec", 600)))

    for _, _, _, s_ in outs:
        if s_["id"] != "local":
            state["used"] = ([u for u in state["used"] if u != s_["id"]] + [s_["id"]])[-400:]
    state["log"] = state["log"][-300:]
    state_f.write_text(json.dumps(state, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
