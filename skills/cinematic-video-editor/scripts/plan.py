#!/usr/bin/env python3
"""Turn the song and the footage into a cut list (WORK/edl.json) that you then refine by hand.

  python3 plan.py WORK --format 9x16 --style energy --look teal-orange [--window 1] [--order free|chrono]
WORK/notes.json (optional, written by you after looking at the sheets) steers the choice:
  {"C03-2": {"rank": 5, "role": "hero", "why": "jump at sunset"}, "C01-1": {"role": "skip"}}
rank 0-5 (3 = normal). role: hook (first shot), hero (on the drop), closer (last shot), skip.
focus: [x, y] 0..1 = what must stay in the crop, e.g. "focus": [0.2, 0.5]. Clip ids ("C03") work too, for skip and focus.
"""
import argparse
from pathlib import Path
import numpy as np
from common import FORMATS, die, load_json, save_json

# target shot length in seconds for low / mid / high energy, share of cuts that get a designed transition
STYLES = {"hype": ((1.7, 1.0, .55), .26), "energy": ((2.1, 1.25, .75), .20), "travel": ((2.6, 1.6, .95), .16),
          "cinematic": ((3.6, 2.4, 1.4), .12), "calm": ((5.0, 3.6, 2.6), .10)}
PATTERNS = {"high": [[2, 1, 1, 1, 1, 2], [1, 1, 2, 2, .5, .5, 1], [2, 2, 1, 1, 1, 1], [1, 1, 1, 1, 2, .5, .5, 1]],
            "mid": [[2, 1, 1], [1, 1, 2], [1, 1, 1, 1]], "low": [[1, 1], [1, 1, 1, 1]]}
MEAN = {"high": 1.25, "mid": 1.25, "low": 1.0}


def beat_time(beats, i):
    j = int(np.floor(i)); f = i - j
    if j + 1 >= len(beats): return beats[-1]
    return beats[j] * (1 - f) + beats[j + 1] * f


