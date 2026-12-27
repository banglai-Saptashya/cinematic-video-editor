"""Colour: camera-log decoding, shot matching, creative looks. Everything ends up in one 33-point LUT per shot,
applied by ffmpeg at the footage's own bit depth."""
import numpy as np

N = 33
LUMA = np.array([0.2126, 0.7152, 0.0722])
D65 = (0.3127, 0.3290)
PRIM = {"rec709": ((.64, .33), (.30, .60), (.15, .06)), "rec2020": ((.708, .292), (.170, .797), (.131, .046)),
        "sgamut3cine": ((.766, .275), (.225, .800), (.089, -.087)), "vgamut": ((.730, .280), (.165, .840), (.100, -.030)),
        "awg3": ((.6840, .3130), (.2210, .8480), (.0861, -.1020)), "dgamut": ((.71, .31), (.21, .88), (.09, -.08)),
        "cinemagamut": ((.740, .270), (.170, 1.140), (.080, -.100))}


def rgb_to_xyz(p):
    xyz = np.array([[x / y, 1, (1 - x - y) / y] for x, y in PRIM[p]]).T
    w = np.array([D65[0] / D65[1], 1, (1 - D65[0] - D65[1]) / D65[1]])
    return xyz * np.linalg.solve(xyz, w)


def gamut_to_709(p):
    return np.linalg.inv(rgb_to_xyz("rec709")) @ rgb_to_xyz(p)


# camera curves: code value 0..1 -> scene-linear reflectance (0.18 = middle grey), from the makers' white papers
def _slog3(x): return np.where(x >= 171.2102946929 / 1023, 10 ** ((x * 1023 - 420) / 261.5) * 0.19 - 0.01, (x * 1023 - 95) * 0.01125 / (171.2102946929 - 95))
def _vlog(x): return np.where(x < 0.181, (x - 0.125) / 5.6, 10 ** ((x - 0.598206) / 0.241514) - 0.00873)
def _logc3(x): return np.where(x > 5.367655 * 0.010591 + 0.092809, (10 ** ((x - 0.385537) / 0.247190) - 0.052272) / 5.555556, (x - 0.092809) / 5.367655)
def _dlog(x): return np.where(x <= 0.14, (x - 0.0929) / 6.025, (10 ** (3.89616 * x - 2.27752) - 0.0108) / 0.9892)
def _flog(x): return np.where(x >= 0.100537775223865, 10 ** ((x - 0.790453) / 0.344676) / 0.555556 - 0.009468 / 0.555556, (x - 0.092864) / 8.735631)
def _clog3(x): return 0.9 * np.where(x < 0.097465473, -(10 ** ((0.12783901 - x) / 0.36726845) - 1) / 14.98325, np.where(x <= 0.15277891, (x - 0.12512219) / 1.9754798, (10 ** ((x - 0.12240537) / 0.36726845) - 1) / 14.98325))
def _applelog(x):
    r0, rt, c, b, g, d = -0.05641088, 0.01, 47.28711236, 0.00964052, 0.08550479, 0.69336945; pt = c * (rt - r0) ** 2
    return np.where(x >= pt, 2 ** ((x - d) / g) - b, np.where(x >= 0, np.sqrt(np.maximum(x, 0) / c) + r0, r0))


def _hlg(x):                                                    # phone HDR: scene light, 38 % signal = middle grey
    return 3.74 * np.where(x <= .5, x * x / 3, (np.exp((np.maximum(x, .5) - 0.55991073) / 0.17883277) + 0.28466892) / 12)
def _pq(x):
    p = np.maximum(x, 0) ** (1 / 78.84375); return 10000 / 203 * (np.maximum(p - 0.8359375, 0) / (18.8515625 - 18.6875 * p)) ** (1 / 0.1593017578125)


