"""Camera-motion estimation and L1-optimal stabilisation (the idea behind YouTube's stabiliser, Grundmann 2011).

The shaky camera path is replaced by the closest path made of still, constant-speed and gently accelerating
pieces, i.e. what a tripod, slider or dolly would have done. Bounds keep the crop inside the frame, so no black edges.
"""
import cv2
import numpy as np

cv2.setNumThreads(1)


def spread_features(a, grid=(6, 4), per=14):
    """Corners from every part of the frame, so the background always gets a vote."""
    h, w = a.shape; out = []
    q = cv2.cornerMinEigenVal(a, 5); q = np.where(q >= cv2.dilate(q, np.ones((9, 9))), q, 0)
    thr = max(q.max() * 0.004, 1e-5); gx, gy = grid if w >= h else grid[::-1]
    for j in range(gy):
        for i in range(gx):
            y0, x0 = j * h // gy, i * w // gx
            c = q[y0:(j + 1) * h // gy, x0:(i + 1) * w // gx]; ys, xs = np.nonzero(c > thr)
            if len(ys) > per: k = np.argpartition(-c[ys, xs], per)[:per]; ys, xs = ys[k], xs[k]
            out += [(x + x0, y + y0) for y, x in zip(ys, xs)]
    return np.float32(out).reshape(-1, 1, 2) if out else None


def pair_motion(a, b):
    """Similarity transform a->b between two gray uint8 frames as (dx, dy, angle, log-scale) about the centre, + inlier share."""
    p = spread_features(a)
    if p is None or len(p) < 12: return np.zeros(4), 0.0
    kw = dict(winSize=(21, 21), maxLevel=4, criteria=(3, 25, 0.02))
    q, st, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, **kw)
    r, st2, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None, **kw)
    ok = (st.ravel() == 1) & (st2.ravel() == 1) & (np.abs(p - r).reshape(-1, 2).max(1) < 0.7)
    if ok.sum() < 10: return np.zeros(4), 0.0
    c = np.array([a.shape[1] / 2, a.shape[0] / 2], np.float32)
    P, Q = p.reshape(-1, 2)[ok] - c, q.reshape(-1, 2)[ok] - c
    M, inl = cv2.estimateAffinePartial2D(P, Q, method=cv2.RANSAC, ransacReprojThreshold=0.8, maxIters=1500, confidence=0.999, refineIters=20)
    if M is None: return np.zeros(4), 0.0
    s = float(np.hypot(M[0, 0], M[1, 0]))
    if not 0.8 < s < 1.25: return np.zeros(4), 0.0
    # A big moving subject can outvote the background. If a good share of points all over the frame did not
    # move while the winning motion says they did, the camera was still.
    still = np.abs(Q - P).max(1) < 0.25
    if np.hypot(M[0, 2], M[1, 2]) > 1.0 and still.mean() > 0.28 and np.ptp(P[still], 0).min() > 0.45 * min(a.shape): return np.zeros(4), float(still.mean())
    return np.array([M[0, 2], M[1, 2], np.arctan2(M[1, 0], M[0, 0]), np.log(s)]), float(inl.mean())


def l1_path(c, bound, w=(8.0, 1.0, 60.0)):
    """Smooth 1-D path p with |p-c| <= bound, minimising |velocity|, |acceleration|, |jerk| in L1."""
    from scipy.optimize import linprog
    from scipy.sparse import diags, eye, bmat
    n = len(c)
    if n < 6 or bound <= 0 or np.ptp(c) < 1e-6: return c.copy()
    scale = max(np.abs(np.diff(c)).max(), 1e-9); cc, bb = (c - c[0]) / scale, bound / scale
    D = [eye(n, format="csr")]
    for _ in range(3): D.append(diags([-1.0, 1.0], [0, 1], shape=(D[-1].shape[0] - 1, D[-1].shape[0])).tocsr() @ D[-1])
    m = [n - 1, n - 2, n - 3]
    cost = np.concatenate([np.zeros(n)] + [np.full(m[k], w[k]) for k in range(3)])
    rows = []
    for k in range(3):
        for sg in (1, -1):
            rows.append([sg * D[k + 1]] + [-eye(m[k]) if j == k else None for j in range(3)])
    A = bmat(rows, format="csr")
    r = linprog(cost, A_ub=A, b_ub=np.zeros(A.shape[0]),
                bounds=[(x - bb, x + bb) for x in cc] + [(0, None)] * sum(m), method="highs", options={"time_limit": 20})
    if r.x is None: return c.copy()
    return r.x[:n] * scale + c[0]


