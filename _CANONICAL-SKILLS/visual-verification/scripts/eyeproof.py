#!/usr/bin/env python3
"""eyeproof: turn "it looks like..." into a number, for images, video, 3D models and games.

A vision model sees a few downscaled stills. It miscounts, misjudges small gaps
and offsets, and cannot see time. This tool measures the pixels instead, prints
JSON, and writes labelled views in SOURCE pixel coordinates for a second look.

  eyeproof look IMG                    size, blank, clipping, sharpness, bars, colours, alpha
  eyeproof view IMG --box X,Y,W,H      enlarged crop with a source-pixel ruler
  eyeproof compare A B                 SSIM, colour difference, shift, changed boxes, heat map
  eyeproof measure IMG --box ... --box ...   colour, contrast ratio, gaps and alignment of boxes
  eyeproof count IMG                   separate blobs (by colour or against the background)
  eyeproof find IMG PART               is PART in IMG, where, at what scale
  eyeproof text IMG                    words with boxes (Windows OCR)
  eyeproof video CLIP                  pacing, freezes, cuts, one-frame glitches, flicker, pops, loop seam
  eyeproof frames CLIP --around T      consecutive frames with timestamps and what changed between them
  eyeproof track CLIP --box X,Y,W,H    path of one object: drift, jumps, speed, gravity fit
  eyeproof model FILE.glb              twelve sides of a 3D asset: projected picture, smears, holes, clipping, warped poses
  eyeproof windows | record OUT        list windows; record one (or a still) without focusing it
  eyeproof canary new|check DIR        what can this session's vision really read?

Every measuring command takes --expect "key op value" (repeatable), for example
--expect "ssim >= 0.98" --expect "regions_total == 0". Exit codes: 0 measured and
every expectation held, 2 usage, 3 input missing or unreadable, 4 a tool is
missing, 5 an expectation failed. The source file is never written to.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VERSION = "1.2.0"
PACKAGES = ("numpy", "opencv-python-headless")
EDGE = 1568  # longest edge that current vision models read without downscaling on the standard tier
FONT = 0     # cv2.FONT_HERSHEY_SIMPLEX


class Problem(Exception):
    def __init__(self, code, message, fix=""):
        super().__init__(message)
        self.code, self.fix = code, fix


def load_libraries():
    """numpy + OpenCV from this Python, else the same command again under uv, which caches them."""
    global np, cv2
    try:
        import numpy as np
        import cv2
        return
    except ImportError as exc:
        missing = str(exc)
    uv = shutil.which("uv")
    if uv and not os.environ.get("EYEPROOF_UV"):
        cmd = [uv, "run", "--no-project", "--quiet"]
        for name in PACKAGES:
            cmd += ["--with", name]
        env = dict(os.environ, EYEPROOF_UV="1")
        sys.exit(subprocess.call(cmd + ["python", os.path.abspath(__file__)] + sys.argv[1:], env=env))
    raise Problem(4, "numpy and OpenCV are needed: " + missing,
                  "python -m pip install " + " ".join(PACKAGES) + "   (or install uv)")


# ------------------------------------------------------------------ input and output

def read_image(path):
    """(BGR uint8, alpha or None). Reads non-ASCII paths, 16-bit and grey files."""
    p = Path(path)
    if not p.is_file():
        raise Problem(3, "no such file: %s" % path)
    img = cv2.imdecode(np.fromfile(str(p), np.uint8), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise Problem(3, "not an image OpenCV can read: %s" % path,
                      "convert it first, e.g. magick in.dds out.png")
    if img.dtype == np.uint8 and (img.ndim == 2 or img.shape[2] == 3):
        img = cv2.imdecode(np.fromfile(str(p), np.uint8), cv2.IMREAD_COLOR)  # applies the EXIF rotation
    if img.dtype != np.uint8:
        top = float(np.iinfo(img.dtype).max) if img.dtype.kind in "iu" else 1.0
        img = np.clip(img.astype(np.float32) / top * 255.0, 0, 255).astype(np.uint8)
    alpha = None
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    elif img.shape[2] == 4:
        img, alpha = img[:, :, :3].copy(), img[:, :, 3].copy()
    return img, alpha


def backed(img, alpha, back=None):
    """(picture, backdrop): a transparent picture on white or black, whichever its drawing stands out from."""
    if alpha is None or alpha.min() >= 250:
        return img, None
    solid = img[alpha > 128]
    if back is None:
        back = 255 if not len(solid) or solid.mean() < 128 else 0
    k = alpha[..., None] / 255.0
    return (img * k + back * (1 - k)).round().astype(np.uint8), back


def backdrop_note(back):
    return {} if back is None else {"transparent_shown_on": "white" if back else "black"}


def exact_pixels(path):
    """Colour and alpha at the file's own depth, for `identical`."""
    data = np.fromfile(str(path), np.uint8)
    raw = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    if raw.dtype == np.uint8 and (raw.ndim == 2 or raw.shape[2] == 3):
        raw = cv2.imdecode(data, cv2.IMREAD_COLOR)  # the same EXIF rotation as read_image, so --box means the same place
    raw = cv2.merge([raw] * 3) if raw.ndim == 2 else raw
    if raw.shape[2] == 3:
        full = np.iinfo(raw.dtype).max if raw.dtype.kind in "ui" else 1
        raw = np.dstack([raw, np.full(raw.shape[:2], full, raw.dtype)])
    return raw


def out_path(args, source, suffix):
    if getattr(args, "out", None):
        target = Path(args.out)
    else:
        folder = Path(tempfile.gettempdir()) / "eyeproof"
        folder.mkdir(parents=True, exist_ok=True)
        asked = [os.path.abspath(str(source))] + sorted((k, str(v)) for k, v in vars(args).items() if k != "fn")
        target = folder / ("%s-%s-%s.png" % (Path(source).stem[:60], suffix, hashlib.sha256(repr(asked).encode()).hexdigest()[:8]))
    sources = [getattr(args, name, None) for name in ("image", "other", "clip", "model", "compare")]
    sources += [s.partition("=")[2] or s for s in getattr(args, "reference", None) or []] + (getattr(args, "reference", None) or [])
    for src in sources:
        if src and Path(src).exists() and target.exists() and os.path.samefile(src, target):
            raise Problem(2, "--out is the source file", "name another output")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def write_image(path, img):
    ok, data = cv2.imencode(Path(path).suffix or ".png", img)
    if not ok:
        raise Problem(2, "cannot encode %s" % path, "use a .png output")
    data.tofile(str(path))
    return str(path)


def fit(img, edge):
    h, w = img.shape[:2]
    scale = min(1.0, edge / max(h, w))
    if scale == 1.0:
        return img
    return cv2.resize(img, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv2.INTER_AREA)


def label(img, text, x, y, size=0.5, colour=(255, 255, 255)):
    cv2.putText(img, text, (int(x), int(y)), FONT, size, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, text, (int(x), int(y)), FONT, size, colour, 1, cv2.LINE_AA)


def parse_box(text, shape=None):
    try:
        x, y, w, h = (int(round(float(v))) for v in text.split(","))
    except (ValueError, OverflowError):
        raise Problem(2, "a box is X,Y,W,H in source pixels, got %r" % text)
    if w <= 0 or h <= 0:
        raise Problem(2, "box width and height must be positive: %s" % text)
    if shape is not None:
        height, width = shape[:2]
        if x < 0 or y < 0 or x + w > width or y + h > height:
            raise Problem(2, "box %s leaves the %dx%d picture" % (text, width, height))
    return x, y, w, h


def parse_colour(text):
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", text.strip())
    if not m:
        raise Problem(2, "a colour is #rrggbb, got %r" % text)
    v = int(m.group(1), 16)
    return np.array([[[v & 255, (v >> 8) & 255, v >> 16]]], np.uint8)


def hexed(bgr):
    b, g, r = (int(round(float(v))) for v in bgr[:3])
    return "#%02x%02x%02x" % (r, g, b)


def r(value, digits=3):
    value = float(value)
    return round(value, digits) if math.isfinite(value) else None


# ------------------------------------------------------------------ image maths

def lab(img):
    return cv2.cvtColor(img.astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)


def delta_e(a, b):
    """CIEDE2000 between two Lab arrays (Sharma 2005)."""
    L1, a1, b1 = (a[..., i].astype(np.float64) for i in range(3))
    L2, a2, b2 = (b[..., i].astype(np.float64) for i in range(3))
    c_mean = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    g = 0.5 * (1 - np.sqrt(c_mean ** 7 / (c_mean ** 7 + 25.0 ** 7)))
    a1, a2 = a1 * (1 + g), a2 * (1 + g)
    c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
    h1, h2 = np.degrees(np.arctan2(b1, a1)) % 360, np.degrees(np.arctan2(b2, a2)) % 360
    grey = c1 * c2 == 0
    dh = (h2 - h1 + 180) % 360 - 180
    dh = np.where(grey, 0, dh)
    dH = 2 * np.sqrt(c1 * c2) * np.sin(np.radians(dh) / 2)
    dL, dC = L2 - L1, c2 - c1
    L, C = (L1 + L2) / 2, (c1 + c2) / 2
    h = np.where(grey, h1 + h2, (h1 + dh / 2) % 360)
    T = (1 - 0.17 * np.cos(np.radians(h - 30)) + 0.24 * np.cos(np.radians(2 * h))
         + 0.32 * np.cos(np.radians(3 * h + 6)) - 0.20 * np.cos(np.radians(4 * h - 63)))
    SL = 1 + 0.015 * (L - 50) ** 2 / np.sqrt(20 + (L - 50) ** 2)
    SC, SH = 1 + 0.045 * C, 1 + 0.015 * C * T
    RC = 2 * np.sqrt(C ** 7 / (C ** 7 + 25.0 ** 7))
    RT = -np.sin(np.radians(60 * np.exp(-((h - 275) / 25) ** 2))) * RC
    return np.sqrt(np.maximum(0, (dL / SL) ** 2 + (dC / SC) ** 2 + (dH / SH) ** 2 + RT * (dC / SC) * (dH / SH)))