LOGS = {"hlg": (_hlg, "rec2020"), "pq": (_pq, "rec2020"), "slog3": (_slog3, "sgamut3cine"), "vlog": (_vlog, "vgamut"), "logc3": (_logc3, "awg3"), "dlog": (_dlog, "dgamut"),
        "flog": (_flog, "rec2020"), "clog3": (_clog3, "cinemagamut"), "applelog": (_applelog, "rec2020")}


def tone(x):
    """Scene-linear -> display 0..1: middle grey to ~0.42, a gentle toe, and highlights that roll off instead of clipping."""
    x = np.maximum(x, 0); d = 1.099 * np.maximum(x, 1e-6) ** 0.45 - 0.099; d = np.where(x < 0.018, 4.5 * x, d)
    k = 0.62
    return np.where(d > k, k + (1 - k) * (1 - np.exp(-(d - k) / (1 - k))), d)


def decode_input(rgb, kind):
    """rgb (...,3) as recorded -> normal-looking Rec.709."""
    if kind in ("", None, "rec709", "auto"): return rgb
    if kind == "flat":                                       # unknown flat profile: stretch and re-saturate
        x = np.clip((rgb - 0.09) / 0.72, 0, 1); x = x + 0.10 * np.sin(2 * np.pi * (x - 0.5)) * 0.5; return saturate(x, 1.55)
    if kind not in LOGS: raise SystemExit(f"ERROR: unknown input '{kind}'. Use rec709, flat, {', '.join(LOGS)}")
    f, g = LOGS[kind]; lin = f(rgb) @ gamut_to_709(g).T
    y = lin @ LUMA; low = lin.min(-1)                        # pull out-of-gamut colours in instead of clipping hue
    k = np.where(low < 0, np.clip(y / np.maximum(y - low, 1e-6), 0, 1), 1)[..., None]
    return np.clip(tone(y[..., None] + (lin - y[..., None]) * k), 0, 1)


def saturate(x, s):
    y = (x @ LUMA)[..., None]; return np.clip(y + (x - y) * (s[..., None] if isinstance(s, np.ndarray) else s), 0, 1)


def stats(px):
    """Numbers used for matching, from sampled pixels (n,3) in display Rec.709."""
    y = px @ LUMA; mx, mn = px.max(1), px.min(1); s = (mx - mn) / np.maximum(mx, 1e-3)
    p = np.percentile(y, [1, 5, 25, 50, 75, 95, 99]); mid = (y > .12) & (y < .9) & (s < 0.35)
    ref = px[mid] if mid.mean() > .08 else px[(y > .08) & (y < .95)] if ((y > .08) & (y < .95)).any() else px
    wb = (ref ** 4).mean(0) ** .25; wb = wb / (wb @ LUMA)
    return dict(p=p.tolist(), sat=float(s.mean()), wb=wb.tolist(), mean=float(y.mean()))


def film_target(all_stats):
    """What the whole film should sit around: the median shot, nudged towards a healthy exposure."""
    P = np.array([s["p"] for s in all_stats]); med = np.median(P, 0)
    return dict(p50=float(np.clip(med[3], .26, .52)), sat=float(np.median([s["sat"] for s in all_stats])),
                wb=np.median([s["wb"] for s in all_stats], 0).tolist())


def balance_params(s, tgt, strength=0.7):
    """Per-shot exposure / black / white / white-balance / saturation correction towards the film's target.
    Night stays night: big differences are only partly corrected, and every move is capped."""
    p = s["p"]; lo, mid, hi = p[0], max(p[3], .02), p[6]
    bp = np.clip(lo - 0.02, 0, 0.10) * strength; wp = 1 - np.clip(0.94 - hi, 0, 0.22) * strength * 0.8
    m2 = np.clip((mid - bp) / (wp - bp), .02, .95)
    aim = tgt["p50"] if mid > 0.17 else max(mid, 0.55 * mid + 0.45 * min(tgt["p50"], .30))
    gam = np.clip(np.log(aim) / np.log(m2), 0.62, 1.55); gam = 1 + (gam - 1) * strength
    w, neutral = np.array(s["wb"]), np.ones(3)
    goal = 0.6 * neutral + 0.4 * np.array(tgt["wb"])
    gain = np.clip(goal / w, 0.84, 1.19) ** (0.55 * strength); gain = gain / (gain @ LUMA)
    sat = np.clip((tgt["sat"] + .06) / (s["sat"] + .06), 0.82, 1.25) ** (0.5 * strength)
    return dict(bp=float(bp), wp=float(wp), gamma=float(gam), gain=gain.tolist(), sat=float(sat))


