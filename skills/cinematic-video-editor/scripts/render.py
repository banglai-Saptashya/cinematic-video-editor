#!/usr/bin/env python3
"""Render the cut list: stabilise, reframe, retime, grade, transitions, finish. Sound is added by sound.py.

  python3 render.py WORK --draft            # quarter-size preview, quick
  python3 render.py WORK                    # full quality -> WORK/picture.mp4
  options: --shots 3,7-9 (only these, for checking)  --regrade  --crf 17
Finished shots are cached, so after changing two shots only those two render again.
"""
import argparse, hashlib, json, os, subprocess, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import cv2
import numpy as np
import color
from common import die, filter_path, fit, frames, in_matrix, load_json, save_json
from stabilize import exact_corrections, gauss, helps, pair_motion, shake_level, smooth_path

VERSION = 101
cv2.setNumThreads(1)
I = np.eye(3)


def input_kind(edl, c):
    k = edl.get("inputs", {}).get(c["id"], "auto"); return (c["info"]["hdr"] or "rec709") if k in ("auto", "", None) else k


def speed_curve(sp, n):
    if not isinstance(sp, list): return np.full(n, float(sp))
    x = (np.arange(n) + .5) / n; k = np.array(sp, float); v = np.interp(x, k[:, 0], k[:, 1])
    return gauss(v, max(1.0, n * .03))


def positions(shot, sf, of, n):
    """Source-frame position of every output frame, plus the source step per output frame.
    Constant speeds are conformed to whole source frames when within 26 %, because a repeated or skipped
    frame every few frames is what makes amateur edits stutter."""
    v = speed_curve(shot["speed"], n); step = v * sf / of
    if not isinstance(shot["speed"], list):
        s = step[0]; k = max(1, round(s))
        if s >= .74 and abs(k / s - 1) <= .26 and not shot.get("exact_speed"): step = np.full(n, float(k))
    else:
        lo = step.min()                                    # let the slow end of a ramp sit on real frames
        if .8 <= lo <= 1.25: step = step / lo
    return np.concatenate([[0], np.cumsum(step)[:-1]]), step


def vf(info, kind, w, h, lut=None, fps=None):
    m = "bt2020" if kind in ("hlg", "pq", "applelog", "flog") and not info.get("color_space") else in_matrix(info)
    deep = info.get("ten_bit"); fmt = "gbrp16le" if deep else "gbrp10le"
    f = [f"fps={fps}"] if fps else []
    f += [f"scale={w}:{h}:flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix={m}", f"format={fmt}"]
    if lut: f.append(f"lut3d=file='{filter_path(lut)}':interp=tetrahedral")
    return ",".join(f + ["scale=sws_dither=ed", "format=rgb24"])


def sample_stats(args):
    shot, info, kind, of, sf = args; px = []
    pos, _ = positions(shot, sf, of, shot["frames"]); w, h = fit(info["width"], info["height"], 200)
    for u in (.1, .5, .9):
        t = shot["src_in"] + pos[int(u * (len(pos) - 1))] / sf
        f = next(iter(frames(info["path"], w, h, start=max(0, t), dur=.4, vf_full=vf(info, kind, w, h))), None)
        if f is not None: px.append(color.decode_input(f.reshape(-1, 3) / 255.0, kind))
    return color.stats(np.concatenate(px)) if px else None


# ---------- geometry
def envelope(x, size, fn):
    from scipy.ndimage import maximum_filter1d, minimum_filter1d, uniform_filter1d
    size = int(size) | 1; f = maximum_filter1d if fn == "max" else minimum_filter1d
    return uniform_filter1d(f(x, size, mode="nearest"), size, mode="nearest")


