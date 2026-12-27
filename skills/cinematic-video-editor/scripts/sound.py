#!/usr/bin/env python3
"""Put the song under the picture: exact window, clean fades, quiet impact/whoosh accents, natural sound, safe loudness.

  python3 sound.py WORK [--draft] [--out FINAL.mp4]     # reads WORK/edl.json and the rendered picture
In edl.json: sound = {"sfx": 0..1, "fade_in", "fade_out"}; a shot may carry "natural": 0..1 to keep its own sound.
"""
import argparse, json, re, subprocess
from pathlib import Path
import numpy as np
from common import die, load_json, probe, run

SR = 48000


def bandpass(x, lo, hi):
    from scipy.signal import butter, sosfilt
    return sosfilt(butter(2, [lo, hi], "band", fs=SR, output="sos"), x)


def whoosh(d=.5):
    r = np.random.default_rng(1); n = int(d * SR); t = np.arange(n) / SR; x = r.standard_normal((n, 2)); o = np.zeros((n, 2))
    for k, (a, b) in enumerate([(250, 600), (600, 1300), (1300, 2600), (2600, 5000)]):
        c = (.3 + .4 * k / 3) * d; e = np.exp(-((t - c) / (.17 * d)) ** 2)
        for q in (0, 1): o[:, q] += bandpass(x[:, q], a, b) * e
    pan = np.linspace(.35, 1, n); o[:, 0] *= pan[::-1]; o[:, 1] *= pan; return o / np.abs(o).max()


def impact(d=1.3):
    n = int(d * SR); t = np.arange(n) / SR; f = 38 + 60 * np.exp(-t / .05); b = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / .38)
    r = np.random.default_rng(2).standard_normal((n, 2)); air = np.stack([bandpass(r[:, q], 1500, 7000) for q in (0, 1)], 1) * np.exp(-t / .16)[:, None]
    return (b[:, None] * .9 + air * .35) * np.minimum(1, t / .002)[:, None]


def riser(d):
    n = int(d * SR); t = np.linspace(0, 1, n); r = np.random.default_rng(3).standard_normal((n, 2)); o = np.zeros((n, 2))
    for k, (a, b) in enumerate([(300, 800), (800, 2000), (2000, 5000), (5000, 10000)]):
        e = np.clip(t * 4 - k * .8, 0, 1) * t ** 2
        for q in (0, 1): o[:, q] += bandpass(r[:, q], a, b) * e
    o[-int(.02 * SR):] *= np.linspace(1, 0, int(.02 * SR))[:, None]; return o / np.abs(o).max()


def decode(path, start, dur):
    import tempfile, os, soundfile as sf
    fd, p = tempfile.mkstemp(suffix=".wav"); os.close(fd)
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0, start):.5f}", "-i", path, "-t", f"{dur:.5f}", "-vn", "-ac", "2", "-ar", SR, "-c:a", "pcm_f32le", p])
    x, _ = sf.read(p, always_2d=True); os.unlink(p); return x


def loudness(path):
    e = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "loudnorm=I=-14:TP=-1:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
    j = json.loads(e[e.rindex("{"):e.rindex("}") + 1]); return float(j["input_i"]), float(j["input_tp"])


def main():
    import soundfile as sf
    ap = argparse.ArgumentParser(); ap.add_argument("work"); ap.add_argument("--draft", action="store_true"); ap.add_argument("--out"); ap.add_argument("--lufs", type=float, default=-14); a = ap.parse_args()
    K = Path(a.work); edl, F = load_json(K / "edl.json"), load_json(K / "footage.json"); pic = K / ("draft_picture.mp4" if a.draft else "picture.mp4")
    if not pic.exists(): die(f"{pic} is missing: run render.py first")
    fps = edl["format"]["fps"]; total = sum(s["frames"] for s in edl["shots"]) / fps; n = int(round(total * SR)); so = edl.get("sound", {}); song = edl["song"]
    x = decode(song["path"], song["start"], total + .05)[:n]; x = np.pad(x, ((0, n - len(x)), (0, 0)))
    fi, fo = int(so.get("fade_in", .02) * SR), int(so.get("fade_out", .6) * SR)
    if fi: x[:fi] *= np.linspace(0, 1, fi)[:, None]
    ref = np.sqrt((x ** 2).mean()) + 1e-6; bus = np.zeros_like(x); nat = np.zeros_like(x); duck = np.ones(n); lvl = float(so.get("sfx", .5)); clips = {c["id"]: c for c in F["clips"]}; at = 0
    def put(sig, t, g, dst=bus):
        i = int(t * SR); j = max(0, -i); sig = sig[j:]; i = max(0, i); m = min(len(sig), n - i)
        if m > 0: dst[i:i + m] += sig[:m] * g
    for s in edl["shots"]:
        t = at / fps; tr = s.get("transition", "cut"); d = s["frames"] / fps
        if lvl > 0:
            if tr.startswith("whip") or tr == "zoom": put(whoosh(.5), t - .27, ref * .75 * lvl)
            if "impact" in s.get("fx", []): put(impact(), t, ref * 1.5 * lvl); put(riser(min(1.6, max(.4, t))), t - min(1.6, max(.4, t)), ref * .5 * lvl)
        if s.get("natural", 0) > 0 and clips[s["clip"]]["info"]["has_audio"] and not isinstance(s["speed"], list):
            y = decode(clips[s["clip"]]["info"]["path"], s["src_in"], d); k = min(int(.04 * SR), len(y) // 3)
            if k: y[:k] *= np.linspace(0, 1, k)[:, None]; y[-k:] *= np.linspace(1, 0, k)[:, None]
            put(y / (np.sqrt((y ** 2).mean()) + 1e-6), t, ref * 1.1 * s["natural"], nat); i0, i1 = int(t * SR), int((t + d) * SR); duck[i0:i1] = 1 - .6 * s["natural"]
        at += s["frames"]
    if duck.min() < 1: from scipy.ndimage import uniform_filter1d; duck = uniform_filter1d(duck, int(.12 * SR))
    mix = x * duck[:, None] + bus + nat
    if fo: mix[-fo:] *= (np.cos(np.linspace(0, np.pi / 2, fo)) ** 1.5)[:, None]
    w = K / "mix.wav"; sf.write(w, mix.astype(np.float32), SR, subtype="FLOAT"); I, tp = loudness(w); g = a.lufs - I
    out = Path(a.out) if a.out else K / ("draft.mp4" if a.draft else "final.mp4")
    for limit in (.84, .75, .66, .56):                       # AAC can overshoot, so measure the real file and back off if it does
        lim = "" if tp + g < -2.5 else f",alimiter=limit={limit}:attack=3:release=60:level=disabled"
        run(["ffmpeg", "-y", "-v", "error", "-i", pic, "-i", w, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", f"volume={g:.2f}dB{lim}", "-c:a", "aac", "-b:a", "320k", "-aac_is", "0", "-aac_pns", "0", "-ar", SR,
             "-t", f"{total:.4f}", "-movflags", "+faststart", out])
        I2, tp2 = loudness(out)
        if tp2 <= -.8: break
    print(f"{out}  {total:.2f}s  {I2:.1f} LUFS  peak {tp2:.1f} dBTP")


if __name__ == "__main__":
    main()
