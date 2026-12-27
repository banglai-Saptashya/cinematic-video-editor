#!/usr/bin/env python3
"""Watch the raw footage: find the usable moments, measure shake/sharpness/light/motion, make sheets to look at.

  python3 footage.py --out WORK CLIP_OR_FOLDER [more...] [--moment 2.6] [--per-clip 8]
Writes WORK/footage.json and WORK/sheets/moments_*.jpg. Every moment has an id like C03-2.
Results are cached per file, so adding clips later is cheap.
"""
import argparse, hashlib
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import cv2
import numpy as np
try: cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
except Exception: pass
from common import CACHE, die, filter_path, fit, frames, list_videos, load_json, probe, save_json
from stabilize import exact_corrections, gauss, helps, jitter, pair_motion, shake_level, smooth_path

VERSION = 101


def scan(path):
    """One decode pass at small size. Returns per-frame measurements at <=30 fps."""
    info = probe(path)
    if "width" not in info or info["duration"] < 0.4: return None
    w, h = fit(info["width"], info["height"], 512); af = min(info["fps"], 30.0)
    R = []; prev = prevs = None; tiny = []; tw, th = fit(w, h, 160)
    kw = {}
    if info["hdr"]:                                   # same tone map as the final grade, so exposure numbers mean something
        import color
        lut = CACHE / f"{info['hdr']}.cube"; CACHE.mkdir(parents=True, exist_ok=True)
        color.write_cube(lut, info["hdr"]); kw["vf_extra"] = f"format=gbrp10le,lut3d=file='{filter_path(lut)}'"
    for i, f in enumerate(frames(path, w, h, fps=af, info=info, **kw)):
        g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY); sm = cv2.resize(f, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32)
        lap = cv2.Laplacian(g, cv2.CV_16S, ksize=1); sharp = float(np.percentile(np.abs(lap[::2, ::2]), 98))
        mv, inl, act, cx, cy, cd = np.zeros(4), 1.0, 0.0, .5, .5, 0.0
        if prev is not None:
            cd = float(np.abs(sm - prevs).mean())
            mv, inl = pair_motion(prev, g)
            c, s = np.cos(mv[2]) * np.exp(mv[3]), np.sin(mv[2]) * np.exp(mv[3])
            M = np.float32([[c, -s, mv[0] + w / 2 - c * w / 2 + s * h / 2], [s, c, mv[1] + h / 2 - s * w / 2 - c * h / 2]])
            d = cv2.absdiff(cv2.warpAffine(prev, M, (w, h), borderMode=cv2.BORDER_REPLICATE), g)
            d = cv2.threshold(cv2.blur(d, (5, 5))[6:-6, 6:-6], 7, 0, cv2.THRESH_TOZERO)[1]
            act = float(d.mean())                      # what moves apart from the camera
            m = cv2.moments(d)
            if m["m00"] > 0: cx, cy = (m["m10"] / m["m00"] + 6) / w, (m["m01"] / m["m00"] + 6) / h
        mx, mn = sm.max(2), sm.min(2); sat = float(((mx - mn) / np.maximum(mx, 1)).mean())
        lo, md, hi = np.percentile(g[::3, ::3], [2, 50, 98]) / 255
        clip = float((g[::3, ::3] > 252).mean())
        R.append([sharp, md, lo, hi, clip, sat, *mv, inl, act, cx, cy, cd])
        prev, prevs = g, sm; tiny.append(cv2.resize(g, (tw, th), interpolation=cv2.INTER_AREA))
    if len(R) < 8: return None
    R = np.array(R, np.float32); c = int(2 * af)
    for x in range(0, len(R), c):                         # was it really the camera? (see stabilize.helps)
        y = min(len(R), x + c)
        if y - x < 10: continue
        st = R[x:y, 6:10].astype(float); st[0] = 0; d = smooth_path(st, af, w, h)
        if np.any(d) and not helps(tiny[x:y], exact_corrections(st, d, w, h)[0], w / tw)[0]: R[x:y, 6:10] = 0
    return info, af, (w, h), R


def find_cuts(cd, af):
    """Cuts already inside the file (screen recordings, edited exports): spikes against their neighbourhood."""
    out = []
    for i in range(2, len(cd) - 2):
        a = np.concatenate([cd[max(1, i - 6):i], cd[i + 1:i + 7]])
        if cd[i] > 14 and cd[i] > 3.2 * (np.median(a) + 1.0) and cd[i] >= a.max() * 1.6 and (not out or i - out[-1] > 0.3 * af): out.append(i)
    return out


