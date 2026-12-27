#!/usr/bin/env python3
"""Check the finished film the way a picky editor would, and make a sheet of every shot to look at.

  python3 qa.py WORK [--draft]      -> WORK/qa.json, WORK/sheets/film_*.jpg, prints PASS / WARN lines
"""
import argparse
from pathlib import Path
import cv2
import numpy as np
from common import die, frames, load_json, probe, save_json
from stabilize import pair_motion, shake_level


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("work"); ap.add_argument("--draft", action="store_true"); a = ap.parse_args(); K = Path(a.work)
    film = K / ("draft.mp4" if a.draft else "final.mp4")
    if not film.exists(): die(f"{film} is missing: run sound.py first")
    edl, music, rep = load_json(K / "edl.json"), load_json(K / "music.json"), load_json(K / "render_report.json", []); i = probe(film); S = edl["shots"]; fps = edl["format"]["fps"]; out = []
    say = lambda ok, name, txt: out.append(dict(ok=bool(ok), check=name, detail=txt))
    want = sum(s["frames"] for s in S); say(abs(i["duration"] - want / fps) < .12, "length", f"{i['duration']:.2f}s, planned {want / fps:.2f}s, {i['width']}x{i['height']} {i['fps']:g} fps, sound: {i['has_audio']}")
    # every planned cut against the beat grid (half beats count)
    b = np.array([x["t"] for x in music["beats"]]) - edl["song"]["start"]; grid = np.sort(np.concatenate([b, (b[:-1] + b[1:]) / 2])); cuts = np.cumsum([0] + [s["frames"] for s in S])[1:-1]
    e = np.array([(c / fps - grid[np.argmin(abs(grid - c / fps))]) * 1000 for c in cuts]) if len(cuts) else np.zeros(1); off = [int(k + 2) for k in np.flatnonzero((e > 25) | (e < -1000 / fps - 25))]
    say(len(off) <= .1 * len(cuts), "cuts on the beat", f"median {np.median(np.abs(e)):.0f} ms from the beat; off the grid: shots {off or 'none'}")
    w, h = i["width"], i["height"]; q = 270 / min(w, h); tw, th = int(w * q / 2) * 2, int(h * q / 2) * 2; prev = pg = None; steps, rough = [], []; starts0 = np.cumsum([0] + [s["frames"] for s in S]); diff, lum, edge, p1, p99 = [], [], [], [], []; keep = {}; marks = {}; c0 = 0
    for s in S:
        for k, u in enumerate((.12, .5, .9)): marks[c0 + int(u * (s["frames"] - 1))] = (s["n"] if "n" in s else 0, k)
        c0 += s["frames"]
    for k, f in enumerate(frames(film, tw, th, info=i)):
        g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY); lum.append(g.mean()); diff.append(255 if prev is None else np.abs(g.astype(np.int16) - prev).mean()); prev = g.astype(np.int16)
        rough.append(float(np.abs(np.diff(g.astype(np.int16), axis=0)).mean()))
        steps.append(np.zeros(4) if pg is None else pair_motion(pg, g)[0]); pg = g
        inner = g[th // 4:-th // 4, tw // 4:-tw // 4].mean(); edge.append(inner > 18 and min(g[:, :2].max(), g[:, -2:].max(), 255 if edl["look"].get("letterbox") else min(g[:2].max(), g[-2:].max())) < 14); x = np.percentile(g[::3, ::3], [1, 99]); p1.append(x[0]); p99.append(x[1])
        if k in marks: keep[k] = f.copy()
    diff, lum = np.array(diff), np.array(lum); n = len(lum)
    say(n >= want - 2, "all frames there", f"{n} of {want}")
    fo = int(fps * .5); blk = np.flatnonzero(lum[:-fo] < 5); dip = any(s.get("transition") == "dip" for s in S); say(len(blk) == 0 or dip, "no black frames", f"{len(blk)} found" + (f" at {blk[0] / fps:.2f}s" if len(blk) else ""))
    ed = np.convolve(np.array(edge, int), np.ones(4, int), "valid"); say(not (ed == 4).any(), "no black borders", f"{int((ed == 4).sum())} stretches")
    odd = []                                                 # a picture that suddenly breaks: detail or brightness jumps for a few frames inside one shot
    for k in range(len(S)):
        x, y = starts0[k] + 8, starts0[k + 1] - 7
        if y - x > 5:
            e1 = np.array(rough[x:y]); d1 = np.abs(np.diff(e1)); md = np.median(e1)
            if (d1 > .45 * md + 1.5).any(): odd.append(k + 1)
    say(not odd, "no glitches", f"picture breaks up in shots {odd or 'none'}")
    grain = edl["look"].get("grain", 0); dup = np.flatnonzero(diff[:-fo] < (.55 if grain else .02)); starts = np.cumsum([0] + [s["frames"] for s in S]); fro = {}
    for d in dup: k = int(np.searchsorted(starts, d, "right")); fro[k] = fro.get(k, 0) + 1
    fro = {k: v for k, v in fro.items() if k <= len(S) and v > .35 * S[k - 1]["frames"]}; say(not fro, "motion is fluid", "repeated or frozen frames in shots " + str(sorted(fro)) if fro else "no frozen stretches")
    shake = {}                                               # measured on the finished picture, away from designed movement
    for k, s in enumerate(S):
        if set(s.get("fx", [])) & {"impact", "punch"} or isinstance(s["speed"], list): continue
        x, y = starts[k] + (6 if s["transition"] != "cut" else 1), starts[k + 1] - (6 if k + 1 < len(S) and S[k + 1]["transition"] != "cut" else 1)
        if y - x > 9: shake[k + 1] = shake_level(np.array(steps[x:y]), fps, tw)
    before = {r["n"]: r["shake_before"] for r in rep}; was = [k for k in shake if before.get(k, 0) > .05]; bad = [k for k, v in shake.items() if before.get(k, 0) > .05 and v > max(.10, .6 * before[k])]
    fixed = [r for r in rep if r["shake_before"] > .05]
    txt = f"{len(fixed)} shaky shots steadied, worst {max(r['shake_before'] for r in fixed):.2f} % of width before; " if fixed else "no shaky shots; "
    if was: txt += f"measured again in the film on {len(was)} of them: {np.mean([before[k] for k in was]):.3f} -> {np.mean([shake[k] for k in was]):.3f}; "
    say(not bad, "steady", txt + f"still unsteady: {bad or 'none'}")
    soft = [r["n"] for r in rep if r["upscale"] > 2.75]; say(len(soft) <= .25 * len(S), "sharp enough", f"{len(soft)} of {len(S)} shots enlarged more than 2.75x" + (": low-resolution source, consider --format 9x16-hd or 16:9" if len(soft) > .25 * len(S) else ""))
    ml = [lum[x:y][int(.3 * (y - x)):].mean() / 255 for x, y in zip(starts[:-1], starts[1:]) if y <= n]; j = [k + 2 for k in range(len(ml) - 1) if abs(ml[k + 1] - ml[k]) > .30]; say(len(j) <= .15 * len(S), "shots match", f"big brightness jumps into shots {j or 'none'}")
    dark, hot = float(np.mean(np.array(p99) < 120)), float(np.mean(np.array(p1) > 70)); say(dark < .15 and hot < .15, "contrast", f"{dark * 100:.0f}% of frames murky, {hot * 100:.0f}% washed out")
    seq = [s["clip"] for s in S]; same = [k + 2 for k in range(len(seq) - 1) if seq[k] == seq[k + 1]]; say(not same, "no jump cuts", f"same clip back to back into shots {same or 'none'}")
    fl = [k for k, s in enumerate(S) if s.get("transition") == "flash"]; ft = [starts[k] / fps for k in fl]; say(all(y - x >= 1 for x, y in zip(ft, ft[1:])), "safe flashes", f"{len(fl)} flashes, never closer than 1 s")
    if i["has_audio"]: from sound import loudness; I, tp = loudness(film); say(-16 <= I <= -12.5 and tp <= -.3, "loudness", f"{I:.1f} LUFS, peak {tp:.1f} dBTP")
    from PIL import Image, ImageDraw
    ks = sorted(keep); sh = K / "sheets"; sh.mkdir(exist_ok=True); [x.unlink() for x in sh.glob("film_*.jpg")]; cell = int(150 * tw / th) if th > tw else 250; ch = int(cell * th / tw); cols = 4 if th > tw else 2; per = cols * (5 if th > tw else 7); shots = {}
    for k in ks: shots.setdefault(marks[k][0], []).append((marks[k][1], k))
    ids = sorted(shots); files = []
    if th > tw: cell, ch = 122, int(122 * th / tw)
    for p in range(0, len(ids), per):
        part = ids[p:p + per]; rows = -(-len(part) // cols); bw = 3 * cell + 14; im = Image.new("RGB", (cols * bw + 6, rows * (ch + 24) + 6), "#15171b"); d = ImageDraw.Draw(im)
        for m, s in enumerate(part):
            x, y = 6 + (m % cols) * bw, 4 + (m // cols) * (ch + 24)
            for t, k in shots[s]: im.paste(Image.fromarray(cv2.resize(keep[k], (cell, ch), interpolation=cv2.INTER_AREA)), (x + t * (cell + 2), y))
            e2 = S[s - 1]; d.text((x, y + ch + 4), f"{s}  {starts[s - 1] / fps:.1f}s {e2['frames'] / fps:.1f}s {e2.get('moment', e2['clip'])} {e2['transition'] if e2['transition'] != 'cut' else ''}", fill="#ffd166")
        fn = sh / f"film_{p // per + 1:02d}.jpg"; im.save(fn, quality=90); files.append(str(fn))
    save_json(K / "qa.json", out)
    for o in out: print(("PASS  " if o["ok"] else "WARN  ") + f"{o['check']}: {o['detail']}")
    print("LOOK at: " + ", ".join(files))


if __name__ == "__main__":
    main()