def ssim_map(a, b):
    a, b = a.astype(np.float64), b.astype(np.float64)
    blur = lambda v: cv2.GaussianBlur(v, (11, 11), 1.5)  # noqa: E731
    ma, mb = blur(a), blur(b)
    va, vb, cov = blur(a * a) - ma * ma, blur(b * b) - mb * mb, blur(a * b) - ma * mb
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    return ((2 * ma * mb + c1) * (2 * cov + c2)) / ((ma * ma + mb * mb + c1) * (va + vb + c2))


def shift_between(a, b):
    """(dx, dy, confidence): how far b's content moved relative to a, in pixels."""
    a, b = a.astype(np.float32), b.astype(np.float32)
    window = cv2.createHanningWindow((a.shape[1], a.shape[0]), cv2.CV_32F)
    (dx, dy), response = cv2.phaseCorrelate(a, b, window)
    return dx, dy, response


def blobs(mask, min_area):
    count, _, stats, centres = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    rows = [(int(s[4]), [int(s[0]), int(s[1]), int(s[2]), int(s[3])], [r(c[0], 1), r(c[1], 1)])
            for s, c in zip(stats[1:count], centres[1:count]) if s[4] >= min_area]
    return sorted(rows, key=lambda row: -row[0])


def luminance(bgr):
    v = np.asarray(bgr[:3], np.float64)[::-1] / 255.0
    v = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
    return float(v @ np.array([0.2126, 0.7152, 0.0722]))


def two_tones(region):
    """The two main colours of a region (text and its background), most common first."""
    data = region.reshape(-1, 3).astype(np.float32)
    if len(data) > 20000:
        data = data[np.linspace(0, len(data) - 1, 20000).astype(int)]
    if len(np.unique(data, axis=0)) < 2:
        return data[0], data[0], 1.0
    cv2.setRNGSeed(7)
    _, labels, centres = cv2.kmeans(data, 2, None, (3, 30, 0.5), 3, cv2.KMEANS_PP_CENTERS)
    share = float(np.mean(labels == 0))
    order = (0, 1) if share >= 0.5 else (1, 0)
    # Anti-aliased edges pull a cluster centre towards the other colour: use each cluster's outer core.
    cores = []
    for i, keep in zip(order, (50, 75)):  # the rarer one is the text: mostly edge pixels when it is small; higher picks up JPEG ringing
        mine, other = data[labels.ravel() == i], centres[1 - i]
        far = np.linalg.norm(mine - other, axis=1)
        cores.append(np.median(mine[far >= np.percentile(far, keep)], axis=0))
    return cores[0], cores[1], max(share, 1 - share)


# ------------------------------------------------------------------ image commands