def apply_balance(x, b, exposure=0.0, temp=0.0, tint=0.0):
    """exposure in stops, temp >0 warmer / <0 cooler, tint >0 magenta / <0 green (both roughly -1..1)."""
    g = np.array(b["gain"]) * np.array([1 + .10 * temp + .03 * tint, 1 - .05 * tint, 1 - .12 * temp + .03 * tint]); g = g / (g @ LUMA)
    x = np.clip((x - b["bp"]) / (b["wp"] - b["bp"]), 0, 1) * g
    k = 0.8; x = np.where(x > k, k + (1 - k) * (1 - np.exp(-(x - k) / (1 - k))) / (1 - np.exp(-1.0)) * 1.0, x)   # soft shoulder
    x = np.clip(x, 0, 1) ** (b["gamma"] * 2 ** (-0.6 * exposure))
    return saturate(x, b["sat"])


def hsv(x):
    mx, mn = x.max(-1), x.min(-1); d = mx - mn; r, g, b = x[..., 0], x[..., 1], x[..., 2]; e = np.maximum(d, 1e-6)
    h = np.where(mx == r, ((g - b) / e) % 6, np.where(mx == g, (b - r) / e + 2, (r - g) / e + 4)) * 60
    return h, np.where(mx > 0, d / np.maximum(mx, 1e-6), 0), mx


def unhsv(h, s, v):
    h = (h % 360) / 60; c = v * s; x = c * (1 - np.abs(h % 2 - 1)); m = v - c; z = np.zeros_like(c); i = np.floor(h).astype(int) % 6
    t = [(c, x, z), (x, c, z), (z, c, x), (z, x, c), (x, z, c), (c, z, x)]
    return np.stack([np.choose(i, [q[k] for q in t]) for k in range(3)], -1) + m[..., None]


def bump(h, centre, width):
    d = np.abs((h - centre + 180) % 360 - 180); return np.exp(-(d / width) ** 2)


# contrast: S-curve amount; black: lifted floor; split tones in RGB offsets; hue moves: (centre, width, shift deg, sat x, val x)
LOOKS = {
    "teal-orange": dict(contrast=.26, black=.012, shadow=(-.030, .006, .030), high=(.030, .008, -.030), sat=1.06,
                        hues=[(110, 38, 14, .72, .95), (210, 40, -14, .95, .97), (55, 18, -8, .92, 1)]),
    "clean-pro": dict(contrast=.18, black=.006, shadow=(-.006, .000, .008), high=(.008, .003, -.006), sat=1.08,
                      hues=[(110, 35, 6, .88, 1)]),
    "golden-film": dict(contrast=.16, black=.030, shadow=(-.004, .006, .010), high=(.040, .014, -.042), sat=1.0,
                        hues=[(110, 40, -14, .74, .97), (220, 40, -12, .78, .96)]),
    "moody-dark": dict(contrast=.32, black=.020, shadow=(-.016, .002, .018), high=(.012, .004, -.012), sat=.82, gamma=1.13,
                       hues=[(110, 45, 18, .50, .86), (215, 45, -10, .72, .92)]),
    "vivid-travel": dict(contrast=.22, black=.004, shadow=(-.010, .002, .014), high=(.018, .008, -.012), sat=1.20,
                         hues=[(205, 40, -6, 1.12, .97), (100, 35, 6, .96, 1)]),
    "neon-night": dict(contrast=.24, black=.014, shadow=(-.012, -.010, .040), high=(.016, -.006, .014), sat=1.12,
                       hues=[(300, 45, 6, 1.12, 1), (190, 40, 6, 1.12, 1), (100, 35, 30, .65, .92)]),
    "mono": dict(contrast=.34, black=.012, shadow=(0, 0, 0), high=(0, 0, 0), sat=0.0, hues=[]),
    "none": dict(contrast=0, black=0, shadow=(0, 0, 0), high=(0, 0, 0), sat=1.0, hues=[]),
}


