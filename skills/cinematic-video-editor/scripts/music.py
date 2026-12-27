#!/usr/bin/env python3
"""Listen to the song: beats, bars, energy, sections, drops, and the best window for the edit.

  python3 music.py SONG --out WORK [--seconds 30] [--start 42.5]
Writes WORK/music.json and WORK/music.png (look at the picture before planning the cut).
"""
import argparse
from pathlib import Path
import numpy as np
from common import die, run, save_json

SR = 22050


def load(path, sr=SR):
    import soundfile as sf, tempfile, os
    fd, tmp = tempfile.mkstemp(suffix=".wav"); os.close(fd)
    run(["ffmpeg", "-y", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(sr), tmp])
    y, _ = sf.read(tmp, dtype="float32"); os.unlink(tmp)
    return y


def find_beats(y):
    """Beats and bar lines by signal processing alone, no trained model.
    Tempo: the pulse whose multiples explain the onsets best. Beats: dynamic programming around that tempo.
    Bars: kick on 1, snare on the backbeat, chords and new sections starting on 1, voted over the whole song.
    Returns beats, bar starts and a confidence 0..1 for the bar position."""
    import librosa
    hop = 256; fps = SR / hop
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop)) ** 2; f = librosa.fft_frequencies(sr=SR, n_fft=2048); T = S.shape[1] - 1

    def flux(lo, hi, n):
        M = librosa.feature.melspectrogram(S=S, sr=SR, n_mels=n, fmin=lo, fmax=hi); d = np.log1p(1e3 * M / (M.max() + 1e-12))
        d = np.maximum(0, np.diff(d, axis=1, prepend=d[:, :1])).mean(0); k = int(2 * fps) | 1; m = np.convolve(d, np.ones(k) / k, "same")
        return np.maximum(0, d - .8 * m[:len(d)]) / (np.percentile(d, 97) + 1e-9)
    low, mid, high = flux(25, 140, 8), flux(200, 2500, 40), flux(3000, 10000, 24); o = 1.1 * low + .9 * mid + .7 * high
    t = np.arange(len(o)) / fps; w = o - o.mean(); seg = max(int(12 * fps), 1); parts = [slice(i, i + seg) for i in range(0, max(1, len(w) - seg // 2), seg)]

    def pulse(b): return sum(np.abs(np.exp(-2j * np.pi * np.outer(b / 60, t[p])) @ (w[p] * np.hanning(len(w[p])))) / len(w[p]) for p in parts) / len(parts)
    bp = np.arange(60, 200.01, .25); e = pulse(bp) + .6 * pulse(bp * 2) + .35 * pulse(bp / 2) + .25 * pulse(bp * 4)
    b = bp[np.argmax(e * np.exp(-.5 * (np.log2(bp / 118) / .62) ** 2))]
    fine = np.arange(b - 1, b + 1.01, .02); b = float(fine[np.argmax(pulse(fine) + .6 * pulse(fine * 2))]); per = 60 / b * fps
    fr = np.asarray(librosa.beat.beat_track(onset_envelope=o, sr=SR, hop_length=hop, bpm=b, tightness=600, trim=False)[1], float)
    if len(fr) < 8: raise RuntimeError("too few beats")
    at = lambda x, q: np.array([x[max(0, int(round(k)) - 2):int(round(k)) + 3].max() if k < len(x) else 0 for k in q])
    z = lambda v: (v - v.mean()) / (v.std() + 1e-9)
    C = librosa.feature.chroma_stft(S=S, sr=SR, hop_length=hop, n_fft=2048)

    def change(X, q, span, cosine=False):                    # how different the sound after each beat is from the sound before it
        out = []
        for k in q:
            a, c = X[:, max(0, int(k - span)):max(1, int(k))].mean(1), X[:, min(T, int(k) + 1):int(k + span) + 3].mean(1)
            out.append(1 - float(a @ c) / (np.linalg.norm(a) * np.linalg.norm(c) + 1e-9) if cosine else np.linalg.norm(c - a))
        return np.array(out)
    ev = lambda q: 1.3 * at(low, q).mean() + 2 * change(C, q, per, True).mean() + .3 * at(mid, q).mean()
    off = fr + per / 2
    if ev(off) > 1.15 * ev(fr): fr = off[off < len(o)]        # locked to the off-beat: shift by half a beat
    L = np.log1p(1e3 * librosa.feature.melspectrogram(S=S, sr=SR, n_mels=40) / (S.max() + 1e-12)); bass = S[(f > 35) & (f < 220)]; bass = np.log1p(1e3 * bass / (bass.max() + 1e-12))
    K, Sn, H, Nv, Bn = z(at(low, fr)), z(at(mid + high, fr) - .8 * at(low, fr)), z(change(C, fr, 2 * per, True)), z(change(L, fr, 4 * per)), z(change(bass, fr, per)); ph = []
    for p in range(4):
        one, two, three, four = [np.arange(len(fr)) % 4 == (p + k) % 4 for k in range(4)]
        back = max((Sn[two].mean() + Sn[four].mean()) / 2 - .4 * Sn[one].mean(), .8 * Sn[three].mean() - .4 * Sn[one].mean() - .3 * K[three].mean())
        ph.append(.7 * (K[one].mean() + .3 * K[three].mean()) + .7 * back + 1.3 * H[one].mean() + .5 * Nv[one].mean() + .6 * Bn[one].mean())
    p = int(np.argmax(ph)); second = np.sort(ph)[-2]; B = fr / fps
    return B, B[p::4], float(np.clip((ph[p] - second) / 1.2, 0, 1))


def regular_grid(B, D, dur):
    """Fill quiet passages where no beat was heard, extend to both ends, count beats per bar."""
    per = float(np.median(np.diff(B)))
    g = [B[0]]
    for b in B[1:]:
        gap = b - g[-1]
        if gap < 0.6 * per: continue
        k = int(round(gap / per))
        g += [g[-1] + gap * i / k for i in range(1, k)] if k > 1 else []
        g.append(b)
    while g[0] - per > 0: g.insert(0, g[0] - per)
    while g[-1] + per < dur: g.append(g[-1] + per)
    g = np.array(g)
    di = np.array(sorted({int(np.argmin(abs(g - d))) for d in D}))
    bpb = 4
    if len(di) > 3:
        c = np.bincount(np.clip(np.diff(di), 0, 8)); bpb = int(np.argmax(c[2:7]) + 2) if len(c) > 2 else 4
    if bpb not in (3, 4, 6): bpb = 4
    # bar phase by vote in 8-bar neighbourhoods, so one wrong downbeat never shifts the edit
    down = np.zeros(len(g), bool)
    if len(di):
        for i in range(len(g)):
            near = di[np.argsort(abs(di - i))[:9]]
            down[i] = i % bpb == np.argmax(np.bincount(near % bpb, minlength=bpb))
    else:
        down[::bpb] = True
    return g, down, per, bpb


def refine(g, y, per):
    """Snap each beat (50 fps model grid) to the real transient within 30 ms, then smooth out jitter."""
    import librosa
    hop = 64
    o = librosa.onset.onset_strength(y=y, sr=SR, hop_length=hop, n_fft=512, aggregate=np.median)
    t = np.arange(len(o)) * hop / SR
    out = g.copy(); strong = np.percentile(o, 90)
    for i, b in enumerate(g):
        a, e = np.searchsorted(t, [b - 0.03, b + 0.03])
        if e > a and o[a:e].max() > strong: out[i] = t[a + int(np.argmax(o[a:e]))]
    out -= 0.007                                    # onset envelopes peak a few ms after the attack
    # most songs run on a steady click: fit a local line through 17 beats and use it wherever it holds
    fitted = out.copy()
    for i in range(len(out)):
        a, e = max(0, i - 8), min(len(out), i + 9); x = np.arange(a, e) - i; yy = out[a:e]
        k = np.polyfit(x, yy, 1); r = yy - np.polyval(k, x); ok = abs(r) <= max(0.008, 1.5 * np.median(abs(r)))
        if ok.sum() >= 4: k = np.polyfit(x[ok], yy[ok], 1)
        fitted[i] = k[1] if np.median(abs(yy - np.polyval(k, x))) < 0.015 else out[i]
    return np.maximum(fitted, 0)


def norm01(x, lo=5, hi=95):
    a, b = np.percentile(x, [lo, hi]); return np.clip((x - a) / max(b - a, 1e-9), 0, 1)


def analyse(path, seconds=30.0, force_start=None, bar_shift=0):
    import librosa
    y = load(path); dur = len(y) / SR
    if dur < 3: die("the song is shorter than 3 seconds")
    try: B, D, sure = find_beats(y); note = "ok"
    except Exception as e: B, D, sure, note = np.arange(0, dur, 0.5), np.arange(0, dur, 2.0), 0.0, "no steady beat found, using a 0.5 s grid"
    if bar_shift: D = B[(int(np.argmin(abs(B - D[0]))) + bar_shift) % 4::4]
    g, down, per, bpb = regular_grid(B, D, dur)
    g = refine(g, y, per)
    span = min(16, len(g) - 1); per = float(np.median(g[span:] - g[:-span]) / span)

    hop = 512
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop)); f = librosa.fft_frequencies(sr=SR, n_fft=2048)
    t = np.arange(S.shape[1]) * hop / SR
    db = lambda P: 10 * np.log10(P + 1e-8)
    full, bass, high = db((S ** 2).sum(0)), db((S[f < 150] ** 2).sum(0)), db((S[f > 4000] ** 2).sum(0))
    on = librosa.onset.onset_strength(S=librosa.power_to_db(S ** 2), sr=SR)
    on = on[:len(t)]
    edges = np.append(g, min(dur, g[-1] + per))
    seg = [slice(*np.searchsorted(t, [edges[i], max(edges[i + 1], edges[i] + .03)])) for i in range(len(g))]
    agg = lambda x, fn=np.mean: np.array([fn(x[s]) if x[s].size else x.min() for s in seg])
    fl = np.percentile(full, 95)
    e_full, e_bass, e_high = [np.clip((agg(x) - (np.percentile(x, 95) - 24)) / 24, 0, 1) for x in (full, bass, high)]
    dens = norm01(agg(on))
    energy = np.clip(.4 * e_full + .3 * e_bass + .15 * e_high + .15 * dens, 0, 1)
    hit = norm01(np.array([on[max(0, s.start - 1):s.start + 3].max() if s.start < len(on) else 0 for s in seg]))
    # smooth over a bar for section decisions
    k = np.ones(bpb) / bpb
    bar_i = np.flatnonzero(down); bar_i = bar_i[bar_i + 1 < len(g)]
    ends = np.append(bar_i[1:], len(g))
    be = np.array([energy[a:b].mean() for a, b in zip(bar_i, ends)])
    bb = np.array([e_bass[a:b].mean() for a, b in zip(bar_i, ends)])
    # sections: boundaries where the mean of the next 4 bars differs from the previous 4 in energy or timbre
    mf = librosa.feature.mfcc(S=librosa.power_to_db(librosa.feature.melspectrogram(S=S ** 2, sr=SR)), n_mfcc=13)
    mfb = np.array([mf[:, np.searchsorted(t, g[a]):max(np.searchsorted(t, g[min(b, len(g) - 1)]), np.searchsorted(t, g[a]) + 1)].mean(1)
                    for a, b in zip(bar_i, ends)])
    mfb = (mfb - mfb.mean(0)) / (mfb.std(0) + 1e-6)
    nov = np.zeros(len(bar_i))
    for i in range(1, len(bar_i)):
        a, b = slice(max(0, i - 4), i), slice(i, i + 4)
        nov[i] = 3.0 * abs(be[b].mean() - be[a].mean()) + 0.12 * np.linalg.norm(mfb[b].mean(0) - mfb[a].mean(0))
    cuts = [0]
    thr = max(0.35, np.percentile(nov, 75)) if len(nov) > 4 else 9
    for i in np.argsort(-nov):
        if nov[i] >= thr and all(abs(i - c) >= 4 for c in cuts) and len(bar_i) - i >= 2: cuts.append(int(i))
    cuts = sorted(cuts) + [len(bar_i)]
    lo, hi = np.percentile(be, [30, 65]) if len(be) > 3 else (0.3, 0.6)
    hi, lo = float(np.clip(hi, 0.5 * be.max(), 0.85 * be.max())), float(min(lo, 0.6 * be.max()))
    sections = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        m = be[a:b].mean(); level = "high" if m >= hi else "low" if m <= lo else "mid"
        slope = np.polyfit(np.arange(b - a), be[a:b], 1)[0] * (b - a) if b - a > 2 else 0
        sections.append(dict(start=float(g[bar_i[a]]), end=float(g[ends[b - 1]] if ends[b - 1] < len(g) else dur), bars=int(b - a),
                             energy=round(float(m), 3), level=level, rising=bool(slope > 0.12)))
    drops = []
    for i in range(1, len(bar_i)):
        pre, post = be[max(0, i - 2):i].mean(), be[i:i + 4].mean()
        pb, qb = bb[max(0, i - 1):i].mean(), bb[i:i + 2].mean()
        s = (post - pre) + 0.7 * max(0, qb - pb)
        if s > 0.18 and post >= 0.8 * np.percentile(be, 85): drops.append((s, i))
    keep = []
    for s, i in sorted(drops, reverse=True):
        if all(abs(i - j) >= 4 for _, j in keep): keep.append((s, i))
    drops = [dict(t=float(g[bar_i[i]]), strength=round(float(s), 3)) for s, i in sorted(keep, key=lambda x: x[1])]

    seconds = min(seconds, dur)
    bar_t = g[bar_i]; ends_t = np.append(bar_t, dur)
    wins = []
    for i, st in enumerate(bar_t):
        if force_start is not None and i != int(np.argmin(abs(bar_t - force_start))): continue
        cand = ends_t[(ends_t > st + 0.75 * seconds) & (ends_t <= min(dur, st + 1.12 * seconds) + 1e-6)]
        if not len(cand): cand = [dur] if force_start is not None or (i == 0 and dur <= seconds * 1.1) else []
        for en in cand:
            sel = (g >= st - .01) & (g < en - .01)
            if not sel.any(): continue
            n = round((en - st) / (per * bpb)); score = 1.2 * energy[sel].mean() + 0.5 * energy[sel].std()
            score += 0.25 * (n % 4 == 0) + 0.10 * (n % 8 == 0) - 0.9 * abs(en - st - seconds) / seconds
            why = []
            for d in drops:
                r = (d["t"] - st) / (en - st)
                if 0.08 <= r <= 0.75:
                    b = 0.9 * min(1, d["strength"] / 0.5) * np.exp(-((r - 0.33) / 0.22) ** 2); score += b
                    if b > .15: why.append(f"drop {d['t'] - st:.1f}s in")
            if any(abs(s["start"] - st) < per for s in sections): score += 0.2; why.append("starts on a section")
            if en >= dur - per: score += 0.1; why.append("uses the real ending")
            score -= 0.4 * max(0, 0.18 - energy[sel][:bpb].mean()) / 0.18
            wins.append(dict(start=float(st), end=float(en), seconds=round(float(en - st), 2), score=round(float(score), 3), why=why))
    wins.sort(key=lambda w: -w["score"])
    best = []
    for w in wins:
        if all(abs(w["start"] - b["start"]) > 2 * per * bpb for b in best): best.append(w)
        if len(best) == 3: break
    if not best: best = [dict(start=0.0, end=float(min(dur, seconds)), seconds=round(min(dur, seconds), 2), score=0, why=["whole song"])]
    return dict(song=str(Path(path).resolve()), duration=round(dur, 3), beats_found=note, bar_confidence=round(sure, 2), bpm=round(60 / per, 2), beats_per_bar=bpb,
                beats=[dict(t=round(float(a), 4), down=bool(d), energy=round(float(e), 3), hit=round(float(h), 3))
                       for a, d, e, h in zip(g, down, energy, hit)],
                sections=sections, drops=drops, windows=best, window=best[0]), y


def picture(m, y, out):
    from PIL import Image, ImageDraw
    W, H = 1500, 420; im = Image.new("RGB", (W, H), "#14161a"); d = ImageDraw.Draw(im); X = lambda t: int(t / m["duration"] * (W - 20)) + 10
    col = {"low": "#1f3b57", "mid": "#3c4a2a", "high": "#5a2a2a"}
    for s in m["sections"]:
        d.rectangle([X(s["start"]), 30, X(s["end"]), 330], fill=col[s["level"]])
        d.text((X(s["start"]) + 4, 34), f"{s['level']}{' rising' if s['rising'] else ''} {s['bars']} bars", fill="#ddd")
    n = max(1, len(y) // (W - 20)); pk = np.abs(y[:len(y) // n * n].reshape(-1, n)).max(1); pk = pk / (pk.max() or 1)
    for i, v in enumerate(pk[:W - 20]): d.line([i + 10, 180 - v * 110, i + 10, 180 + v * 110], fill="#8fb7d9")
    pts = [(X(b["t"]), 325 - b["energy"] * 280) for b in m["beats"]]
    if len(pts) > 1: d.line(pts, fill="#ffd166", width=2)
    for b in m["beats"]: d.line([X(b["t"]), 318 if b["down"] else 325, X(b["t"]), 332], fill="#fff" if b["down"] else "#778")
    for q in m["drops"]: d.line([X(q["t"]), 30, X(q["t"]), 330], fill="#ff5d73", width=3); d.text((X(q["t"]) + 5, 300), f"DROP {q['t']:.1f}s", fill="#ff9aa8")
    for i, w in enumerate(m["windows"]):
        yy = 342 + i * 22; d.rectangle([X(w["start"]), yy, X(w["end"]), yy + 14], fill="#2ec4b6" if i == 0 else "#46606b")
        d.text((X(w["start"]) + 5, yy + 1), f"{i + 1}: {w['start']:.1f}-{w['end']:.1f}s  {', '.join(w['why'])}", fill="#fff")
    d.text((10, 8), f"{Path(m['song']).name}  {m['duration']:.1f}s  {m['bpm']} BPM  {m['beats_per_bar']}/bar  bars: {'sure' if m['bar_confidence'] > .3 else 'UNSURE, check that drops sit on tall white marks'}   yellow = energy", fill="#fff")
    im.save(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("song"); ap.add_argument("--out", required=True)
    ap.add_argument("--seconds", type=float, default=30); ap.add_argument("--start", type=float)
    ap.add_argument("--bar-shift", type=int, default=0, help="move the bar lines by 1-3 beats if the 1 is in the wrong place")
    a = ap.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    m, y = analyse(a.song, a.seconds, a.start, a.bar_shift); save_json(out / "music.json", m); picture(m, y, out / "music.png")
    print(f"{m['bpm']} BPM, {len(m['beats'])} beats, {m['beats_per_bar']} per bar, beats: {m['beats_found']}, bar confidence {m['bar_confidence']}" + ("" if m["bar_confidence"] > .3 else "  -> look at music.png; if drops do not start a bar, run again with --bar-shift 1, 2 or 3"))
    for s in m["sections"]: print(f"  {s['start']:6.1f}-{s['end']:6.1f}s  {s['level']:4} energy {s['energy']:.2f} {'rising' if s['rising'] else ''}")
    print("  drops:", ", ".join(f"{d['t']:.2f}s ({d['strength']})" for d in m["drops"]) or "none")
    for i, w in enumerate(m["windows"]): print(f"  window {i + 1}: {w['start']:.2f}-{w['end']:.2f}s ({w['seconds']}s) {', '.join(w['why'])}")