def camera(shot, clip, info, i0, count, sw, sh, W, H):
    """Per source frame: matrix that maps output pixels to source pixels. Joins stabilising, reframing and crop in one step,
    so every frame is resampled once and stays sharp."""
    sf = info["fps"]; gw, gh = fit(info["width"], info["height"], 640); k = sw / gw
    st, prev, small = [], None, []; qw, qh = fit(gw, gh, 320)
    for f in frames(info["path"], gw, gh, fps=sf, start=i0 / sf, dur=(count + 1) / sf, pix="gray"):
        st.append(np.zeros(4) if prev is None else pair_motion(prev, f)[0]); prev = f; small.append(cv2.resize(f, (qw, qh), interpolation=cv2.INTER_AREA))
        if len(st) >= count: break
    while len(st) < count: st.append(np.zeros(4))
    st = np.array(st); before = shake_level(st, sf, gw); st[:, :2] *= k
    tr = np.array(clip["track"]) if clip.get("track") else np.array([[0, .5, .5, .1]]); t = (i0 + np.arange(count)) / sf
    note = ""; d = smooth_path(st, sf, sw, sh, 1.0, 1.24)
    if np.any(d) and not helps(small, exact_corrections(st, d, sw, sh)[0], sw / qw)[0]: st[:] = 0; before = 0.0; note = "camera was still, only the subject moves: not stabilised"
    rf = shot.get("reframe", "auto")
    if isinstance(rf, list): tx, ty = np.full(count, rf[0]), np.full(count, rf[1])
    elif rf == "center": tx = ty = np.full(count, .5)
    else: tx, ty = np.interp(t, tr[:, 0], tr[:, 1]), np.interp(t, tr[:, 0], tr[:, 2])
    k0 = max(W / sw, H / sh); amount = float(shot.get("stabilize", 1.0)); base = float(shot.get("zoom", 1.0))
    max_z = float(np.clip(1.08 + .8 * before, 1.10, 1.24))   # mild wobble costs a small crop, heavy shake a bigger one
    for alpha in (1, .85, .7, .5, .3, 0):
        d = smooth_path(st, sf, sw, sh, amount * alpha, max_z)
        left = st + np.diff(d, axis=0, prepend=d[:1]); after = shake_level(left, sf, sw)      # what is left of the shake
        B, d = exact_corrections(st, d, sw, sh)
        q = np.einsum("nij,nj->ni", B, np.stack([tx * sw, ty * sh, np.ones(count)], 1))[:, :2]
        wide = np.ptp(q, 0) / [sw, sh]                     # hold still unless the subject really travels
        q = np.where(wide < .10, np.median(q, 0), gauss(q, .75 * sf))
        rot = np.abs(np.sin(d[:, 2])); grow = np.exp(np.maximum(0, -d[:, 3])) - 1 + np.abs(np.exp(-d[:, 3]) - 1); moving = np.any(d); c = None

        def room(z):                                       # where the crop centre may be in every frame without leaving the picture
            hw, hh = W / (2 * k0 * z), H / (2 * k0 * z); e = 1.0 if moving else 0.0
            ex, ey = rot * (hh + sh * .5) + grow * sw * .5 + e, rot * (hw + sw * .5) + grow * sh * .5 + e
            return (hw + d[:, 0] + ex, sw - hw + d[:, 0] - ex), (hh + d[:, 1] + ey, sh - hh + d[:, 1] - ey)
        zs = np.arange(base, max(max_z, base) + .0051, .01) if moving else [base]
        for z in zs:                                       # best: one steady offset that works for the whole shot
            o = [(np.max(lo - q[:, k]), np.min(hi - q[:, k])) for k, (lo, hi) in enumerate(room(z))]
            if all(x <= y + 1e-6 for x, y in o): c = np.stack([q[:, k] + np.clip(0, *o[k]) if o[k][0] <= o[k][1] else q[:, k] + np.mean(o[k]) for k in (0, 1)], 1); break
        if c is None:                                      # else: drift gently with the limits
            for z in zs:
                L = [(envelope(lo, .9 * sf, "max"), envelope(hi, .9 * sf, "min")) for lo, hi in room(z)]
                if all((lo <= hi).all() for lo, hi in L): c = np.stack([np.clip(q[:, k], *L[k]) for k in (0, 1)], 1); break
        if c is not None: break
    if c is None: c = np.stack([np.clip(q[:, k], lo, np.maximum(lo, hi)) for k, (lo, hi) in enumerate(room(z))], 1)
    cx, cy = c.T
    s = 1 / (k0 * z); M = []
    for i in range(count): M.append(np.linalg.inv(B[i]) @ np.array([[s, 0, cx[i] - s * W / 2], [0, s, cy[i] - s * H / 2], [0, 0, 1.0]]))
    return np.array(M), dict(zoom=round(float(z), 3), stab=round(amount * alpha, 2), shake_before=round(before, 3), shake_after=round(after, 3),
                             upscale=round(k0 * z * sw / info["width"], 2), note=note)