def slots(m, win, style, stretch, rng):
    """Cut points on the beat grid inside the chosen window."""
    B = [b for b in m["beats"] if win["start"] - .02 <= b["t"] < win["end"] - .02]; T = [b["t"] for b in B] + [win["end"]]
    per = 60 / m["bpm"]; n = len(B); bpb = m["beats_per_bar"]; tgt = [x * stretch for x in STYLES[style][0]]
    sec_at = lambda t: next((s for s in m["sections"] if s["start"] - .05 <= t < s["end"] - .05), m["sections"][-1])
    marks = sorted({int(np.argmin(np.abs(np.array(T) - s["start"]))) for s in m["sections"] if win["start"] + .3 < s["start"] < win["end"] - .3}
                   | {int(np.argmin(np.abs(np.array(T) - d["t"]))) for d in m["drops"] if win["start"] + .3 < d["t"] < win["end"] - .3} | {n})
    drops = {int(np.argmin(np.abs(np.array(T) - d["t"]))): d["strength"] for d in m["drops"] if win["start"] - .1 < d["t"] < win["end"] - .3}
    out, i, q = [], 0.0, []
    while i < n - 1e-6:
        nxt = next(k for k in marks if k > i + 1e-6); s = sec_at(T[int(i)] + .02); lv = s["level"]
        ts = tgt[{"low": 0, "mid": 1, "high": 2}[lv]]
        unit = min([.5, 1, 2, 4, 8], key=lambda u: abs(np.log(u * per * MEAN[lv] / ts)))
        before_drop = nxt in drops and nxt - i <= bpb and i > 0
        if i in drops:                                   # hero shot breathes on the drop
            L = max(unit * 2, np.ceil(1.25 * stretch / per) if style != "hype" else unit * 2); q = []
        elif before_drop and stretch < 1.6 and style in ("hype", "energy", "travel"):   # accelerate into the drop
            left = nxt - i; L = max(min(unit, left / 2), .5) if left > .5 else left
            if L * per < .24: L = min(left, 1)
        else:
            if not q: q = list(PATTERNS[lv][rng.integers(len(PATTERNS[lv]))])
            L = q.pop(0) * unit
            if L * per < .28: L = max(1 if per >= .28 else 2, L); q = q[1:]
        left = nxt - i
        if L > left or left - L < .28 / per: L = left    # never leave a sliver, never cut across a drop or section
        L = max(L, .5); t0, t1 = beat_time(T, i), beat_time(T, min(i + L, n))
        e = float(np.mean([b["energy"] for b in B[int(i):max(int(np.ceil(i + L)), int(i) + 1)]]))
        out.append(dict(t0=t0, t1=t1, beats=float(L), beat=float(i), level=lv, energy=e, drop=drops.get(int(i), 0) if i == int(i) else 0,
                        section_start=int(i) in marks and i == int(i), down=bool(i == int(i) and B[int(i)]["down"]))); i += L
    # hold the last picture: merge a very short ending
    while len(out) > 3 and out[-1]["t1"] - out[-1]["t0"] < 0.9 * tgt[1] and not out[-1]["drop"]:
        b = out.pop(); out[-1]["t1"] = b["t1"]; out[-1]["beats"] += b["beats"]
    return out, per


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("work"); ap.add_argument("--format", default="9x16", choices=FORMATS)
    ap.add_argument("--style", default="energy", choices=STYLES); ap.add_argument("--look", default="teal-orange")
    ap.add_argument("--window", type=int, default=1); ap.add_argument("--fps", type=float, default=0); ap.add_argument("--order", default="free", choices=["free", "chrono"])
    ap.add_argument("--seed", type=int, default=3); ap.add_argument("--pace", type=float, default=1.0, help=">1 = longer shots"); a = ap.parse_args()
    W = Path(a.work); m, F, notes = load_json(W / "music.json"), load_json(W / "footage.json"), load_json(W / "notes.json", {})
    if not m or not F: die("run music.py and footage.py first")
    clips = {c["id"]: c for c in F["clips"]}; rng = np.random.default_rng(a.seed)
    M = [dict(q, clip=c["id"], fps=c["info"]["fps"]) for c in F["clips"] for q in c["moments"] if notes.get(q["id"], {}).get("role") != "skip"
         and notes.get(c["id"], {}).get("role") != "skip"]
    if not M: die("no usable moments left")
    act = np.array([q["action"] for q in M]); intr = np.array([q["interest"] for q in M])
    pr = lambda x, v: float((x < v).mean() * .5 + (x <= v).mean() * .5)
    for q in M:
        k = notes.get(q["id"], {}); q["a"] = pr(act, q["action"]); q["rank"] = k.get("rank", 3); q["role"] = k.get("role", "")
        q["base"] = .55 * pr(intr, q["interest"]) + .30 * (q["rank"] - 3) + .15 * q["quality"] - .8 * max(0, q["shake"] - .3)
    win = m["windows"][min(a.window, len(m["windows"])) - 1]
    # not enough footage for the pace? lengthen shots instead of repeating pictures
    seg_of = {}
    for c in F["clips"]:
        cut = [0] + c["cuts"] + [c["info"]["duration"]]
        for q in c["moments"]: seg_of[q["id"]] = next(((x + (.04 if x else 0), y - .08) for x, y in zip(cut[:-1], cut[1:]) if x - .05 <= q["start"] < y), (0, c["info"]["duration"] - .08))
    stretch = a.pace
    for _ in range(12):
        S, per = slots(m, win, a.style, stretch, np.random.default_rng(a.seed))
        if len(S) <= max(3, 1.35 * len(M)): break
        stretch *= 1.15
    # output frame rate: what most of the footage already is, so motion stays smooth
    if a.fps: fps = a.fps
    else:
        w = {}
        for q in M: f = min([24, 25, 30], key=lambda r: abs(np.log2(q["fps"] / r) - round(np.log2(q["fps"] / r)))); w[f] = w.get(f, 0) + 1
        fps = max(w, key=lambda k: w[k])
    # reserve the strongest pictures for the places that matter
    order = sorted(M, key=lambda q: -(q["base"] + .25 * q["a"])); by_role = lambda r: [q for q in order if q["role"] == r]
    di = sorted([i for i, s in enumerate(S) if s["drop"]], key=lambda i: -S[i]["drop"]); fixed = {}
    def reserve(i, pool, avoid=()):
        for q in pool:
            if q["id"] not in [x["id"] for x in fixed.values()] and q["clip"] not in avoid: fixed[i] = q; return
    if by_role("hook"): fixed[0] = by_role("hook")[0]
    if by_role("closer"): fixed[len(S) - 1] = by_role("closer")[0]
    general = sorted([q for q in order if q["role"] in ("", "hero")], key=lambda q: -(q["base"] + .5 * q["a"]))
    for i in di[:3]: reserve(i, by_role("hero") + general)
    if 0 not in fixed: reserve(0, general, [fixed[di[0]]["clip"]] if di else [])
    if len(S) - 1 not in fixed: reserve(len(S) - 1, sorted(general, key=lambda q: -(q["base"] - .5 * q["a"])), [fixed[k]["clip"] for k in fixed])
    held = {q["id"]: i for i, q in fixed.items()}

    used, shots, uses = {c: [] for c in clips}, [], {}
    hits = lambda s: a.style in ("hype", "energy", "travel") and s["drop"] > .3 or a.style == "cinematic" and s["drop"] > .6      # soft music gets no flash
    share = STYLES[a.style][1]; since = 9; f_at = lambda t: int(np.floor((t - win["start"]) * fps + 0.15)); npan = 0
    span = max(1e-6, sum(c["info"]["duration"] for c in F["clips"])); cum = 0; order_pos = {}
    for c in F["clips"]:
        for q in c["moments"]: order_pos[q["id"]] = (cum + q["start"]) / span
        cum += c["info"]["duration"]
    for i, s in enumerate(S):
        n = f_at(s["t1"]) - f_at(s["t0"]); dur = n / fps; best = None
        for q in ([fixed[i]] if i in fixed else M):
            if i not in fixed and held.get(q["id"], i) != i: continue
            lo, hi = seg_of[q["id"]]; sf = q["fps"]
            fast_src = sf >= 47; slow_ok = fast_src and (s["level"] == "low" or s["drop"] or s["energy"] < .45)
            slow = round(max(fps / sf, .4), 4); speed = slow if slow_ok else 1.0
            ramp = None
            if s["drop"] and fast_src and dur > .9: ramp = [[0, 1.0], [.18, 1.0], [.34, slow], [1, slow]]
            elif not slow_ok and s["level"] == "high" and q["cam_speed"] > .12 and dur > .55: ramp = [[0, 2.2], [.4, 1.0], [1, 1.0]]
            mean = sum((r1[0] - r0[0]) * (r0[1] + r1[1]) / 2 for r0, r1 in zip(ramp, ramp[1:])) if ramp else speed
            need = dur * mean + 2 / sf
            if need > hi - lo: continue
            lead = min(per * .98, dur * .45) * (ramp[0][1] if ramp else speed)             # action peak lands on a beat
            x = float(np.clip(q["peak"] - lead, lo, hi - need)); reuse = 0
            if s["drop"] or s["beats"] * per > 1.0: x = float(np.clip(min(x, q["peak"] - .1), lo, hi - need))
            for u0, u1 in used[q["clip"]]: reuse = max(reuse, min(x + need, u1) - max(x, u0))
            if reuse > .05:                                                              # slide to an unused part of the same take
                opts = [y for u0, u1 in used[q["clip"]] for y in (u1 + .05, u0 - need - .05) if lo <= y <= hi - need
                        and abs(y - q["start"]) < 2.2 and all(min(y + need, v1) - max(y, v0) <= .03 for v0, v1 in used[q["clip"]])]
                if opts: x = min(opts, key=lambda y: abs(y - x)); reuse = .02
            sc = q["base"] + .45 * (1 - abs(q["a"] - np.clip(s["energy"] * 1.2, 0, 1))) - 1.3 * (reuse > .05) - .55 * uses.get(q["id"], 0) - .12 * uses.get(q["clip"], 0)
            for back, pen in ((1, 1.6), (2, .45), (3, .2)):
                if len(shots) >= back and shots[-back]["clip"] == q["clip"]: sc -= pen
            if shots and abs(shots[-1]["_q"]["light"] - q["light"]) > .35: sc -= .10
            if a.order == "chrono": sc -= 3.0 * abs(order_pos[q["id"]] - i / max(1, len(S) - 1))
            if i + 1 in fixed and fixed[i + 1]["clip"] == q["clip"]: sc -= .8
            sc += rng.uniform(0, .04)
            if best is None or sc > best[0]: best = (sc, q, x, ramp or speed, need)
        if best is None:                                  # every take is shorter than this slot: slow the longest one down
            q = max(M, key=lambda q: seg_of[q["id"]][1] - seg_of[q["id"]][0] - 2 * (bool(shots) and shots[-1]["clip"] == q["clip"])); lo, hi = seg_of[q["id"]]
            best = (0, q, lo, round(max(.35, (hi - lo - .1) / dur), 3), hi - lo)
        _, q, x, sp, need = best; used[q["clip"]].append((x, x + need)); uses[q["id"]] = uses.get(q["id"], 0) + 1; uses[q["clip"]] = uses.get(q["clip"], 0) + 1
        prev = shots[-1]["_q"] if shots else None; tr, fx = "cut", []; since += 1
        if i:
            if s["drop"] and hits(s): tr = "flash"; since = 0
            elif since >= 1 / share and dur > .4 and shots[-1]["frames"] / fps > .4:
                pan = prev["camera"] if prev["camera"].startswith("pan") else q["camera"]
                if s["level"] == "low" or a.style == "calm": tr = "dissolve" if min(dur, shots[-1]["frames"] / fps) > 1.6 else "cut"
                elif pan.startswith("pan"): tr = "whip-right" if pan == "pan-right" else "whip-left"
                elif s["section_start"] or s["down"]: tr = "zoom" if npan % 2 == 0 else "whip-left"; npan += 1
                if tr != "cut": since = 0
        if s["drop"] and hits(s): fx.append("impact")
        if q["camera"] == "static" and not s["drop"]:
            if s["level"] == "high" and s["beats"] * per > .8 and i % 2: fx.append("punch")
            elif dur > .7: fx.append("pull-out" if i % 3 == 2 else "push-in")
        shots.append(dict(n=i + 1, clip=q["clip"], moment=q["id"], src_in=round(x, 3), frame=f_at(s["t0"]), frames=n, speed=sp, transition=tr, fx=fx,
                          stabilize=1.0, reframe=notes.get(q["id"], {}).get("focus") or notes.get(q["clip"], {}).get("focus") or "auto", exposure=0, temp=0, level=s["level"], beats=s["beats"], _q=q))
    for s in shots: s.pop("_q")
    w, h = FORMATS[a.format]; total = shots[-1]["frame"] + shots[-1]["frames"]
    edl = dict(format=dict(name=a.format, w=w, h=h, fps=fps), song=dict(path=m["song"], start=round(win["start"], 4), seconds=round(total / fps, 4), bpm=m["bpm"]),
               look=dict(name=a.look, strength=.8, match=.7, grain=.35, vignette=.25, glow=.2, sharpen=.35, letterbox=0),
               sound=dict(sfx=.5, fade_in=.02, fade_out=.6), titles=[], inputs={c["id"]: "auto" for c in F["clips"] if c["id"] in {s["clip"] for s in shots}}, shots=shots)
    save_json(W / "edl.json", edl)
    print(f"{a.format} {fps:g} fps, {total / fps:.1f}s, {len(shots)} shots, average {total / fps / len(shots):.2f}s, style {a.style}, shots lengthened x{stretch / a.pace:.2f} to fit the footage" )
    good = sum(q["end"] - q["start"] for q in M); film = total / fps
    if film > 1.1 * good: print(f"TIP: only {good:.0f}s of usable footage for a {film:.0f}s film, so pictures will repeat. Ask for more clips, or run music.py again with --seconds {max(6, int(good * .8))}.")
    for s in shots:
        sp = s["speed"] if not isinstance(s["speed"], list) else "ramp"
        print(f" {s['n']:3} {s['frame'] / fps:6.2f}s {s['frames'] / fps:4.2f}s {s['level']:4} {s['moment']:7} in {s['src_in']:6.2f} x{sp} {s['transition'] if s['transition'] != 'cut' else '':10} {' '.join(s['fx'])}")


if __name__ == "__main__":
    main()