def camera_words(steps, af, w):
    v = steps.mean(0) * af; vx, vy, z = v[0] / w, v[1] / w, v[3]
    if abs(z) > 0.05 and abs(z) > 0.6 * max(abs(vx), abs(vy)): return "push-in" if z > 0 else "pull-out"
    if max(abs(vx), abs(vy)) < 0.03: return "static"
    if abs(vx) >= abs(vy): return "pan-right" if vx < 0 else "pan-left"      # picture moves opposite to the camera
    return "tilt-down" if vy < 0 else "tilt-up"


def clip_report(args):
    """One bad file must never stop the edit."""
    try: return analyse_clip(args) or "too short, or no picture in it"
    except Exception as e: return "unreadable: " + str(e).strip().splitlines()[-1][-160:]


def analyse_clip(args):
    path, cid, moment, per_clip = args
    s = scan(path)
    if s is None: return None
    info, af, (w, h), R = s
    sharp, md, lo, hi, clipped, sat = R[:, :6].T; steps = R[:, 6:10]; act = R[:, 11]; cd = R[:, 14]
    cuts = find_cuts(cd, af); steps[cuts] = 0; act = act.copy(); act[cuts] = 0
    n = len(R); segs = list(zip([0] + cuts, cuts + [n]))
    sref = max(np.percentile(sharp, 90), 1e-3)
    # per-frame quality
    sq = np.clip((gauss(sharp, .1 * af) / sref - 0.45) / 0.4, 0, 1)
    eq = np.clip(1 - 2.2 * np.abs(gauss(md, .2 * af) - 0.45) / 0.55, 0.15, 1) * np.clip(1 - 5 * np.maximum(clipped - 0.04, 0), 0.4, 1)
    hf = jitter(np.cumsum(steps, 0), af)
    jit = np.sqrt(gauss(hf[:, 0] ** 2 + hf[:, 1] ** 2 + (hf[:, 2] * w * .35) ** 2, .4 * af)) / w * 100
    kq = np.clip(1.15 - jit / 1.1, 0.05, 1)
    a_s = gauss(act, .15 * af)
    moments = []
    for a, b in segs:
        a2, b2 = a + (1 if a else 0), b - (1 if b < n else 0)
        L = int(min(moment * af, b2 - a2))
        if L < 0.45 * af: continue
        if a2 == 0 and b2 - a2 > 3 * af: a2 += int(.35 * af)                   # button-press wobble at both ends
        if b2 == n and b2 - a2 > 3 * af: b2 -= int(.45 * af)
        q = sq * (0.4 + 0.6 * eq) * kq
        ar = a_s / (np.percentile(a_s[a2:b2], 95) + 1e-6)
        interest = q * (0.6 + 0.4 * np.clip(ar, 0, 1))
        ci = np.concatenate([[0], np.cumsum(interest)]); taken = []
        starts = np.arange(a2, b2 - L + 1, max(1, int(af / 6)))
        want = int(np.clip(round((b2 - a2) / af / (moment * 1.3)), 1, per_clip))
        val = {int(x): (ci[x + L] - ci[x]) / L for x in starts}
        for x in sorted(val, key=lambda k: -val[k]):
            if len(taken) >= want: break
            if all(abs(x - y) >= L * 0.9 for y in taken): taken.append(x)
        for x in taken:
            sl = slice(x, x + L); st = steps[sl]; pk = x + int(np.argmax(a_s[sl][int(.1 * L):max(int(.9 * L), 1)])) + int(.1 * L)
            moments.append(dict(start=round(x / af, 3), end=round((x + L) / af, 3), peak=round(pk / af, 3),
                quality=round(float(q[sl].mean()), 3), sharp=round(float(sharp[sl].mean()), 1), focus=round(float(sq[sl].mean()), 2),
                light=round(float(md[sl].mean()), 2), clipped=round(float(clipped[sl].mean()), 3), sat=round(float(sat[sl].mean()), 2),
                shake=round(shake_level(st, af, w), 2), action=round(float(a_s[sl].mean()), 3), camera=camera_words(st, af, w),
                cam_speed=round(float(np.hypot(*(st[:, :2].mean(0) * af / w))), 3), interest=round(float(val[x]), 3)))
    moments.sort(key=lambda m: m["start"])
    for i, m in enumerate(moments): m["id"] = f"{cid}-{i + 1}"
    # subject track for reframing: where the movement is, pulled towards the centre. "focus" in notes.json overrides it
    tt = np.arange(0, n, max(1, int(af / 5))); track = []
    ax, ay, aw = gauss(R[:, 12] * act, .5 * af), gauss(R[:, 13] * act, .5 * af), gauss(act, .5 * af)
    for i in tt:
        k = float(np.clip(aw[i], 0, .75)) if aw[i] > .05 else 0.0; u = (ax[i] / aw[i], ay[i] / aw[i]) if k else (.5, .5)
        track.append([round(i / af, 2), round(float(.5 + k * (u[0] - .5)), 3), round(float(.5 + k * (u[1] - .5)), 3)])
    warn = []
    if info["hdr"]: warn.append(f"HDR ({info['hdr'].upper()}): tone-mapped automatically")
    black, white, s_med = np.percentile(lo, 30), np.percentile(hi, 70), float(np.median(sat))
    if not info["hdr"] and black > 0.10 and white < 0.82 and s_med < 0.22: warn.append("looks like LOG footage: set input in the cut list (see references/color.md)")
    if not info["hdr"] and "2020" in info["color_primaries"]: warn.append("wide-gamut file without an HDR tag: probably Apple Log or another log profile")
    if min(info["width"], info["height"]) < 720: warn.append(f"low resolution {info['width']}x{info['height']}")
    if info["vfr"]: warn.append("variable frame rate: converted to constant")
    if np.median(jit) > .45: warn.append("very shaky: prefer the calmer moments")
    if cuts: warn.append(f"{len(cuts)} cuts already inside this file")
    return dict(id=cid, file=Path(path).name, info=info, shake=round(float(np.median(jit)), 2), cuts=[round(c / af, 3) for c in cuts],
                warnings=warn, moments=moments, track=track)