def gauss(x, sigma):
    from scipy.ndimage import gaussian_filter1d
    return gaussian_filter1d(x, sigma, axis=0, mode="nearest") if sigma > 0 else x


def jitter(c, fps):
    """The part of a camera path that no smooth move explains: what is left after a local cubic fit (about >0.9 Hz)."""
    from scipy.signal import savgol_filter
    w = int(round(1.3 * fps)) | 1; w = min(w, len(c) - (1 - len(c) % 2))
    if w < 7: return np.zeros_like(c)
    return c - savgol_filter(c, w, 3, axis=0, mode="interp")


def shake_level(steps, fps, width):
    """Camera jitter in % of frame width (RMS). <0.03 tripod or gimbal, 0.03-0.12 handheld, 0.12-0.45 shaky, more = wild."""
    if len(steps) < 8: return 0.0
    hf = jitter(np.cumsum(steps, 0), fps)
    return float(100 * np.sqrt((hf[:, 0] ** 2 + hf[:, 1] ** 2 + (hf[:, 2] * width * 0.35) ** 2).mean()) / width)


def smooth_path(steps, fps, w, h, strength=1.0, max_zoom=1.22):
    """steps: per-frame motion (n,4). Returns per-frame corrections (dx,dy,da,ds) source->stabilised at the same scale."""
    n = len(steps)
    if n < 6 or strength <= 0 or shake_level(steps, fps, w) < 0.02: return np.zeros((n, 4))   # tripod: keep every pixel
    c = np.cumsum(steps, 0)
    margin = (1 - 1 / max_zoom) / 2
    # room for x/y shrinks with the rotation we also allow
    bounds = [0.80 * margin * w, 0.80 * margin * h, np.radians(1.6), 0.02]
    p = np.stack([l1_path(c[:, k], bounds[k]) for k in range(4)], 1)
    g = gauss(p, 0.22 * fps)                                   # round the corners between path pieces
    g = np.clip(g, c - np.array(bounds) * 1.1, c + np.array(bounds) * 1.1)
    g = gauss(g, 0.08 * fps)
    return (g - c) * strength


def corr_matrix(d, w, h):
    """3x3 source->stabilised for one frame's correction, about the frame centre."""
    a, s = d[2], np.exp(d[3]); C, S = s * np.cos(a), s * np.sin(a); cx, cy = w / 2, h / 2
    return np.array([[C, -S, d[0] + cx - C * cx + S * cy], [S, C, d[1] + cy - S * cx - C * cy], [0, 0, 1.0]])


def exact_corrections(steps, d, w, h):
    """Turn the smoothed path into exact per-frame matrices. Adding up angles and shifts separately leaves a visible
    wobble (rotation times offset), so the matrices are chained: each stabilised step equals the smooth step."""
    n = len(steps); B = np.empty((n, 3, 3)); smooth_steps = steps + np.diff(d, axis=0, prepend=d[:1])
    B[0] = corr_matrix(d[0], w, h)
    for i in range(1, n): B[i] = corr_matrix(smooth_steps[i], w, h) @ B[i - 1] @ np.linalg.inv(corr_matrix(steps[i], w, h))
    c = np.array([w / 2, h / 2, 1]); e = np.empty((n, 4))
    for i in range(n): e[i, :2] = (B[i] @ c)[:2] - c[:2]; e[i, 2] = np.arctan2(B[i, 1, 0], B[i, 0, 0]); e[i, 3] = np.log(np.hypot(B[i, 0, 0], B[i, 1, 0]))
    return B, e


def helps(grays, B, k):
    """Independent proof that stabilising works: with the right motion the background sits still, so frame differences
    shrink. If the tracker followed a moving arm or a passing car they grow, and stabilising must be switched off.
    grays: small gray frames; B: source->stabilised matrices in full-size pixels; k: full-size / small-size scale."""
    h, w = grays[0].shape; S, Si = np.diag([k, k, 1.0]), np.diag([1 / k, 1 / k, 1.0]); W = []
    for g, m in zip(grays, B): W.append(cv2.warpAffine(g, (Si @ m @ S)[:2], (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))
    def score(F):
        out = []
        for lag in (1, 5):
            for i in range(0, len(F) - lag, 2):
                d = cv2.absdiff(F[i], F[i + lag])[h // 10:-h // 10, w // 10:-w // 10]; out.append(np.median(cv2.resize(d, (12, 8), interpolation=cv2.INTER_AREA)))
        return float(np.mean(out))
    a, b = score(grays), score(W); return b <= a * 1.02 + .02, a, b
