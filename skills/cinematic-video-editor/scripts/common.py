"""Shared helpers: probing, decoding, paths. Imported by the other scripts."""
import hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
import numpy as np

CACHE = Path(os.environ.get("CVE_CACHE", Path.home() / ".cache" / "cinematic-video-editor"))
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".mts", ".m2ts", ".mpg", ".mpeg", ".3gp", ".insv", ".lrv"}
FORMATS = {"9x16": (1080, 1920), "16x9": (1920, 1080), "1x1": (1080, 1080), "4x5": (1080, 1350), "9x16-hd": (720, 1280), "16x9-hd": (1280, 720),
           "9x16-4k": (2160, 3840), "16x9-4k": (3840, 2160)}
STD_FPS = [12, 15, 24000 / 1001, 24, 25, 30000 / 1001, 30, 48, 50, 60000 / 1001, 60, 100, 120000 / 1001, 120, 240000 / 1001, 240]


def die(msg):
    sys.exit(f"ERROR: {msg}")


def run(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if r.returncode:
        raise RuntimeError(f"{cmd[0]} failed:\n{r.stderr[-1500:]}")
    return r


def load_json(p, default=None):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else default


def save_json(p, obj):
    def enc(o):
        if isinstance(o, np.integer): return int(o)
        if isinstance(o, np.floating): return round(float(o), 5)
        if isinstance(o, np.ndarray): return o.tolist()
        raise TypeError(type(o))
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(obj, indent=1, default=enc))


def frac(s):
    try:
        a, b = (s.split("/") + ["1"])[:2]
        return float(a) / float(b) if float(b) else 0.0
    except Exception:
        return 0.0


def probe(path):
    """Everything the editor needs to know about one file (display size, i.e. after rotation)."""
    j = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]).stdout)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    out = {"path": str(path), "duration": float(j["format"].get("duration") or 0), "has_audio": bool(a),
           "tags": {k.lower(): str(x)[:80] for k, x in j["format"].get("tags", {}).items()}}
    if not v:
        return out
    avg, nominal = frac(v.get("avg_frame_rate", "0/1")), frac(v.get("r_frame_rate", "0/1"))
    fps = avg or nominal or 30
    near = min(STD_FPS, key=lambda s: abs(s - fps))
    if abs(near - fps) / fps < 0.03: fps = near
    rot = 0
    for sd in v.get("side_data_list", []):
        if "rotation" in sd: rot = int(float(sd["rotation"]))
    rot = rot or int(float(v.get("tags", {}).get("rotate", 0)))
    w, h = v["width"], v["height"]
    sar = frac(v.get("sample_aspect_ratio", "1:1").replace(":", "/")) or 1
    w = int(round(w * sar / 2) * 2)
    if abs(rot) % 180 == 90: w, h = h, w
    trc = v.get("color_transfer", "")
    out.update(width=w, height=h, fps=round(fps, 5), vfr=abs(avg - nominal) / max(nominal, 1) > 0.02 if nominal else False,
               codec=v.get("codec_name"), pix_fmt=v.get("pix_fmt", ""), color_transfer=trc,
               color_primaries=v.get("color_primaries", ""), color_space=v.get("color_space", ""),
               hdr={"arib-std-b67": "hlg", "smpte2084": "pq"}.get(trc, ""),
               ten_bit="10" in v.get("pix_fmt", "") or "12" in v.get("pix_fmt", ""))
    return out


def in_matrix(info):
    """swscale assumes BT.601 when a file is untagged, which shifts skin and greens on HD footage."""
    m = {"bt709": "bt709", "bt2020nc": "bt2020", "bt2020c": "bt2020", "smpte170m": "bt601", "bt470bg": "bt601"}
    return m.get(info.get("color_space", ""), "bt709" if info["height"] >= 720 or info["width"] >= 1200 else "bt601")


def frames(path, w, h, fps=None, start=0.0, dur=None, vf_extra="", pix="rgb24", info=None, vf_full=None):
    """Yield decoded frames as uint8 arrays of size (h, w, 3) or (h, w) for gray. Constant frame rate."""
    vf = vf_full or ",".join(x for x in [f"fps={fps}" if fps else "", f"scale={w}:{h}:flags=area"
                             + (f":in_color_matrix={in_matrix(info)}" if info else ""), vf_extra, f"format={pix}"] if x)
    cmd = ["ffmpeg", "-v", "error", "-nostdin"]
    if start > 0: cmd += ["-ss", f"{start:.5f}"]
    cmd += ["-i", str(path)]
    if dur: cmd += ["-t", f"{dur:.5f}"]
    cmd += ["-an", "-sn", "-vf", vf, "-f", "rawvideo", "-pix_fmt", pix, "-"]
    ch = 1 if pix == "gray" else 3
    size = w * h * ch
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=size)
    try:
        while True:
            b = p.stdout.read(size)
            if len(b) < size: break
            yield np.frombuffer(b, np.uint8).reshape((h, w) if ch == 1 else (h, w, ch))
    finally:
        p.stdout.close(); p.kill(); p.wait()


def fit(w, h, long_side):
    s = min(1.0, long_side / max(w, h))
    return max(2, int(round(w * s / 2)) * 2), max(2, int(round(h * s / 2)) * 2)


def list_videos(paths):
    out = []
    for p in map(Path, paths):
        if p.is_dir():
            out += sorted(q for q in p.rglob("*") if q.suffix.lower() in VIDEO_EXT and not q.name.startswith("."))
        elif p.suffix.lower() in VIDEO_EXT:
            out.append(p)
    return out


def filter_path(p):
    """A path that is safe inside an ffmpeg filter, whatever the folder is called (spaces, apostrophes, accents, C:)."""
    import re, tempfile
    p = Path(p)
    if not re.fullmatch(r"[\w./\\:-]+", str(p), re.ASCII):
        q = Path(tempfile.gettempdir()) / ("cve_" + hashlib.md5(p.read_bytes()).hexdigest()[:16] + p.suffix)
        if not q.exists(): shutil.copy(p, q)
        p = q
    return str(p).replace("\\", "/").replace(":", "\\:")