def sheet(clips, out, rows=10):
    from PIL import Image, ImageDraw
    ms = [(c, m) for c in clips for m in c["moments"]]; files = []
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("moments_*.jpg"): old.unlink()
    TH = 150
    for p in range(0, len(ms), rows * 2):
        part = ms[p:p + rows * 2]; r = (len(part) + 1) // 2
        W = 1540; im = Image.new("RGB", (W, r * (TH + 42) + 8), "#15171b"); d = ImageDraw.Draw(im)
        for k, (c, m) in enumerate(part):
            x0, y0 = 8 + (k % 2) * 768, 6 + (k // 2) * (TH + 42); i = c["info"]
            tw = min(248, int(TH * i["width"] / i["height"])); th = int(tw * i["height"] / i["width"])
            for j, t in enumerate([m["start"] + .05, m["peak"], m["end"] - .1]):
                fr = next(iter(frames(c["info"]["path"], tw // 2 * 2, th // 2 * 2, start=max(0, t), dur=.3, info=i)), None)
                if fr is not None: im.paste(Image.fromarray(fr), (x0 + j * (tw + 4), y0))
            d.text((x0, y0 + TH + 3), f"{m['id']}  {m['start']:.1f}-{m['end']:.1f}s peak {m['peak']:.1f}  {c['file'][:26]}", fill="#ffd166")
            d.text((x0, y0 + TH + 17), f"q {m['quality']:.2f} shake {m['shake']:.2f} {m['camera']} action {m['action']:.2f} light {m['light']:.2f} {i['fps']:.0f}fps", fill="#b9c2cc")
        f = out / f"moments_{p // (rows * 2) + 1:02d}.jpg"; im.save(f, quality=88); files.append(f)
    return files


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("inputs", nargs="+"); ap.add_argument("--out", required=True)
    ap.add_argument("--moment", type=float, default=2.6); ap.add_argument("--per-clip", type=int, default=8)
    a = ap.parse_args(); out = Path(a.out); cache = out / "cache"; cache.mkdir(parents=True, exist_ok=True)
    vids = list_videos(a.inputs)
    if not vids: die("no video files found")
    jobs, clips = [], {}
    for i, v in enumerate(vids):
        cid = f"C{i + 1:02d}"; st = v.stat()
        key = hashlib.md5(f"{v.resolve()}{st.st_size}{st.st_mtime_ns}{a.moment}{a.per_clip}{VERSION}{cid}".encode()).hexdigest()[:16]
        c = load_json(cache / f"clip_{key}.json")
        if c: clips[cid] = c
        else: jobs.append((str(v), cid, a.moment, a.per_clip, key))
    with ProcessPoolExecutor(max_workers=max(1, os.cpu_count() or 1)) as ex:
        for job, r in zip(jobs, ex.map(clip_report, [j[:4] for j in jobs])):
            if isinstance(r, str): print(f"  SKIPPED {Path(job[0]).name}: {r}"); continue
            save_json(cache / f"clip_{job[4]}.json", r); clips[job[1]] = r
    clips = [clips[k] for k in sorted(clips)]
    if not clips: die("none of the files could be read")
    save_json(out / "footage.json", dict(clips=clips))
    fs = sheet(clips, out / "sheets")
    for c in clips:
        i = c["info"]; print(f"{c['id']} {c['file'][:40]:40} {i['width']}x{i['height']} {i['fps']:.2f}fps {i['duration']:.1f}s shake {c['shake']:.2f} moments {len(c['moments'])}  {'; '.join(c['warnings'])}")
    print(f"{sum(len(c['moments']) for c in clips)} moments. LOOK at: " + ", ".join(str(f) for f in fs))


if __name__ == "__main__":
    main()