def fx_matrix(fx, j, n, fps, beat_f, W, H, seed):
    """Zoom / kick movement for output frame j as an output->output matrix (zoom >= 1, so edges never show)."""
    z, dx, dy, a = 1.0, 0.0, 0.0, 0.0; u = j / max(1, n - 1); t = j / fps; ease = u * u * (3 - 2 * u)
    rate = min(.075, .035 * n / fps + .015)
    if "push-in" in fx: z *= 1 + rate * ease
    if "pull-out" in fx: z *= 1 + rate * (1 - ease)
    if "punch" in fx: z *= 1 + .045 * np.exp(-(j % max(2, beat_f)) / fps / .11)
    if "impact" in fx:
        k = np.exp(-t / .16); r = np.random.default_rng(seed); p = r.uniform(0, 6.28, 3); z *= 1 + .075 * np.exp(-t / .22)
        dx, dy, a = [.013 * W * k * np.sin(2 * np.pi * f * t + p[i]) for i, f in enumerate((11, 13))] + [np.radians(.45) * k * np.sin(2 * np.pi * 9 * t + p[2])]
        z = max(z, 1 + 2.2 * max(abs(dx), abs(dy)) / W + abs(a) * 2)
    c, s = np.cos(a) / z, np.sin(a) / z
    return np.array([[c, -s, W / 2 - c * W / 2 + s * H / 2 + dx / z], [s, c, H / 2 - s * W / 2 - c * H / 2 + dy / z], [0, 0, 1.0]])