def cmd_look(args):
    img, alpha = read_image(args.image)
    img, back = backed(img, alpha)
    h, w = img.shape[:2]
    grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    small = fit(img, 256)
    data = (small.reshape(-1, 3) // 32).astype(np.int32)
    keys, counts = np.unique(data @ np.array([1, 8, 64]), return_counts=True)
    codes = data @ np.array([1, 8, 64])
    palette = [{"colour": hexed(small.reshape(-1, 3)[codes == k].mean(0)), "share": r(c / len(data))}
               for k, c in sorted(zip(keys, counts), key=lambda kc: -kc[1])[:6]]
    rows, cols = grey.std(1) > 3, grey.std(0) > 3
    flat_top = int(np.argmax(rows)) if rows.any() else h
    flat_bottom = int(np.argmax(rows[::-1])) if rows.any() else 0
    flat_left = int(np.argmax(cols)) if cols.any() else w
    flat_right = int(np.argmax(cols[::-1])) if cols.any() else 0
    std = float(grey.std())
    result = {
        "image": str(args.image), "width": w, "height": h, "mean_luma": r(grey.mean(), 1), "luma_std": r(std, 2),
        "blank": bool(std < 2.0), "black_share": r(np.mean(grey <= 4)), "white_share": r(np.mean(grey >= 251)),
        "sharpness": r(cv2.Laplacian(grey, cv2.CV_64F).var(), 1),
        "flat_border": {"top": flat_top, "bottom": flat_bottom, "left": flat_left, "right": flat_right},
        "colours": palette,
    }
    if alpha is not None:
        ys, xs = np.nonzero(alpha > 8)
        result["alpha"] = {"opaque_share": r(np.mean(alpha >= 250)), "clear_share": r(np.mean(alpha <= 5)),
                           "content_box": [int(xs.min()), int(ys.min()), int(np.ptp(xs) + 1), int(np.ptp(ys) + 1)]
                           if len(xs) else None, **backdrop_note(back)}
    result["note"] = "sharpness only compares versions of the same picture; it has no absolute good value"
    return result


def cmd_view(args):
    img, back = backed(*read_image(args.image))
    x, y, w, h = parse_box(args.box, img.shape) if args.box else (0, 0, img.shape[1], img.shape[0])
    crop = img[y:y + h, x:x + w]
    zoom = args.zoom or max(0.01, min(16.0, (args.edge - 60) / max(w, h)))
    if zoom >= 1:
        zoom = max(1, int(zoom))
    size = (max(1, round(w * zoom)), max(1, round(h * zoom)))
    view = cv2.resize(crop, size, interpolation=cv2.INTER_NEAREST if zoom >= 1 else cv2.INTER_AREA)
    left, top = 56, 26
    canvas = np.full((size[1] + top, size[0] + left, 3), 24, np.uint8)
    canvas[top:, left:] = view
    step = next((s for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000) if s * zoom >= 70), 10000)
    for gx in range(-(-x // step) * step, x + w, step):
        px = left + int((gx - x) * zoom)
        cv2.line(canvas, (px, top - 6), (px, canvas.shape[0] - 1 if args.grid else top), (90, 220, 255), 1)
        label(canvas, str(gx), px + 2, 14, 0.42)
    for gy in range(-(-y // step) * step, y + h, step):
        py = top + int((gy - y) * zoom)
        cv2.line(canvas, (left - 6, py), (canvas.shape[1] - 1 if args.grid else left, py), (90, 220, 255), 1)
        label(canvas, str(gy), 2, py + 12, 0.42)
    path = write_image(out_path(args, args.image, "view"), canvas)
    return {"view": path, "box": [x, y, w, h], "zoom": r(zoom), "ruler_step_px": step, **backdrop_note(back),
            "note": "ruler numbers are source pixels; each source pixel is a flat square when zoom is 1 or more"}


def cmd_compare(args):
    a, alpha_a = read_image(args.image)
    b, alpha_b = read_image(args.other)
    result = {"a": str(args.image), "b": str(args.other), "size_a": [a.shape[1], a.shape[0]],
              "size_b": [b.shape[1], b.shape[0]], "same_size": a.shape == b.shape}
    raw_a, raw_b = exact_pixels(args.image), exact_pixels(args.other)
    other_back = None
    if alpha_a is not None or alpha_b is not None:
        alpha_a, alpha_b = (np.full(p.shape[:2], 255, np.uint8) if v is None else v for p, v in ((a, alpha_a), (b, alpha_b)))
        back = backed(a, alpha_a)[1]
        back = backed(b, alpha_b)[1] if back is None else back
        if back is not None and a.shape == b.shape and not args.align:
            other_back = [backed(a, alpha_a, 255 - back)[0], backed(b, alpha_b, 255 - back)[0]]
        a, b = backed(a, alpha_a, back)[0], backed(b, alpha_b, back)[0]
    if a.shape != b.shape:
        b = cv2.resize(b, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA)
        result["note_size"] = "B was resized to A before measuring"
    x = y = 0
    if args.box:
        x, y, w, h = parse_box(args.box, a.shape)
        a, b = a[y:y + h, x:x + w], b[y:y + h, x:x + w]
        raw_a, raw_b = raw_a[y:y + h, x:x + w], raw_b[y:y + h, x:x + w]
        other_back = other_back and [p[y:y + h, x:x + w] for p in other_back]
        result["box"] = [x, y, w, h]
    if min(a.shape[:2]) < 11:
        raise Problem(2, "the compared area must be at least 11x11 pixels")
    ga, gb = (cv2.cvtColor(v, cv2.COLOR_BGR2GRAY) for v in (a, b))
    dx, dy, confidence = shift_between(ga, gb)
    moved = confidence > 0.3 and math.hypot(dx, dy) >= 0.5
    result["shift"] = {"dx": r(dx, 2), "dy": r(dy, 2), "confidence": r(confidence), "moved": bool(moved)}
    if args.align and moved:
        warp = np.float32([[1, 0, -dx], [0, 1, -dy]])
        b = cv2.warpAffine(b, warp, (b.shape[1], b.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        gb = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
        result["aligned"] = True
    diff = np.abs(a.astype(np.int16) - b.astype(np.int16))
    mse = float(np.mean(diff.astype(np.float64) ** 2))
    de = delta_e(lab(a), lab(b))
    if other_back is not None:  # a white part added on transparency shows only on black, a black one only on white
        de = np.maximum(de, delta_e(lab(other_back[0]), lab(other_back[1])))
    mask = (de > args.threshold).astype(np.uint8)
    joined = cv2.dilate(mask, np.ones((5, 5), np.uint8))
    regions = []
    for area, box, _ in blobs(joined, args.min_area):
        bx, by, bw, bh = box
        inside = de[by:by + bh, bx:bx + bw]
        if mask[by:by + bh, bx:bx + bw].any():
            regions.append({"box": [bx + x, by + y, bw, bh], "peak_delta_e": r(inside.max(), 1),
                            "changed_px": int(mask[by:by + bh, bx:bx + bw].sum())})
    result.update({
        "identical": raw_a.dtype == raw_b.dtype and np.array_equal(raw_a, raw_b), "ssim": r(ssim_map(ga, gb).mean(), 4),
        "psnr_db": r(10 * math.log10(255 ** 2 / mse), 2) if mse else None, "mean_abs_diff": r(diff.mean(), 3),
        "delta_e": {"mean": r(de.mean(), 2), "p95": r(np.percentile(de, 95), 2), "max": r(de.max(), 2)},
        "changed_share": r(mask.mean(), 5), "regions_total": len(regions), "regions": regions[:12],
    })
    if alpha_a is not None and alpha_b is not None and alpha_a.shape == alpha_b.shape:
        result["alpha_max_diff"] = int(np.abs(alpha_a.astype(int) - alpha_b.astype(int)).max())
    heat = cv2.applyColorMap(np.clip(de * 6, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    panels = []
    for name, panel in (("A", a.copy()), ("B", b.copy()), ("difference", heat)):
        scale = min(1.0, (args.edge / 3) / max(panel.shape[:2]))
        for row in regions[:12]:
            bx, by, bw, bh = row["box"]
            cv2.rectangle(panel, (bx - x, by - y), (bx - x + bw, by - y + bh), (0, 255, 255), max(1, round(1 / scale)))
        panel = fit(panel, int(args.edge / 3))
        label(panel, name, 6, 18)
        panels.append(panel)
    result["view"] = write_image(out_path(args, args.image, "compare"), np.hstack(panels))
    result["note"] = "delta E 2000: about 1 is just noticeable side by side, above 5 is plainly another colour"
    return result


def cmd_measure(args):
    img, back = backed(*read_image(args.image))
    result = {"image": str(args.image), "size": [img.shape[1], img.shape[0]], "boxes": [], **backdrop_note(back)}
    boxes = [parse_box(b, img.shape) for b in args.box or []]
    for x, y, w, h in boxes:
        region = img[y:y + h, x:x + w]
        main, second, share = two_tones(region)
        la, lb = sorted((luminance(main), luminance(second)), reverse=True)
        result["boxes"].append({
            "box": [x, y, w, h], "mean": hexed(region.reshape(-1, 3).mean(0)), "main": hexed(main),
            "second": hexed(second), "main_share": r(share), "contrast_ratio": r((la + 0.05) / (lb + 0.05), 2),
            "centre": [x + w / 2, y + h / 2]})
    if boxes:
        result["contrast_min"] = min(row["contrast_ratio"] for row in result["boxes"])
    pairs = []
    for i, (ax, ay, aw, ah) in enumerate(boxes):
        for j in range(i + 1, len(boxes)):
            bx, by, bw, bh = boxes[j]
            gap_x = max(bx - (ax + aw), ax - (bx + bw))
            gap_y = max(by - (ay + ah), ay - (by + bh))
            pairs.append({"pair": [i, j], "gap_x": gap_x, "gap_y": gap_y, "overlap": gap_x < 0 and gap_y < 0,
                          "left": bx - ax, "right": bx + bw - ax - aw, "top": by - ay, "bottom": by + bh - ay - ah,
                          "centre_dx": bx + bw / 2 - ax - aw / 2, "centre_dy": by + bh / 2 - ay - ah / 2,
                          "size_ratio": [r(bw / aw), r(bh / ah)]})
    if pairs:
        result["pairs"] = pairs[:40]
        result["overlaps"] = sum(p["overlap"] for p in pairs)
        result["note"] = "gaps and alignment are only as exact as the boxes given: take them from count, find, text or the DOM"
    points = []
    for text in args.point or []:
        x, y, _, _ = parse_box(text + ",1,1", img.shape)
        points.append({"point": [x, y], "colour": hexed(img[y, x])})
    if points:
        result["points"] = points
        if len(points) == 2:
            (x1, y1), (x2, y2) = points[0]["point"], points[1]["point"]
            pair = lab(np.array([[img[y1, x1], img[y2, x2]]], np.uint8))
            result["distance_px"] = r(math.hypot(x2 - x1, y2 - y1), 2)
            result["angle_deg"] = r(math.degrees(math.atan2(y1 - y2, x2 - x1)), 2)
            result["points_delta_e"] = r(delta_e(pair[:, :1], pair[:, 1:])[0, 0], 2)
    if args.symmetry:
        x, y, w, h = boxes[0] if boxes else (0, 0, img.shape[1], img.shape[0])
        region = img[y:y + h, x:x + w]
        de = delta_e(lab(region), lab(region[:, ::-1]))
        result["mirror"] = {"mean_delta_e": r(de.mean(), 2), "asymmetric_share": r((de > 5).mean())}
    if not (boxes or points or args.symmetry):
        raise Problem(2, "nothing to measure", "pass --box X,Y,W,H, --point X,Y (two for a distance) or --symmetry")
    return result


def cmd_count(args):
    img, alpha = read_image(args.image)
    ox = oy = 0
    if args.box:
        ox, oy, w, h = parse_box(args.box, img.shape)
        img = img[oy:oy + h, ox:ox + w]
        alpha = alpha[oy:oy + h, ox:ox + w] if alpha is not None else None
    if args.colour:
        mask = delta_e(lab(img), np.broadcast_to(lab(parse_colour(args.colour)), img.shape)) <= args.tolerance
        if alpha is not None:
            mask &= alpha > 32  # a clear pixel has no colour
        how = "within delta E %g of %s" % (args.tolerance, args.colour)
    elif alpha is not None and (alpha <= 5).mean() > 0.02:
        mask, how = alpha > 32, "opaque pixels"
    else:
        border = np.concatenate([img[0], img[-1], img[:, 0], img[:, -1]])
        back = np.median(border, axis=0).astype(np.uint8).reshape(1, 1, 3)
        mask = delta_e(lab(img), np.broadcast_to(lab(back), img.shape)) > args.tolerance
        how = "further than delta E %g from the border colour %s" % (args.tolerance, hexed(back[0, 0]))
    mask = mask.astype(np.uint8)
    if args.join:
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((args.join * 2 + 1,) * 2, np.uint8))
    everything = blobs(mask, 1)
    rows = [row for row in everything if row[0] >= args.min_area]
    result = {"image": str(args.image), "rule": how, "count": len(rows), "covered_share": r(mask.mean(), 4),
              "ignored_smaller_than_min_area": len(everything) - len(rows)}
    if rows:
        median = float(np.median([row[0] for row in rows]))
        merged = [row for row in rows if len(rows) >= 3 and row[0] > 1.7 * median]
        result["area_median"] = r(median, 1)
        result["possibly_merged"] = len(merged) if len(rows) >= 3 else None  # needs others to compare with
        result["items"] = [{"box": [b[0] + ox, b[1] + oy, b[2], b[3]], "area": area}
                           for area, b, _ in sorted(rows, key=lambda row: (row[1][1], row[1][0]))[:60]]
    view = img.copy()
    size = max(0.4, max(view.shape[:2]) / 1600)
    for n, (_, (bx, by, bw, bh), _) in enumerate(sorted(rows, key=lambda row: (row[1][1], row[1][0])), 1):
        cv2.rectangle(view, (bx, by), (bx + bw, by + bh), (0, 0, 255), max(1, round(size)))
        label(view, str(n), bx, max(12, by - 3), size)
    result["view"] = write_image(out_path(args, args.image, "count"), fit(view, args.edge))
    result["note"] = ("look at the numbered view before trusting the count: touching items merge (see possibly_merged) "
                      "and texture splits; tune --colour, --tolerance, --min-area, --join")
    return result


def cmd_find(args):
    img, _ = backed(*read_image(args.image))
    part, alpha = read_image(args.other)
    mask = (alpha > 128).astype(np.float32) if alpha is not None and (alpha <= 128).any() else None
    grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    small = cv2.cvtColor(part, cv2.COLOR_BGR2GRAY).astype(np.float32)
    if small.std() < 1:
        raise Problem(2, "the part is one flat colour; use count --colour instead")
    scales = [1.0] if args.exact else [round(0.4 * 1.06 ** i, 4) for i in range(33)] + [1.0]
    best = (-2.0, None)
    maps = {}
    for scale in scales:
        w, h = round(small.shape[1] * scale), round(small.shape[0] * scale)
        if min(w, h) < 6 or w > grey.shape[1] or h > grey.shape[0]:
            continue
        way = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
        template = small if scale == 1.0 else cv2.resize(small, (w, h), interpolation=way)
        m = None if mask is None else (cv2.resize(mask, (w, h), interpolation=cv2.INTER_NEAREST) if scale != 1 else mask)
        score = np.nan_to_num(cv2.matchTemplate(grey, template, cv2.TM_CCOEFF_NORMED, mask=m), nan=-1, posinf=-1, neginf=-1)
        maps[scale] = (score, w, h)
        if score.max() > best[0]:
            best = (float(score.max()), scale)
    if best[1] is None:
        raise Problem(2, "the part is larger than the picture at every scale tried")
    score, w, h = maps[best[1]]
    score, hits, wrong = score.copy(), [], 0
    want = lab(cv2.resize(part, (w, h), interpolation=cv2.INTER_AREA))
    solid = np.ones((h, w), bool) if mask is None else cv2.resize(mask, (w, h), interpolation=cv2.INTER_NEAREST) > 0
    while len(hits) + wrong < 50:
        _, peak, _, (px, py) = cv2.minMaxLoc(score)
        if peak < args.score:
            break
        # A small shape correlates with many things in grey; the colours have to agree as well.
        off = float(delta_e(want, lab(img[py:py + h, px:px + w]))[solid].mean())
        if off <= args.tolerance:
            hits.append({"box": [px, py, w, h], "score": r(peak), "delta_e": r(off, 1)})
        else:
            wrong += 1
        score[max(0, py - h // 2):py + h // 2 + 1, max(0, px - w // 2):px + w // 2 + 1] = -1
    return {"image": str(args.image), "part": str(args.other), "found": bool(hits), "matches": len(hits),
            "best_score": r(best[0]), "scale": best[1], "hits": hits[:20], "right_shape_wrong_colour": wrong,
            "note": "rotated copies are not searched; a tinted copy shows up under right_shape_wrong_colour"}


OCR_SCRIPT = r"""
param([string]$Path, [string]$Language)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics,ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$as = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, $type) { $t = $as.MakeGenericMethod($type).Invoke($null, @($op)); $null = $t.Wait(-1); $t.Result }
$file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Path)) ([Windows.Storage.StorageFile])
$stream = Wait-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Wait-Op ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
if ($Language) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage((New-Object Windows.Globalization.Language $Language)) }
else { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (-not $engine) { throw 'no OCR language pack for that language' }
$found = Wait-Op ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$lines = @($found.Lines | ForEach-Object { @{ text = $_.Text; words = @($_.Words | ForEach-Object { @{ text = $_.Text; box = @($_.BoundingRect.X, $_.BoundingRect.Y, $_.BoundingRect.Width, $_.BoundingRect.Height) } }) } })
@{ language = $engine.RecognizerLanguage.LanguageTag; lines = $lines } | ConvertTo-Json -Depth 6 -Compress
"""


def cmd_text(args):
    if os.name != "nt":
        raise Problem(4, "text uses the OCR engine built into Windows", "use tesseract on this system")
    img, back = backed(*read_image(args.image))
    x, y, w, h = parse_box(args.box, img.shape) if args.box else (0, 0, img.shape[1], img.shape[0])
    crop = img[y:y + h, x:x + w]
    with tempfile.TemporaryDirectory(prefix="eyeproof-") as td:
        picture, script = Path(td) / "ocr.png", Path(td) / "ocr.ps1"
        script.write_text(OCR_SCRIPT, encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
        # Small UI text reads far better enlarged. Current Windows takes 10000 px a side, older builds only 2600.
        for limit in (9900, 2500):
            zoom = min(4.0 if max(w, h) < 900 else 2.0, limit / max(w, h))
            way = cv2.INTER_CUBIC if zoom > 1 else cv2.INTER_AREA
            write_image(picture, cv2.resize(crop, (max(1, round(w * zoom)), max(1, round(h * zoom))), interpolation=way))
            done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                                   str(script), "-Path", str(picture.resolve()), "-Language", args.language or ""],
                                  capture_output=True, env=env, timeout=120)
            if not done.returncode:
                break
    if done.returncode:
        raise Problem(4, "Windows OCR failed: " + done.stderr.decode("utf-8", "replace").strip()[:300],
                      "add an OCR language in Windows Settings, Time & language")
    found = json.loads(done.stdout.decode("utf-8", "replace").lstrip("\ufeff"))
    lines = found.get("lines") or []
    lines = [lines] if isinstance(lines, dict) else lines
    words = []
    for line in lines:
        items = line.get("words") or []
        for word in [items] if isinstance(items, dict) else items:
            bx, by, bw, bh = word["box"]
            words.append({"text": word["text"], "box": [round(bx / zoom + x), round(by / zoom + y),
                                                        round(bw / zoom), round(bh / zoom)]})
    text = "\n".join(line["text"] for line in lines)
    result = {"image": str(args.image), "language": found.get("language"), "text": text[:6000], "words_total": len(words), "ocr_scale": r(zoom),
              "words": words[:120], "smallest_word_px": min((word["box"][3] for word in words), default=None), **backdrop_note(back)}
    if args.contains:
        squash = lambda s: re.sub(r"\s+", " ", s).strip().casefold()  # noqa: E731
        result["contains"] = {want: squash(want) in squash(text) for want in args.contains}
        result["contains_all"] = all(result["contains"].values())
    result["note"] = "OCR can miss stylised fonts; a missing word is a reason to view the crop, not proof it is absent"
    return result


# ------------------------------------------------------------------ video

def tool(name):
    override = os.environ.get(name.upper() + "_EXE")
    path = override if override and Path(override).is_file() else shutil.which(name)
    if not path:
        raise Problem(4, name + " is not on PATH", "install FFmpeg (winget install Gyan.FFmpeg) or set %s_EXE" % name.upper())
    return path


def run_tool(cmd, code=3):
    done = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL)
    if done.returncode:
        raise Problem(code, "%s failed: %s" % (Path(cmd[0]).stem, done.stderr.decode("utf-8", "replace").strip()[-400:]))
    return done.stdout.decode("utf-8", "replace")


class Clip:
    def __init__(self, path, start=None, end=None, edge=None):
        if not Path(path).is_file():
            raise Problem(3, "no such file: %s" % path)
        self.path = str(path)
        info = json.loads(run_tool([tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                                    "stream=width,height,r_frame_rate,avg_frame_rate,start_time,codec_name:"
                                    "stream_side_data=rotation:packet=pts_time,dts_time,duration_time,flags:format=duration,start_time,format_name",
                                    "-of", "json", self.path]))
        if not info.get("streams"):
            raise Problem(3, "no video stream in %s" % path)
        s = info["streams"][0]
        self.width, self.height, self.codec = s["width"], s["height"], s.get("codec_name")
        for side in s.get("side_data_list") or []:
            if abs(int(float(side.get("rotation", 0)))) % 180 == 90:
                self.width, self.height = self.height, self.width
        num, den = (s.get("r_frame_rate") or "0/1").split("/")
        self.fps = float(num) / float(den) if float(den) else 0.0
        zero = float(info.get("format", {}).get("start_time") or 0)
        # Packets flagged D (before the edit list of a trimmed file) are never shown, so they carry no frame.
        packets = [p for p in info.get("packets") or [] if "D" not in p.get("flags", "")]
        shown, order = ([p.get(k) for p in packets] for k in ("pts_time", "dts_time"))
        if any(p in (None, "N/A") for p in shown) and self.fps:  # AVI and raw streams carry no display times
            if any(p in (None, "N/A") for p in order):
                step = float(packets[0].get("duration_time") or 1 / self.fps)  # raw H.264: r_frame_rate is its field rate
                times = [i * step for i in range(len(shown))]
            else:  # an AVI leaves a hole for every dropped frame
                times = sorted(float(p) - float(order[0]) for p in order)
        else:
            times = sorted(float(p) - zero for p in shown)
        # Only these containers have an index that seeks to the exact frame; the others are read from the start.
        self.seeks = any(k in info.get("format", {}).get("format_name", "") for k in ("mp4", "matroska"))
        self.all_times = times
        self.duration = float(info.get("format", {}).get("duration") or (times[-1] if times else 0))
        self.start, self.end = start, end
        self.times = [t for t in times if (start is None or t >= start - 5e-4) and (end is None or t < end - 5e-4)]
        if not self.times:
            raise Problem(2, "no frames between %s and %s (the clip lasts %.3f s)" % (start, end, self.duration))
        self.first = times.index(self.times[0])  # frame numbers are always counted from the start of the file
        scale = min(1.0, edge / max(self.width, self.height)) if edge else 1.0
        self.w, self.h = max(2, round(self.width * scale)), max(2, round(self.height * scale))
        self.scale = self.w / self.width

    def frames(self, grey=False):
        """(index, seconds, frame) for every frame, in order; nothing is dropped or duplicated."""
        cmd = [tool("ffmpeg"), "-v", "error", "-nostdin"]
        pick = "" if self.seeks else "select=gte(n\\,%d)," % self.first
        if self.start is not None and self.seeks:
            cmd += ["-ss", "%.6f" % max(0.0, self.times[0] - 2e-4)]
        cmd += ["-i", self.path, "-map", "0:v:0", "-frames:v", str(len(self.times)), "-fps_mode", "passthrough",
                "-vf", pick + "scale=%d:%d:flags=area" % (self.w, self.h), "-f", "rawvideo", "-pix_fmt",
                "gray" if grey else "bgr24", "-"]
        shape = (self.h, self.w) if grey else (self.h, self.w, 3)
        size = int(np.prod(shape))
        with tempfile.TemporaryFile() as errors:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errors, stdin=subprocess.DEVNULL, bufsize=size)
            seen = 0
            try:
                for i, t in enumerate(self.times):
                    data = proc.stdout.read(size)
                    if len(data) < size:
                        break
                    seen += 1
                    yield i, t, np.frombuffer(data, np.uint8).reshape(shape)
                self.missing = len(self.times) - seen
                proc.stdout.close()
                try:
                    proc.wait(timeout=10)  # its last messages are written on the way out
                except subprocess.TimeoutExpired:
                    pass
                errors.seek(0)
                # A variable frame rate makes the raw output complain about rounded times; that says nothing about the file.
                said = errors.read().decode("utf-8", "replace").splitlines()
                self.decode_errors = "\n".join(line for line in said if "non monotonically increasing dts" not in line and "Last message repeated" not in line).strip()[-300:]
            finally:
                # With its pipe closed ffmpeg ends by itself. A kill first would end only the launcher that Chocolatey
                # and Scoop put on PATH, and the real ffmpeg would keep the clip open.
                proc.stdout.close()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            if not seen:
                errors.seek(0)
                raise Problem(3, "ffmpeg decoded no frame: " + errors.read().decode("utf-8", "replace")[-300:])


def runs(flags, times):
    """[(first index, last index)] of consecutive True flags."""
    out, begin = [], None
    for i, flag in enumerate(list(flags) + [False]):
        if flag and begin is None:
            begin = i
        elif not flag and begin is not None:
            out.append((begin, i - 1))
            begin = None
    return out


TILES_X, TILES_Y = 32, 18


def tile_means(diff):
    return cv2.resize(diff, (TILES_X, TILES_Y), interpolation=cv2.INTER_AREA)


def background_motion(a, b, keep=None):
    """Median (dx, dy) of tracked corners from grey frame a to b, or None when the picture has too few."""
    points = cv2.goodFeaturesToTrack(a, 300, 0.01, 8, mask=keep)
    if points is None or len(points) < 8:
        return None
    moved, ok, _ = cv2.calcOpticalFlowPyrLK(a, b, points, None, winSize=(21, 21), maxLevel=4)
    good = ok.ravel() == 1
    return np.median((moved - points).reshape(-1, 2)[good], axis=0) if good.sum() >= 8 else None


def cmd_video(args):
    clip = Clip(args.clip, args.start, args.end, edge=384)
    n = len(clip.times)
    luma, step, times, moves, tones = [], [], [], [], []
    tiles1, tiles2, tilesn, drift, bright, ring, anchor = [], [], [], [], [], [], None
    first = last = before = before8 = None
    lags_before = []
    for i, t, frame in clip.frames(grey=True):
        f = cv2.GaussianBlur(frame, (3, 3), 0).astype(np.float32)
        times.append(t)
        luma.append(float(frame.mean()))
        tones.append(cv2.calcHist([frame], [0], None, [32], [0, 256]))
        if last is None:
            first = f
            step.append(0.0)
            moves.append((0.0, 0.0))
            tiles1.append(np.zeros((TILES_Y, TILES_X), np.float32))
        else:
            d = cv2.absdiff(f, last)
            step.append(float(d.mean()))
            tiles1.append(tile_means(d))
            moved = background_motion(before8, frame) if step[-1] > 0.3 else None
            moves.append((0.0, 0.0) if moved is None else (moved[0] / clip.scale, moved[1] / clip.scale))
        tiles2.append(tile_means(cv2.absdiff(f, before)) if before is not None else tiles1[-1] * 0 + 255)
        ring = (ring + [f])[-13:]
        # Two states only: back to an earlier picture, with nothing but the last state in between. A pattern scrolling by has more.
        lags = [tile_means(cv2.absdiff(f, old)) for old in ring[-2::-1]]
        best, calm = tiles1[-1] * 0 + 255, np.ones((TILES_Y, TILES_X), bool)
        for k in range(2, len(lags)):
            calm &= lags_before[k - 2] < 0.3 * tiles1[-1]
            best = np.where(calm, np.minimum(best, lags[k]), best)
        lags_before = lags
        tilesn.append(best)
        bright.append(float(np.percentile(frame, 99.9)))
        if anchor is None or step[-1] >= 0.12 or tiles1[-1].max() >= 1.0:
            anchor = f
        drift.append(float(tile_means(cv2.absdiff(f, anchor)).max()))
        if drift[-1] >= 2.0:
            anchor = f
        before, last, before8 = last, f, frame
    n = len(times)
    step, luma = np.array(step), np.array(luma)
    t1, t2 = np.stack(tiles1), np.stack(tiles2)
    events = []

    def event(kind, i, strength, why, box=None, until=None):
        row = {"kind": kind, "t": r(times[i]), "frame": int(i) + clip.first, "strength": r(strength, 1), "why": why}
        if until is not None:
            row["until"] = r(times[until])
        if box is not None:
            row["box"] = box
        events.append(row)

    def tile_box(cells):
        ys, xs = np.nonzero(cells)
        cw, ch = clip.width / TILES_X, clip.height / TILES_Y
        x0, y0 = int(xs.min() * cw), int(ys.min() * ch)
        return [x0, y0, int(math.ceil((xs.max() + 1) * cw)) - x0, int(math.ceil((ys.max() + 1) * ch)) - y0]

    # Pacing: the container's own timestamps, then frames that repeat while the picture around them moves.
    gaps = np.diff(times) * 1000 if n > 1 else np.array([0.0])
    typical = float(np.median(gaps)) if n > 1 else 0.0
    late = [i + 1 for i, g in enumerate(gaps) if typical and g > 1.75 * typical]
    for i in late:
        event("timestamp-gap", i, gaps[i - 1] / typical, "%.1f ms after the previous frame, normally %.1f ms" % (gaps[i - 1], typical))
    still = np.array([i > 0 and step[i] < 0.12 and t1[i].max() < 1.0 and drift[i] < 2.0 for i in range(n)])
    moving = float(np.median(step[1:][~still[1:]])) if n > 1 and (~still[1:]).any() else 0.0
    frozen, repeated = [], []
    for a, b in runs(still, times):
        length = times[b] - times[a - 1] if a else 0
        neighbours = [step[k] for k in (a - 1, b + 1) if 0 < k < n]
        creeping = b + 1 < n and drift[b + 1] >= 2.0  # the run ended because small changes added up: slow motion
        if length >= args.freeze and not creeping:
            frozen.append([r(times[a - 1]), r(times[b])])
            event("freeze", a, length * 10, "picture does not change for %.2f s" % length, until=b)
        elif len(neighbours) == 2 and min(neighbours) > 0.5:
            repeated += list(range(a, b + 1))
    for i in repeated[:200]:
        event("repeated-frame", i, moving, "same picture as the frame before while the scene moves (hitch or duplicated frame)")
    dark = [[r(times[a]), r(times[b])] for a, b in runs((luma < 6) & (np.array(bright) < 32), times)]

    # Cuts, and single frames that do not belong: far from both neighbours while the neighbours match.
    cuts, odd, whips = [], [], 0
    whole2 = t2.mean((1, 2))
    held = {i for a, b in runs(still, times) if b - a < 5 for i in range(a, b + 1)}
    shown = [i for i in range(1, n) if i not in held]  # a doubled frame says nothing about normal motion, a still scene does
    place = {i: k for k, i in enumerate(shown)}
    for i in range(1, n):
        # Ordinary motion adds up: two frames apart differ more than one frame apart. A stray frame turns that round.
        # A shaking camera turns back too, but with steps no bigger than the ones around it.
        around = np.r_[0, step[max(1, i - 4):i], step[i + 2:i + 6]]
        lonely = i + 1 < n and min(step[i], step[i + 1]) > max(1.5, 1.3 * whole2[i + 1], 1.5 * float(np.median(around)))
        if lonely and not (odd and odd[-1] >= i - 2):
            odd.append(i)
            out, back = np.array(moves[i]), np.array(moves[i + 1])
            jumped = min(np.hypot(*out), np.hypot(*back)) > 1.0 and float(out @ back) < 0
            event("one-frame-glitch", i, step[i], "the whole picture jumps %.0f px and back for one frame: a stale frame, or just camera "
                  "shake if it keeps doing that" % np.hypot(*out) if jumped
                  else "this frame differs from both neighbours, which match each other")
        elif step[i] > 18 and step[i] > 4 * max(1.0, float(np.median(step[shown[max(0, place[i] - 8):place[i]]]) if place.get(i) else 1.0)) \
                and not (odd and odd[-1] == i - 1):
            # A fast camera turn also changes every pixel, but over several frames and with the same tones.
            alone = max([step[k] for k in shown[max(0, place[i] - 1):place[i] + 2] if 0 < abs(k - i) < 4] or [0]) < 0.4 * step[i]
            if alone or cv2.compareHist(tones[i - 1], tones[i], cv2.HISTCMP_CORREL) < 0.6:
                cuts.append(i)
                event("cut", i, step[i], "the whole picture changes at once")
            else:
                whips += 1
    skip = set(cuts) | {c + 1 for c in cuts} | set(odd) | {o + 1 for o in odd}

    # Flicker: a tile keeps returning to what it was two frames ago (z-fighting, shimmer, strobing).
    def lasting(share, least):
        """Frames in runs of at least `least` flips."""
        flips = (t1 > 4) & (t2 < share * t1)
        flips[[i for i in skip if i < n]] = False
        row, length = 0, []
        for f in flips:
            row = np.where(f, row + 1, 0)
            length.append(row)
        kept = np.array(length) >= least
        for i in range(n - 2, -1, -1):
            kept[i] |= flips[i] & kept[i + 1]
        return kept

    # Fast motion meets the loose share by chance for up to 12 frames, so a short run has to come back almost exactly.
    flicker = None
    flip, often = lasting(0.25, 5) | lasting(0.65, 15), lasting(0.4, 1)
    often &= often.sum(0) >= max(6, 0.2 * n)
    flip |= often
    hot = flip.any(0)
    back = (t1 > 4) & (np.stack(tilesn) < 0.15 * t1)  # slower blinking, or a 30 fps game in a 60 fps capture
    back[:-1] &= t1[1:] < 0.3 * t1[:-1]  # and it stays there: a limb or blade passing by does not
    for i in skip:
        if i < n:
            back[i] = False
    total = np.concatenate([np.zeros((1, TILES_Y, TILES_X), int), back.cumsum(0)])
    span = min(60, n)
    slow = ((total[span:] - total[:-span]).max(0) >= 9) & ~hot
    flip, hot = np.where(slow, back, flip), hot | slow
    flips = flip.sum(0)
    if hot.any():
        worst = np.nonzero((flip & hot).any((1, 2)))[0]
        seconds = max(1e-6, times[worst[-1]] - times[max(0, worst[0] - 1)])
        flicker = {"box": tile_box(hot), "tiles": int(hot.sum()), "flips_per_s": r(flips.max() / seconds, 1)}
        event("flicker", int(worst[0]), float(t1[flip & hot].max() if (flip & hot).any() else 0),
              "area alternates between two states about %.1f times per second" % flicker["flips_per_s"],
              flicker["box"], int(worst[-1]))

    # Pops: a small area jumps in one frame while the rest of the picture stays calm, and it stays changed.
    pops = 0
    for i in range(1, n):
        if i in skip or i in late:
            continue
        cells = (t1[i] > 14) & ~hot
        prior = t1[max(1, i - 3):i].max(0) if i > 1 else np.zeros_like(t1[0])
        after = t1[i + 1] if i + 1 < n else np.zeros_like(t1[0])
        cells &= (prior < 0.25 * t1[i]) & (after < 0.35 * t1[i])
        if cells.any() and cells.mean() < 0.35 and np.median(t1[i]) < 3:
            pops += 1
            event("pop", i, float(t1[i][cells].max()), "area jumps in one frame with no motion before or after it", tile_box(cells))

    steady = moving
    seam = float(cv2.absdiff(first, last).mean()) if n > 1 else 0.0
    counts = {}
    for e in events:
        counts[e["kind"]] = counts.get(e["kind"], 0) + 1
    order = {"one-frame-glitch": 0, "flicker": 1, "pop": 2, "freeze": 3, "timestamp-gap": 4, "repeated-frame": 5, "cut": 6}
    ranked, taken = [], {}
    for e in sorted(events, key=lambda e: (order[e["kind"]], -(e["strength"] or 0))):
        taken[e["kind"]] = taken.get(e["kind"], 0) + 1
        if taken[e["kind"]] <= 5:
            ranked.append(e)
    ranked = ranked[:args.events]
    buckets = np.array_split(np.arange(n), min(n, 24))
    result = {
        "clip": clip.path, "width": clip.width, "height": clip.height, "codec": clip.codec, "duration_s": r(clip.duration),
        "frames": n, "fps_nominal": r(clip.fps), "fps_real": r((n - 1) / (times[-1] - times[0]), 2) if n > 1 else None,
        "frame_ms": {"median": r(typical, 2), "p99": r(np.percentile(gaps, 99), 2), "max": r(gaps.max(), 2)},
        "timestamp_gaps": len(late), "repeated_frames": len(repeated),
        "unique_fps": r((n - 1 - int(still[1:].sum())) / (times[-1] - times[0]), 2) if n > 1 else None,
        "frozen": frozen[:20], "black": dark[:20], "cuts": [r(times[i]) for i in cuts][:40], "fast_turn_frames": whips, "one_frame_glitches": len(odd),
        "flicker": flicker, "flicker_found": bool(flicker), "pops": pops, "motion_median": r(steady, 3),
        "motion_timeline": [[r(times[b[0]], 2), r(step[b].mean(), 2)] for b in buckets],
        "camera_px_per_frame": r(np.median([math.hypot(*moves[i]) for i in shown]), 2) if shown else 0,
        "loop_seam_ratio": r(seam / max(0.25, steady), 2), "event_counts": counts, "events": ranked,
    }
    if clip.missing or clip.decode_errors:
        result["decode_problems"] = {"frames_missing": clip.missing, "decoder": clip.decode_errors}
    if ranked and not args.no_view:
        wanted = []
        for e in ranked[:6]:
            wanted += [k for k in (e["frame"] - 1, e["frame"], e["frame"] + 1) if 0 <= k < len(clip.all_times)]
        marks = {e["frame"]: e for e in ranked}
        result["view"] = write_image(out_path(args, args.clip, "events"),
                                     fit(strip(args, sorted(set(wanted)), clip.all_times, marks, columns=3), args.edge))
    result["note"] = ("events are candidates with a time and place: check each with frames --around T. A muzzle flash, "
                      "a UI blink or an intended snap is found by the same maths; rerun on a clip known to be good as the control")
    return result


def strip(args, indexes, times, marks=None, columns=4, difference=False, box=None):
    """Labelled frames of the clip side by side; with `difference`, each is followed by what changed since the last."""
    wanted = set(indexes)
    tiles, last = [], None
    window = Clip(args.clip, times[min(indexes)])
    width = int(args.edge / columns)
    for k, _, frame in window.frames():
        i = k + window.first
        if i not in wanted:
            continue
        view = frame if box is None else frame[box[1]:box[1] + box[3], box[0]:box[0] + box[2]]
        scale = width / view.shape[1]
        size = (width, max(1, round(view.shape[0] * scale)))
        tile = cv2.resize(view, size, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_NEAREST)
        mark = (marks or {}).get(i)
        if mark and mark.get("box"):
            bx, by, bw, bh = mark["box"]
            cv2.rectangle(tile, (int(bx * scale), int(by * scale)), (int((bx + bw) * scale), int((by + bh) * scale)), (0, 255, 255), 2)
        label(tile, "#%d  %.3fs%s" % (i, times[i], "  " + mark["kind"] if mark else ""), 5, 16, 0.45,
              (0, 255, 255) if mark else (255, 255, 255))
        tiles.append(tile)
        if difference:
            if last is None:
                heat = np.zeros_like(tile)
                label(heat, "change since the frame to its left", 5, 16, 0.42)
            else:
                d = cv2.absdiff(view, last).max(2)
                heat = cv2.applyColorMap(np.clip(d.astype(np.float32) * 4, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
                heat = cv2.resize(heat, size, interpolation=cv2.INTER_AREA)
                label(heat, "change x4  mean %.2f" % d.mean(), 5, 16, 0.42)
            tiles.append(heat)
        last = view.copy()
        if i == max(indexes):
            break
    if difference:
        pictures, heats = tiles[0::2], tiles[1::2]
        rows = []
        for a in range(0, len(pictures), columns):
            rows += [pictures[a:a + columns], heats[a:a + columns]]
    else:
        rows = [tiles[a:a + columns] for a in range(0, len(tiles), columns)]
    blank = np.zeros_like(tiles[0])
    return np.vstack([np.hstack(row + [blank] * (columns - len(row))) for row in rows])


def cmd_frames(args):
    clip = Clip(args.clip, args.start, args.end)
    n, base = len(clip.times), clip.first
    for t in [args.around] if args.around is not None else args.at or []:
        last = clip.times[-1] if args.end is not None else max(clip.times[-1], clip.duration)  # the last frame stays on screen until the end
        if not clip.times[0] - 0.05 <= t <= last + 0.05:
            raise Problem(2, "%.3f s is outside the clip (%.3f to %.3f s)" % (t, clip.times[0], clip.times[-1]))
    if args.around is not None:
        centre = min(range(n), key=lambda i: abs(clip.times[i] - args.around))
        first = max(0, min(centre - args.count // 2, n - args.count))
        chosen = list(range(first, min(n, first + args.count)))
    elif args.at:
        chosen = sorted({min(range(n), key=lambda i: abs(clip.times[i] - t)) for t in args.at})
    else:
        chosen = sorted({round(v) for v in np.linspace(0, n - 1, min(n, args.count))})
    chosen = [i + base for i in chosen]
    box = parse_box(args.box, (clip.height, clip.width)) if args.box else None
    consecutive = all(b - a == 1 for a, b in zip(chosen, chosen[1:]))
    sheet = strip(args, chosen, clip.all_times, columns=min(args.columns, len(chosen)), difference=len(chosen) > 1, box=box)
    return {"clip": clip.path, "view": write_image(out_path(args, args.clip, "frames"), sheet),
            "frames": [[i, r(clip.all_times[i])] for i in chosen], "consecutive": consecutive, "box": list(box) if box else None,
            "view_size": [sheet.shape[1], sheet.shape[0]]}


def fit_line(t, v, degree):
    coeff = np.polyfit(t, v, degree)
    left = v - np.polyval(coeff, t)
    spread = float(((v - v.mean()) ** 2).sum())
    return coeff, (1 - float((left ** 2).sum()) / spread if spread > 1e-9 else 1.0), float(np.sqrt((left ** 2).mean()))


def cmd_track(args):
    clip = Clip(args.clip, args.start, args.end, edge=1280 * max(1.0, 24 / min(parse_box(args.box)[2:])))
    x, y, w, h = parse_box(args.box, (clip.height, clip.width))
    s = clip.scale
    bx, by, bw, bh = x * s, y * s, max(6, round(w * s)), max(6, round(h * s))
    reach = args.reach * s if args.reach else max(24.0, 1.5 * max(bw, bh))
    original = recent = previous = None
    velocity = np.zeros(2)
    camera = np.zeros(2)
    rows, lost = [], []
    for i, t, frame in clip.frames(grey=True):
        if original is None:
            x0, y0 = int(round(bx)), int(round(by))
            original = recent = frame[y0:y0 + bh, x0:x0 + bw].copy()
            if original.std() < 2:
                raise Problem(2, "the box holds one flat colour; include an edge or texture of the object")
            pos, score = np.array([x0, y0], float), 1.0
        else:
            if args.camera:
                keep = np.full(frame.shape, 255, np.uint8)
                m = max(bw, bh) // 2
                keep[max(0, int(pos[1]) - m):int(pos[1]) + bh + m, max(0, int(pos[0]) - m):int(pos[0]) + bw + m] = 0
                moved = background_motion(previous, frame, keep)
                if moved is not None:
                    camera = camera + moved
            guess = pos + velocity
            best = (-2.0, None)
            for centre, radius in ((guess, reach), (pos, reach), (pos, 1e9)):
                x0, y0 = (int(max(0, math.floor(centre[k] - radius))) for k in (0, 1))
                x1 = int(min(frame.shape[1], math.ceil(centre[0] + bw + radius)))
                y1 = int(min(frame.shape[0], math.ceil(centre[1] + bh + radius)))
                if x1 - x0 < bw + 2 or y1 - y0 < bh + 2:
                    continue
                area = frame[y0:y1, x0:x1]
                for template in (original, recent):
                    m = np.nan_to_num(cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED), nan=-1, posinf=-1, neginf=-1)
                    _, peak, _, (px, py) = cv2.minMaxLoc(m)
                    if peak > best[0] + 0.02 and (radius <= reach or peak >= 0.75):  # something vaguely alike far away is not the object
                        sub = [0.0, 0.0]
                        for k, (lo, mid, hi) in enumerate((
                                (m[py, px - 1] if px else None, m[py, px], m[py, px + 1] if px + 1 < m.shape[1] else None),
                                (m[py - 1, px] if py else None, m[py, px], m[py + 1, px] if py + 1 < m.shape[0] else None))):
                            if lo is not None and hi is not None and lo - 2 * mid + hi < -1e-9:
                                sub[k] = float(0.5 * (lo - hi) / (lo - 2 * mid + hi))
                        best = (float(peak), np.array([x0 + px + sub[0], y0 + py + sub[1]]))
                if best[0] >= 0.75:
                    break
            score = best[0]
            if score < args.score:
                lost.append(i)
                previous = frame
                continue
            velocity = best[1] - pos if not lost or lost[-1] != i - 1 else np.zeros(2)
            pos = best[1]
            if score > 0.85:
                xi, yi = int(round(pos[0])), int(round(pos[1]))
                patch = frame[yi:yi + bh, xi:xi + bw]
                if patch.shape == original.shape:
                    recent = patch.copy()
        previous = frame
        rows.append((i + clip.first, t, (pos[0] + bw / 2 - camera[0]) / s, (pos[1] + bh / 2 - camera[1]) / s, score))
    if len(rows) < 3:
        raise Problem(3, "the object was found in only %d frame(s)" % len(rows), "pass a tighter --box or a lower --score")
    t = np.array([row[1] for row in rows])
    px, py = np.array([row[2] for row in rows]), np.array([row[3] for row in rows])
    index = np.array([row[0] for row in rows])
    hop = np.hypot(np.diff(px), np.diff(py)) / np.diff(index)
    usual = float(np.median(hop))
    near = []
    for k in range(len(hop)):
        around = np.r_[hop[max(0, k - 12):k], hop[k + 1:k + 13]]
        moves = around[around > 0.5]  # an object drawn at a lower rate stands still between its steps
        near.append(np.median(moves) if len(moves) >= 2 else np.percentile(around, 75))
    limit = np.maximum(6 * np.array(near), 4.0)  # against the steps around it, so a sprint after standing still is no jump
    jumps = [{"t": r(t[k + 1]), "frame": int(index[k + 1]), "px": r(hop[k], 1), "score": r(rows[k + 1][4], 2)} for k in np.nonzero(hop > limit)[0]]
    t0 = t - t[0]
    result = {
        "clip": clip.path, "tracked_frames": len(rows), "lost_frames": len(lost), "lost_share": r(len(lost) / (len(rows) + len(lost))),
        "score_min": r(min(row[4] for row in rows)), "camera_removed": bool(args.camera),
        "start": [r(px[0], 1), r(py[0], 1)], "end": [r(px[-1], 1), r(py[-1], 1)],
        "net_px": [r(px[-1] - px[0], 1), r(py[-1] - py[0], 1)], "range_px": [r(np.ptp(px), 2), r(np.ptp(py), 2)],
        "path_px": r(np.hypot(np.diff(px), np.diff(py)).sum(), 1), "step_px_median": r(usual, 2), "step_px_max": r(hop.max(), 2),
        "jumps_total": len(jumps), "jumps": jumps[:20],
    }
    fits = {}
    for name, v in (("x", px), ("y", py)):
        line, line_fit, line_rms = fit_line(t0, v, 1)
        curve, curve_fit, curve_rms = fit_line(t0, v, 2)
        fits[name] = {"speed_px_s": r(line[0], 1), "line_r2": r(line_fit, 4), "line_rms_px": r(line_rms, 2),
                      "accel_px_s2": r(2 * curve[0], 1), "curve_r2": r(curve_fit, 4), "curve_rms_px": r(curve_rms, 2)}
    result["fit"] = fits
    every = max(1, len(rows) // 40)
    result["path"] = [[int(a), r(b), r(c, 1), r(d, 1), r(e, 2)] for a, b, c, d, e in rows[::every]]
    if args.csv:
        Path(args.csv).write_text("frame,seconds,x,y,score\n" + "".join("%d,%.6f,%.3f,%.3f,%.4f\n" % row for row in rows), encoding="utf-8")
        result["csv"] = str(args.csv)
    canvas = np.full((520, 980, 3), 250, np.uint8)
    for k, (name, v, colour) in enumerate((("x", px, (200, 90, 0)), ("y (down)", py, (0, 90, 220)))):
        top = 30 + k * 250
        span = max(1.0, float(np.ptp(v)))
        pts = np.stack([60 + t0 / max(1e-9, t0[-1]) * 890, top + (v - v.min()) / span * 190], 1).astype(np.int32)
        cv2.polylines(canvas, [pts.reshape(-1, 1, 2)], False, colour, 2, cv2.LINE_AA)
        cv2.putText(canvas, "%s  %.1f to %.1f px over %.2f s" % (name, v.min(), v.max(), t0[-1]), (60, top - 8), FONT, 0.5, (30, 30, 30), 1, cv2.LINE_AA)
    result["view"] = write_image(out_path(args, args.clip, "track"), canvas)
    result["note"] = ("positions are the box centre in source pixels, y grows downwards. Falling freely: fit.y.curve_r2 near 1 with "
                      "a steady positive accel. Planted foot or fixed prop: range_px near 0 (use --camera when the view moves). "
                      "Check score_min and lost_frames before believing a jump")
    return result


# ------------------------------------------------------------------ windows and recording

def list_windows():
    if os.name != "nt":
        raise Problem(4, "window capture is Windows only")
    import ctypes
    from ctypes import wintypes
    user, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    try:
        user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:
        pass
    user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    rows = []

    def visit(hwnd, _):
        if not user.IsWindowVisible(hwnd):
            return True
        cloaked = ctypes.c_int(0)
        dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(cloaked), 4)
        text = ctypes.create_unicode_buffer(512)
        user.GetWindowTextW(hwnd, text, 512)
        box, pid = wintypes.RECT(), wintypes.DWORD()
        user.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(box))
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if text.value and not cloaked.value and box.right - box.left > 60:
            rows.append({"hwnd": int(hwnd), "title": text.value, "pid": pid.value, "minimized": bool(user.IsIconic(wintypes.HWND(hwnd))),
                         "size": [box.right - box.left, box.bottom - box.top]})
        return True

    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows(proto(visit), 0)
    return rows


def cmd_windows(args):
    rows = list_windows()
    if args.match:
        rows = [row for row in rows if args.match.casefold() in row["title"].casefold()]
    return {"windows": rows[:60], "windows_total": len(rows)}


def cmd_record(args):
    ffmpeg = tool("ffmpeg")
    if "gfxcapture" not in run_tool([ffmpeg, "-hide_banner", "-filters"]):
        raise Problem(4, "this FFmpeg has no gfxcapture filter", "update FFmpeg to 8.1 or newer (winget upgrade Gyan.FFmpeg)")
    if args.window:
        rows = [row for row in list_windows() if args.window.casefold() in row["title"].casefold()]
        if not rows:
            raise Problem(3, "no visible window title contains %r" % args.window, "eyeproof windows")
        if len(rows) > 1:
            exact = [row for row in rows if row["title"].casefold() == args.window.casefold()]
            if len(exact) != 1:
                raise Problem(2, "%d windows match %r: %s" % (len(rows), args.window, "; ".join(row["title"][:60] for row in rows[:6])),
                              "use a longer part of the title, or --hwnd")
            rows = exact
        hwnd, minimized = rows[0]["hwnd"], rows[0]["minimized"]
    elif args.hwnd:
        hwnd, minimized = args.hwnd, False
    else:
        raise Problem(2, "name what to record", "--window TITLE-PART or --hwnd N (eyeproof windows lists them)")
    if minimized:
        raise Problem(3, "that window is minimized, so it draws nothing", "restore it, then record")
    target = Path(args.output)
    still = target.suffix.lower() in (".png", ".jpg", ".jpeg", ".bmp")
    if target.exists() and not args.force:
        raise Problem(2, "%s exists" % target, "--force replaces it")
    target.parent.mkdir(parents=True, exist_ok=True)
    source = "gfxcapture=hwnd=%d:max_framerate=%d:capture_cursor=0:capture_border=0,hwdownload,format=bgra" % (hwnd, args.fps)
    cmd = [ffmpeg, "-v", "error", "-nostdin", "-y", "-filter_complex", source + ("" if still else ",scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv444p")]
    if still:
        cmd += ["-frames:v", "1", "-update", "1", str(target)]
    else:
        cmd += ["-t", str(args.seconds), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-fps_mode", "passthrough", str(target)]
    try:
        done = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=args.seconds + 45)
    except subprocess.TimeoutExpired:
        raise Problem(3, "the window delivered no picture in time", "check that it is visible and drawing")
    if done.returncode or not target.is_file():
        raise Problem(3, "recording failed: " + done.stderr.decode("utf-8", "replace").strip()[-400:])
    result = {"output": str(target), "hwnd": hwnd, "bytes": target.stat().st_size}
    if still:
        img, _ = read_image(target)
        result.update(width=img.shape[1], height=img.shape[0], blank=bool(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).std() < 2))
    else:
        clip = Clip(target)
        result.update(width=clip.width, height=clip.height, frames=len(clip.times), duration_s=r(clip.duration))
        result["next"] = "eyeproof video \"%s\"" % target
        result["note"] = "a still window delivers few frames: timestamps are real presents, not a fixed rate"
    return result


# ------------------------------------------------------------------ canary

WORDS = ("AMBER", "CEDAR", "DELTA", "EMBER", "FJORD", "GLYPH", "HAZEL", "KAYAK", "LUNAR", "MAPLE", "NYLON", "ORBIT", "PIXEL", "QUARTZ", "RAVEN", "TULIP")
FIELDS = ("word", "count", "gap", "odd", "small")


def canary_hash(salt, field, answer):
    return hashlib.sha256(("%s|%s|%s" % (salt, field, str(answer).strip().upper())).encode()).hexdigest()


def cmd_canary(args):
    folder = Path(args.folder)
    key = folder / "canary.json"
    if args.action == "new":
        rng = random.SystemRandom()
        folder.mkdir(parents=True, exist_ok=True)
        img = np.full((900, 1400, 3), 236, np.uint8)
        word, small = rng.sample(WORDS, 2)
        count, odd = rng.randint(11, 23), rng.randint(1, 8)
        cv2.putText(img, "1  WORD:", (30, 60), FONT, 0.9, (40, 40, 40), 2, cv2.LINE_AA)
        cv2.putText(img, word, (200, 62), FONT, 1.2, (150, 60, 20), 3, cv2.LINE_AA)
        cv2.putText(img, "2  COUNT the red dots", (30, 130), FONT, 0.9, (40, 40, 40), 2, cv2.LINE_AA)
        cells = rng.sample([(c, line) for c in range(16) for line in range(4)], count + 9)
        for n, (c, line) in enumerate(cells):
            at = (70 + c * 82 + rng.randint(-14, 14), 185 + line * 70 + rng.randint(-10, 10))
            cv2.circle(img, at, rng.randint(11, 17), (40, 40, 210) if n < count else (190, 120, 40), -1, cv2.LINE_AA)
        cv2.putText(img, "3  GAP: which pair is further apart, LEFT or RIGHT?", (30, 480), FONT, 0.9, (40, 40, 40), 2, cv2.LINE_AA)
        near = rng.randint(24, 30)
        gaps = [near, near + 5]
        rng.shuffle(gaps)
        for x, gap in ((160, gaps[0]), (760, gaps[1])):
            cv2.rectangle(img, (x, 505), (x + 90, 575), (90, 90, 90), -1)
            cv2.rectangle(img, (x + 91 + gap, 505), (x + 181 + gap, 575), (90, 90, 90), -1)
        cv2.putText(img, "4  ODD: which square (1-8) has another shade?", (30, 640), FONT, 0.9, (40, 40, 40), 2, cv2.LINE_AA)
        for n in range(1, 9):
            tone = (120, 150, 90) if n != odd else (120, 162, 98)
            cv2.rectangle(img, (40 + n * 130, 665), (140 + n * 130, 745), tone, -1)
            cv2.putText(img, str(n), (80 + n * 130, 775), FONT, 0.7, (40, 40, 40), 2, cv2.LINE_AA)
        cv2.putText(img, "5  SMALL word at the bottom right", (30, 840), FONT, 0.9, (40, 40, 40), 2, cv2.LINE_AA)
        cv2.putText(img, small, (1290, 880), FONT, 0.36, (110, 110, 110), 1, cv2.LINE_AA)
        salt = hashlib.sha256(os.urandom(16)).hexdigest()[:16]
        answers = {"word": word, "count": count, "gap": "LEFT" if gaps[0] > gaps[1] else "RIGHT", "odd": odd, "small": small}
        key.write_text(json.dumps({"salt": salt, "hashes": {k: canary_hash(salt, k, v) for k, v in answers.items()}}), encoding="utf-8")
        return {"picture": write_image(folder / "canary.png", img),
                "next": 'open the picture, then: eyeproof canary check "%s" --word W --count N --gap LEFT|RIGHT --odd N --small W' % folder}
    if not key.is_file():
        raise Problem(3, "no canary in %s" % folder, "eyeproof canary new DIR")
    data = json.loads(key.read_text(encoding="utf-8"))
    graded = {f: getattr(args, f) is not None and canary_hash(data["salt"], f, getattr(args, f)) == data["hashes"][f] for f in FIELDS}
    key.unlink()  # one try: a second guess at a two-way question proves nothing
    advice = []
    if not graded["word"]:
        advice.append("this session does not see pixels: report structure and measurements only, never 'looks good'")
    elif not all(graded.values()):
        need = {"count": "counts: use count", "gap": "gaps and alignment: use measure", "odd": "colour and shade: use measure or compare",
                "small": "small text and detail: use view, then text"}
        advice += [need[f] for f in FIELDS[1:] if not graded[f]]
    return {"sees_pixels": graded["word"], "graded": graded, "score": "%d/%d" % (sum(graded.values()), len(FIELDS)),
            "measure_instead_of_judging": advice, "note": "time (motion, stutter, flicker) is never visible in a still: use video, frames and track"}


def cmd_model(args):
    """a 3D asset from twelve sides: projected picture, smears, holes, clipping, warped poses"""
    spec = importlib.util.spec_from_file_location("eyeproof_model", Path(__file__).resolve().with_name("eyeproof_model.py"))
    if not Path(spec.origin).is_file():
        raise Problem(4, "eyeproof_model.py is not beside eyeproof.py", "run the bundle installer again")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.run(args, sys.modules[__name__])


# ------------------------------------------------------------------ expectations and entry

def lookup(result, key):
    value = result
    for part in key.split("."):
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif isinstance(value, list) and re.fullmatch(r"-?\d+", part) and -len(value) <= int(part) < len(value):
            value = value[int(part)]
        else:
            raise Problem(2, "no result field %r" % key, "fields: " + ", ".join(k for k in result if k != "note"))
    return value


def check(result, expression):
    m = re.fullmatch(r"\s*([\w.\-]+)\s*(<=|>=|==|!=|<|>)\s*(.+?)\s*", expression)
    if not m:
        raise Problem(2, "cannot read expectation %r" % expression, 'write it like "ssim >= 0.98" or "count == 7"')
    key, op, raw = m.groups()
    actual = lookup(result, key)
    if isinstance(actual, (dict, list)):
        actual = len(actual)
    try:
        want = json.loads({"True": "true", "False": "false", "None": "null"}.get(raw, raw))
    except ValueError:
        want = raw.strip("'\"")
    if op in ("==", "!="):
        same = actual == want and isinstance(actual, bool) == isinstance(want, bool)
        held = same if op == "==" else not same
    else:
        if actual is None:
            raise Problem(2, "%s has no value for this input, so it cannot be compared" % key, "== null tests for that")
        numbers = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (actual, want))
        held = numbers and {"<": actual < want, ">": actual > want, "<=": actual <= want, ">=": actual >= want}[op]
    return {"expect": expression, "actual": actual, "held": bool(held)}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Problem(2, message, "eyeproof %s--help" % (self.prog.split()[-1] + " " if " " in self.prog else ""))


def build_parser():
    ap = Parser(prog="eyeproof", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version="eyeproof " + VERSION)
    sub = ap.add_subparsers(dest="command", required=True, parser_class=Parser)

    def add(name, fn, *positional, view=False, clip=False, measures=True):
        p = sub.add_parser(name, help=(fn.__doc__ or "").split("\n")[0] or None)
        for item in positional:
            p.add_argument(item)
        if view:
            p.add_argument("--out", help="where the picture goes (default: a temp folder)")
            p.add_argument("--edge", type=int, default=EDGE, help="longest edge of the picture (default %d)" % EDGE)
        if clip:
            p.add_argument("--start", type=float, help="seconds")
            p.add_argument("--end", type=float, help="seconds")
        if measures:
            p.add_argument("--expect", action="append", metavar='"KEY OP VALUE"', help="fail with exit 5 unless this holds; repeatable")
        p.add_argument("--json", action="store_true", help="accepted for habit: output is always JSON")
        p.set_defaults(fn=fn)
        return p

    add("look", cmd_look, "image")
    p = add("view", cmd_view, "image", view=True, measures=False)
    p.add_argument("--box", help="X,Y,W,H in source pixels")
    p.add_argument("--zoom", type=float)
    p.add_argument("--grid", action="store_true", help="draw the ruler lines across the picture")
    p = add("compare", cmd_compare, "image", "other", view=True)
    p.add_argument("--box")
    p.add_argument("--align", action="store_true", help="undo a detected shift before measuring")
    p.add_argument("--threshold", type=float, default=5.0, help="delta E that counts as changed (default 5)")
    p.add_argument("--min-area", type=int, default=30, help="smallest changed area in pixels")
    p = add("measure", cmd_measure, "image")
    p.add_argument("--box", action="append")
    p.add_argument("--point", action="append", help="X,Y")
    p.add_argument("--symmetry", action="store_true", help="left-right mirror difference of the first box or the picture")
    p = add("count", cmd_count, "image", view=True)
    p.add_argument("--box")
    p.add_argument("--colour", "--color", help="#rrggbb of the things to count")
    p.add_argument("--tolerance", type=float, default=12.0, help="delta E (default 12)")
    p.add_argument("--min-area", type=int, default=20)
    p.add_argument("--join", type=int, default=0, help="close gaps up to about this many pixels")
    p = add("find", cmd_find, "image", "other")
    p.add_argument("--score", type=float, default=0.8)
    p.add_argument("--tolerance", type=float, default=15.0, help="mean delta E a match may differ by (default 15)")
    p.add_argument("--exact", action="store_true", help="only the part's own size")
    p = add("text", cmd_text, "image")
    p.add_argument("--box")
    p.add_argument("--contains", action="append", help="text that should be there; repeatable")
    p.add_argument("--language", help="for example en-US or ja")
    p = add("video", cmd_video, "clip", view=True, clip=True)
    p.add_argument("--freeze", type=float, default=0.5, help="seconds without change that count as a freeze")
    p.add_argument("--events", type=int, default=16)
    p.add_argument("--no-view", action="store_true")
    p = add("frames", cmd_frames, "clip", view=True, clip=True, measures=False)
    p.add_argument("--around", type=float, help="seconds: consecutive frames centred here")
    p.add_argument("--at", type=float, nargs="+", help="these times")
    p.add_argument("--count", type=int, default=8)
    p.add_argument("--columns", type=int, default=4)
    p.add_argument("--box", help="only this part of the frame")
    p = add("track", cmd_track, "clip", view=True, clip=True)
    p.add_argument("--box", required=True, help="the object in the first frame used")
    p.add_argument("--camera", action="store_true", help="remove background movement, so world-fixed things read as still")
    p.add_argument("--reach", type=float, help="how far it can move per frame, source pixels")
    p.add_argument("--score", type=float, default=0.55, help="match below this is lost")
    p.add_argument("--csv", help="write every position")
    p = add("model", cmd_model, "model", view=True)
    p.add_argument("--reference", action="append", metavar="[VIEW=]PICTURE",
                   help="the picture the model was made from: is it pasted in, does the outline fit; repeat as back=B.png, yaw90=S.png")
    p.add_argument("--front", type=float, default=0.0, help="degrees to turn when the model does not face +Z")
    p.add_argument("--height", type=float, metavar="METRES", help="how tall it should be")
    p.add_argument("--compare", metavar="FILE", help="another version (a LOD, the model before an edit): outline and colour per side")
    p.add_argument("--allow", action="append", metavar="A:B", help="these two parts are meant to touch; names may use *")
    p.add_argument("--poses", type=int, default=12, help="moments (or bent joints, when it has no clips) to test for warping and clipping (0 = none)")
    p.add_argument("--no-crossings", action="store_true", help="skip the surfaces-through-surfaces test")
    p = add("windows", cmd_windows, measures=False)
    p.add_argument("match", nargs="?")
    p = add("record", cmd_record, "output")
    p.add_argument("--window", help="part of the window title")
    p.add_argument("--hwnd", type=int)
    p.add_argument("--seconds", type=float, default=5.0)
    p.add_argument("--fps", type=int, default=60)
    p.add_argument("--force", action="store_true")
    p = add("canary", cmd_canary, measures=False)
    p.add_argument("action", choices=("new", "check"))
    p.add_argument("folder")
    for field in FIELDS:
        p.add_argument("--" + field)
    return ap


def main(argv=None):
    code = 0
    try:
        args = build_parser().parse_args(argv)
        for name in ("count", "columns", "events", "edge"):
            value = getattr(args, name, None)
            if isinstance(value, int) and value < 1:
                raise Problem(2, "--%s must be 1 or more" % name)
        load_libraries()
        result = args.fn(args)
        if getattr(args, "expect", None):
            result["expectations"] = [check(result, e) for e in args.expect]
            result["ok"] = all(row["held"] for row in result["expectations"])
            code = 0 if result["ok"] else 5
    except Problem as exc:
        result, code = {"error": str(exc)}, exc.code
        if exc.fix:
            result["fix"] = exc.fix
    except (cv2.error if "cv2" in globals() else OSError, OSError, MemoryError) as exc:
        result, code = {"error": "%s: %s" % (type(exc).__name__, str(exc).strip()[-300:])}, 3
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1 if sys.stdout.isatty() else None))
    return code


if __name__ == "__main__":
    sys.exit(main())