def creative(x, name, strength=0.8):
    if name not in LOOKS: raise SystemExit(f"ERROR: unknown look '{name}'. Use {', '.join(LOOKS)}")
    k = LOOKS[name]; src = x; h, s, v = hsv(x)
    skin = bump(h, 22, 16) * np.clip((s - .08) / .12, 0, 1) * np.clip((.78 - s) / .15, 0, 1) * np.clip((v - .15) / .15, 0, 1)
    h2, s2, v2 = h.copy(), s.copy(), v.copy()
    for c, w, dh, ds, dv in k["hues"]:
        m = bump(h, c, w) * np.clip(s / .15, 0, 1) * (1 - .8 * skin)
        h2 = h2 + dh * m; s2 = s2 * (1 + (ds - 1) * m); v2 = v2 * (1 + (dv - 1) * m)
    x = unhsv(h2, np.clip(s2, 0, 1), np.clip(v2, 0, 1))
    y = (x @ LUMA)[..., None]
    if k.get("gamma"): y2 = y ** k["gamma"]; x = x * (y2 / np.maximum(y, 1e-4)); y = y2
    c = k["contrast"]; yc = y - c * np.sin(2 * np.pi * y) / (2 * np.pi) * 0.9           # S-curve on luma, pivot 0.5
    x = np.clip(y + (x - y) * (0.5 + 0.5 * yc / np.maximum(y, 1e-3)).clip(.6, 1.3) + (yc - y), 0, 1)
    sm = ((1 - yc) ** 2.2) * np.clip(yc / .06, .25, 1); hm = yc ** 1.6 * (1 - np.clip((yc - .9) / .1, 0, 1) * .7)
    keep = 1 - .55 * skin[..., None]
    x = x + sm * np.array(k["shadow"]) * keep + hm * np.array(k["high"]) * keep
    x = saturate(np.clip(x, 0, 1), k["sat"])
    if k["sat"] > 0: ys = x @ LUMA; x = saturate(x, 1 - .35 * np.clip((ys - .82) / .18, 0, 1))   # clean whites
    x = k["black"] + x * (1 - k["black"])
    return np.clip(src + (x - src) * (1 if k["sat"] == 0 else strength), 0, 1)      # half-strength black and white looks broken


def grid():
    a = np.linspace(0, 1, N); b, g, r = np.meshgrid(a, a, a, indexing="ij")
    return np.stack([r, g, b], -1)


def write_cube(path, input_kind="rec709", balance=None, look="none", strength=.8, exposure=0., temp=0., tint=0.):
    x = decode_input(grid(), input_kind)
    if balance: x = apply_balance(x, balance, exposure, temp, tint)
    x = creative(x, look, strength)
    if balance is not None or look != "none":
        assert np.isfinite(x).all()
    with open(path, "w") as f:
        f.write(f"LUT_3D_SIZE {N}\n"); np.savetxt(f, x.reshape(-1, 3), fmt="%.6f")


if __name__ == "__main__":
    for k, grey in dict(slog3=.4106, vlog=.4233, logc3=.391, dlog=.3989, flog=.4593, clog3=.3432, applelog=.4882).items():
        print(f"{k:9} middle grey {grey:.3f} -> {float(LOGS[k][0](np.array(grey))):.4f} (want 0.18)")