# ---------- retiming
class Slowmo:
    """In-between frames and motion blur from optical flow: real pixels moved along their measured path, nothing generated."""
    def __init__(self): self.dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); self.key = None

    def flow(self, A, B, div=3):
        h, w = A.shape[:2]; a, b = [cv2.cvtColor(cv2.resize(x, (w // div, h // div), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY) for x in (A, B)]
        return self.dis.calc(a, b, None), self.dis.calc(b, a, None)

    def between(self, A, B, t, key):
        h, w = A.shape[:2]; t = float(t)                       # numpy 2 would otherwise widen the maps to float64
        if key is None or key != self.key:
            f, b = self.flow(A, B); self.key = key; hh, ww = f.shape[:2]; gx, gy = np.meshgrid(np.arange(ww, dtype=np.float32), np.arange(hh, dtype=np.float32))
            back = cv2.remap(b, gx + f[..., 0], gy + f[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            err = np.abs(f + back).sum(2); self.bad = cv2.GaussianBlur(np.clip(err / 3 - .4, 0, 1), (0, 0), 3); up = lambda x: cv2.resize(x, (w, h)) * (w / ww)
            self.f, self.b, self.badu = up(f), up(b), cv2.resize(self.bad, (w, h)); self.gx, self.gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        a = cv2.remap(A, self.gx - self.f[..., 0] * t, self.gy - self.f[..., 1] * t, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        b = cv2.remap(B, self.gx - self.b[..., 0] * (1 - t), self.gy - self.b[..., 1] * (1 - t), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        mix = cv2.addWeighted(a, 1 - t, b, t, 0)
        if self.badu.max() > .05:                           # where flow cannot be trusted, show the nearer real frame
            m = self.badu[..., None]; mix = (mix * (1 - m) + (A if t < .5 else B) * m).astype(np.uint8)
        return mix

    def blur(self, A, B, shutter=.5, taps=6):
        """Natural 180-degree motion blur for sped-up parts, along the real movement."""
        h, w = A.shape[:2]; f = cv2.resize(self.flow(A, B, 6)[0], (w // 2, h // 2)) * 3; f = cv2.blur(f, (9, 9)); S = cv2.resize(A, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
        mag = cv2.blur(np.hypot(f[..., 0], f[..., 1]), (15, 15)) * shutter
        gx, gy = np.meshgrid(np.arange(w // 2, dtype=np.float32), np.arange(h // 2, dtype=np.float32)); acc = np.zeros(S.shape, np.float32)
        for k in np.linspace(-.5, .5, taps).tolist(): cv2.accumulate(cv2.remap(S, gx - f[..., 0] * k * shutter, gy - f[..., 1] * k * shutter, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), acc)
        m = cv2.resize(np.clip((mag - 1.2) / 2.5, 0, 1).astype(np.float32), (w, h))[..., None]
        return (A * (1 - m) + cv2.resize(acc / taps, (w, h)) * m).astype(np.uint8)


# ---------- transitions (picture effects at the ends of a shot; no overlap needed)
def smear(f, L, horizontal=True):
    h, w = f.shape[:2]; L = int(L) // 2 | 1
    if L < 3: return f
    s = cv2.resize(f, (w // 2, h // 2), interpolation=cv2.INTER_AREA); s = cv2.blur(cv2.blur(s, (L, 1) if horizontal else (1, L)), (max(1, L // 3) | 1, 1) if horizontal else (1, max(1, L // 3) | 1))
    return cv2.resize(s, (w, h))


def slide(f, dx): h, w = f.shape[:2]; return cv2.warpAffine(f, np.float32([[1, 0, dx], [0, 1, 0]]), (w, h), borderMode=cv2.BORDER_REFLECT)


def zoomblur(f, z, amt):
    h, w = f.shape[:2]; s = cv2.resize(f, (w // 2, h // 2), interpolation=cv2.INTER_AREA); acc = np.zeros(s.shape, np.float32)
    if amt < .02: return cv2.warpAffine(f, cv2.getRotationMatrix2D((w / 2, h / 2), 0, z), (w, h), flags=cv2.INTER_LINEAR)
    for k in np.linspace(0, 1, 7): cv2.accumulate(cv2.warpAffine(s, cv2.getRotationMatrix2D((w / 4, h / 4), 0, z * (1 + amt * k)), (w // 2, h // 2)), acc)
    return cv2.resize((acc / 7).astype(np.uint8), (w, h))


def ends(f, j, n, tin, tout, fps):
    h, w = f.shape[:2]; m = max(3, round(fps * .17))
    if tin.startswith("whip") and j < m:
        u = 1 - (j + .5) / m; sg = 1 if tin == "whip-right" else -1; f = smear(slide(f, sg * .5 * w * u ** 2.2), .42 * w * u ** 1.4)
    if tout.startswith("whip") and j >= n - m:
        u = (j - (n - m) + 1) / m; sg = -1 if tout == "whip-right" else 1; f = smear(slide(f, sg * .5 * w * u ** 2.2), .42 * w * u ** 1.4)
    if tin == "zoom" and j < m: u = 1 - (j + .5) / m; f = zoomblur(f, 1 + .30 * u ** 1.6, .22 * u)
    if tout == "zoom" and j >= n - m: u = (j - (n - m) + 1) / m; f = zoomblur(f, 1 + .75 * u ** 2.2, .30 * u)
    if tin == "flash" and j < m + 2: g = .72 * np.exp(-j / (fps * .055)); f = cv2.addWeighted(f, 1 - g, np.full_like(f, 255), g, 0)
    d = max(4, round(fps * .25))
    if tin == "dip" and j < d: f = cv2.convertScaleAbs(f, alpha=(j + 1) / (d + 1))
    if tout == "dip" and j >= n - d: f = cv2.convertScaleAbs(f, alpha=(n - j) / (d + 1))
    return f


def writer(path, W, H, fps, args): return subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", f"{fps}", "-i", "-", *args, str(path)], stdin=subprocess.PIPE)


def render_shot(job):
    s, clip, info, kind, lut, W, H, of, tout, tail, bpm, out = job
    sf = info["fps"]; n0 = s["frames"]; n = n0 + tail; pos, step = positions(s, sf, of, n); first = int(round(s["src_in"] * sf))
    last = max(0, int(info["duration"] * sf) - 2); need = int(np.ceil(pos[-1] + step[-1])) + 2
    if first + need > last: first = max(0, last - need)                       # keep inside the file
    hnd = min(first, int(.4 * sf)); i0 = first - hnd; count = min(hnd + need + int(.4 * sf), last + 1 - i0); count = max(count, 8)
    r = max(W / info["width"], H / info["height"]); q = 1.0 if r >= .7 else min(1.0, r / .88)     # shrink big sources cleanly before warping
    sw, sh = int(round(info["width"] * q / 2)) * 2, int(round(info["height"] * q / 2)) * 2
    M, rep = camera(s, clip, info, i0, count, sw, sh, W, H)
    src = frames(info["path"], sw, sh, start=i0 / sf, dur=(count + 2) / sf, vf_full=vf(info, kind, sw, sh, lut, sf)); buf = {}; at = -1
    def get(i):
        nonlocal at
        i = min(i, count - 1)
        while at < i:
            f = next(src, None)
            if f is None: buf[i] = buf[max(buf)]; break
            at += 1; buf[at] = f
            for k in [k for k in buf if k < at - 40]: del buf[k]
        return buf[i] if i in buf else buf[max(k for k in buf if k <= i)]
    sm = Slowmo(); fx = s.get("fx", []); beat_f = round(60 / bpm * of); real = 0
    p = writer(out, W, H, of, ["-c:v", "libx264", "-preset", "veryfast", "-crf", "8", "-pix_fmt", "yuv444p", "-threads", "2"])
    for j in range(n):
        X = fx_matrix(fx, j, n, of, beat_f, W, H, s["n"])
        warp = lambda i: cv2.warpAffine(get(i), (M[min(i, count - 1)] @ X)[:2], (W, H), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REFLECT)
        x = hnd + pos[j]; a = int(np.floor(x + 1e-6)); t = x - a; v = step[j] * of / sf
        if v >= 1.45 and step[j] >= 1.3: f = sm.blur(warp(a), warp(a + max(1, int(round(step[j])))))
        elif .08 < t < .92 and step[j] < 1.5: f = sm.between(warp(a), warp(a + 1), t, None if fx else a); real += 1
        else: f = warp(a + (t >= .5))
        if "impact" in fx and j < of * .2:                 # tiny colour split on the hit
            o = int(round(.006 * W * np.exp(-j / (of * .06))))
            if o: f = f.copy(); f[:, o:, 0] = f[:, :-o, 0].copy(); f[:, :-o, 2] = f[:, o:, 2].copy()
        f = ends(f, j, n0, s["transition"], tout, of) if j < n0 else f
        p.stdin.write(np.ascontiguousarray(f).data)
    p.stdin.close(); src.close()
    if p.wait(): raise RuntimeError(f"encoding shot {s['n']} failed")
    rep.update(n=s["n"], interpolated=real); save_json(out.with_suffix(".json"), rep); return rep


# ---------- finish
def finisher(W, H, L, fps, total):
    r = np.random.default_rng(5); g = float(L.get("grain", 0)); tiles = []
    if g > 0:
        for _ in range(6):
            x = cv2.GaussianBlur(r.standard_normal((H + 64, W + 64)).astype(np.float32), (0, 0), .75 * max(1, min(W, H) / 1080)); x = x / x.std() * 7.0 * g
            tiles.append((np.clip(x, 0, 255).astype(np.uint8), np.clip(-x, 0, 255).astype(np.uint8)))
    v = float(L.get("vignette", 0)); yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); d = np.hypot((xx - W / 2) / (W / 2), (yy - H / 2) / (H / 2)) / 1.414
    vig = cv2.merge([np.uint8(np.round(255 * (1 - .55 * v * np.clip((d - .35) / .65, 0, 1) ** 2)))] * 3) if v > 0 else None
    lb = float(L.get("letterbox", 0)); bar = int(round((H - W / lb) / 2 / 2) * 2) if lb and W / H < lb else 0; gl, sh = float(L.get("glow", 0)), float(L.get("sharpen", 0))
    def fin(f, k):
        if sh > 0: f = cv2.addWeighted(f, 1 + sh, cv2.GaussianBlur(f, (0, 0), 1.1 * max(1, min(W, H) / 1080)), -sh, 0)
        if gl > 0:                                          # soft halation around bright areas, worked at quarter size
            s = cv2.resize(f, (W // 4, H // 4), interpolation=cv2.INTER_AREA); s = cv2.subtract(s, (165, 165, 165, 0)); s = cv2.GaussianBlur(s, (0, 0), min(W, H) / 110)
            f = cv2.add(f, cv2.resize(cv2.multiply(s, (1.0 * gl * 1.3, .8 * gl * 1.3, .62 * gl * 1.3, 0)), (W, H)))
        if vig is not None: f = cv2.multiply(f, vig, scale=1 / 255)
        if tiles:
            a, b = tiles[k % 6]; oy, ox = (k * 37) % 64, (k * 53) % 64; a, b = a[oy:oy + H, ox:ox + W], b[oy:oy + H, ox:ox + W]
            f = cv2.subtract(cv2.add(f, cv2.merge([a, a, a])), cv2.merge([b, b, b]))
        if bar: f[:bar] = 0; f[-bar:] = 0
        return f
    return fin


def title_file(edl, path, W, H):
    """Titles -> ASS subtitles: {"text","start","end","pos":"center|lower|upper","size":1.0,"font":"Montserrat"}"""
    ts = lambda t: f"{int(t // 3600)}:{int(t // 60 % 60):02d}:{t % 60:05.2f}"; L = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Spacing, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV"]
    ev = ["", "[Events]", "Format: Layer, Start, End, Style, Text"]
    for i, t in enumerate(edl["titles"]):
        size = int(min(W, H) * .085 * t.get("size", 1)); al, mv = {"center": (5, 0), "lower": (2, int(H * .24)), "upper": (8, int(H * .17))}[t.get("pos", "center")]
        L.append(f"Style: T{i},{t.get('font', 'Montserrat')},{size},&H00FFFFFF,&H00000000,&H78000000,{-1 if t.get('bold', True) else 0},{size * .04:.1f},1,0,{size * .03:.1f},{al},{int(W * .08)},{int(W * .08)},{mv}")
        ev.append(f"Dialogue: 0,{ts(t['start'])},{ts(t['end'])},T{i},{{\\fad(120,180)\\fscx94\\fscy94\\t(0,220,0.6,\\fscx100\\fscy100)}}" + t["text"].replace("\n", "\\N"))
    Path(path).write_text("\n".join(L + ev), encoding="utf-8")


def reader(path, W, H): return subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, bufsize=W * H * 3)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("work"); ap.add_argument("--draft", action="store_true"); ap.add_argument("--shots", default="")
    ap.add_argument("--regrade", action="store_true"); ap.add_argument("--crf", type=int, default=17)
    ap.add_argument("--jobs", type=int, default=0); a = ap.parse_args(); t0 = time.time()
    K = Path(a.work); edl, F = load_json(K / "edl.json"), load_json(K / "footage.json")
    if not edl or not F: die("run footage.py and plan.py first")
    clips = {c["id"]: c for c in F["clips"]}; fm = edl["format"]; W, H, of = fm["w"], fm["h"], fm["fps"]; S = edl["shots"]
    if a.draft: q = 2 if min(W, H) <= 1080 else 4; W, H = W // q // 2 * 2, H // q // 2 * 2
    at = 0
    for i, s in enumerate(S):                               # the list order is the truth; frames follow from it
        s["n"], s["frame"] = i + 1, at; at += s["frames"]; s.setdefault("transition", "cut"); s.setdefault("fx", [])
        if s["clip"] not in clips: die(f"shot {i + 1}: unknown clip {s['clip']}")
        if s["frames"] < 3: die(f"shot {i + 1} is shorter than 3 frames")
    total = at; seg = K / "cache" / ("draft" if a.draft else "full"); seg.mkdir(parents=True, exist_ok=True)
    look = edl["look"]; gp = K / "grade.json"; grade = {} if a.regrade else load_json(gp, {}); workers = a.jobs or max(1, os.cpu_count() or 1)
    gk = lambda s: f"{s['clip']}@{s['src_in']}x{s['frames']}:{input_kind(edl, clips[s['clip']])}"
    todo = [s for s in S if gk(s) not in grade.get("shots", {})]
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(sample_stats, [(s, clips[s["clip"]]["info"], input_kind(edl, clips[s["clip"]]), of, clips[s["clip"]]["info"]["fps"]) for s in todo]))
    grade.setdefault("shots", {}).update({gk(s): r for s, r in zip(todo, res) if r}); grade.setdefault("target", color.film_target([grade["shots"][gk(s)] for s in S if gk(s) in grade["shots"]])); save_json(gp, grade)
    pick = None
    if a.shots: pick = {k for part in a.shots.split(",") for k in range(int(part.split("-")[0]), int(part.split("-")[-1]) + 1)}
    jobs, files = [], []
    for i, s in enumerate(S):
        c = clips[s["clip"]]; kind = input_kind(edl, c); nx = S[i + 1]["transition"] if i + 1 < len(S) else "cut"; tail = round(of * .5) if nx == "dissolve" else 0
        g = grade["shots"].get(gk(s)); bal = color.balance_params(g, grade["target"], look.get("match", .7)) if g else None
        sig = {k: v for k, v in s.items() if k not in ("frame", "n", "level", "beats", "why", "moment")}; core = {k: look.get(k) for k in ("name", "strength", "match")}
        key = hashlib.md5(json.dumps([sig, core, bal, kind, W, H, of, nx, c["info"]["path"], VERSION], sort_keys=True).encode()).hexdigest()[:14]
        f = seg / f"{key}.mkv"; files.append((f, tail))
        if (f.with_suffix(".json").exists() and f.exists()) or (pick and s["n"] not in pick): continue
        lut = seg / f"{key}.cube"; color.write_cube(lut, kind, bal, look.get("name", "none"), look.get("strength", .8), s.get("exposure", 0), s.get("temp", 0), s.get("tint", 0))
        jobs.append((s, c, c["info"], kind, lut, W, H, of, nx, tail, edl["song"].get("bpm", 120), f))
    print(f"{W}x{H} {of:g}fps {total / of:.1f}s: {len(jobs)} shots to render, {len(S) - len(jobs)} ready", flush=True)
    with ProcessPoolExecutor(workers) as ex:
        for job, r in zip(jobs, ex.map(render_shot, jobs)): print(f"  shot {r['n']:3} {job[0]['clip']} shake {r['shake_before']:.2f} -> {r['shake_after']:.2f}  crop {r['zoom']:.2f}  enlarged {r['upscale']:.2f}x  {r.get('note', '')}", flush=True)
    if pick: print("rendered:", ", ".join(str(files[k - 1][0]) for k in sorted(pick))); return
    rep = []
    for s, (f, _) in zip(S, files): r = load_json(f.with_suffix(".json")); r["n"] = s["n"]; rep.append(r)
    save_json(K / "render_report.json", rep)
    name = K / ("draft_picture.mp4" if a.draft else "picture.mp4"); fin = finisher(W, H, look, of, total); vfs = ["scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int", "format=yuv420p"]
    if edl.get("titles"): title_file(edl, K / "titles.ass", W, H); vfs.insert(0, f"ass='{filter_path(K / 'titles.ass')}'" + (f":fontsdir='{K / 'fonts'}'" if (K / "fonts").exists() else ""))
    rate = max(4, round(14 * (W * H / 2.07e6) ** .8 * (of / 30) ** .6))      # Mbit/s: clean on every platform, still easy to send
    enc = writer(name, W, H, of, ["-vf", ",".join(vfs), "-c:v", "libx264", "-preset", "veryfast" if a.draft else "slow", "-crf", str(23 if a.draft else a.crf), "-maxrate", f"{rate}M", "-bufsize", f"{2 * rate}M", "-profile:v", "high", "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-movflags", "+faststart"])
    k, carry, size, fo = 0, [], W * H * 3, edl.get("look", {}).get("fade_out", .35)
    for s, (f, tail) in zip(S, files):
        p = reader(f, W, H); held = []
        for j in range(s["frames"] + tail):
            b = p.stdout.read(size)
            if len(b) < size: die(f"shot {s['n']} is incomplete; delete {f} and render again")
            x = np.frombuffer(b, np.uint8).reshape(H, W, 3)
            if j >= s["frames"]: held.append(x); continue
            if j < len(carry): w = (j + 1) / (len(carry) + 1); w = w * w * (3 - 2 * w); x = cv2.addWeighted(x, w, carry[j], 1 - w, 0)
            x = fin(x.copy(), k); left = (total - k) / of
            if fo and left < fo: x = cv2.convertScaleAbs(x, alpha=max(0, left / fo - 1 / (of * fo)))
            enc.stdin.write(np.ascontiguousarray(x).data); k += 1
        carry = held; p.stdout.close(); p.wait()
    enc.stdin.close()
    if enc.wait(): die("final encode failed")
    print(f"{name}  {k} frames  in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
