"""eyeproof model: is a 3D asset good from every side, or only in the one picture it was judged by?

One nice render proves one camera. The common shortcut is to lay the reference
picture over simple geometry: the front matches and every other side is smeared,
mirrored, flat or open. This reads the mesh itself (glTF/GLB directly, other
formats through Blender), measures what the front view hides, and draws one
sheet with twelve views so the sides are looked at too.

Loaded by eyeproof.py; it needs numpy and OpenCV, which eyeproof has loaded.
"""
import base64
import fnmatch
import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import unquote

import cv2
import numpy as np

NATIVE = (".glb", ".gltf")
THROUGH_BLENDER = (".blend", ".fbx", ".obj", ".stl", ".ply", ".dae", ".usd", ".usda", ".usdc", ".usdz", ".abc", ".x3d")
COMPRESSED = ("KHR_draco_mesh_compression", "EXT_meshopt_compression")
DTYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
SIDE = 380            # one view in the sheet, pixels
SAMPLES = 900_000     # surface points that draw every view
SMEAR = 3.0           # a texel drawn this many times longer than wide reads as a streak
GRAZING = 0.342       # cos 70 degrees: past this a projected picture smears
SMEARED_PAINT = 0.5   # colour change along the smear against across it: honest paint measured 0.69 and up, baked projections 0.41 and down
PATCH = 0.006         # share of the model's size over which that change is read: smaller than the painted detail
BEND = 45             # degrees each joint of a rig without clips is turned
CROSSING_LIMIT = 400_000   # triangles; above it the crossing test is reported as not measured
# name, yaw from the front in degrees, height angle
VIEWS = (("front", 0, 0), ("yaw45", 45, 0), ("yaw90", 90, 0), ("yaw135", 135, 0),
         ("back", 180, 0), ("yaw225", 225, 0), ("yaw270", 270, 0), ("yaw315", 315, 0),
         ("above", 0, 90), ("below", 0, -90), ("high-back", 215, 40), ("low-front", 35, -40))
BLENDER_SCRIPT = """
import bpy, sys
src, dst = sys.argv[sys.argv.index('--') + 1:]
ext = src.lower().rsplit('.', 1)[-1]
if ext == 'blend':
    bpy.ops.wm.open_mainfile(filepath=src, load_ui=False, use_scripts=False)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ops = {'fbx': ('wm.fbx_import', 'import_scene.fbx'), 'obj': ('wm.obj_import',), 'stl': ('wm.stl_import',),
           'ply': ('wm.ply_import',), 'dae': ('wm.collada_import',), 'abc': ('wm.alembic_import',),
           'x3d': ('import_scene.x3d',)}.get(ext, ('wm.usd_import',))
    for name in ops:
        group, op = name.split('.')
        try:
            getattr(getattr(bpy.ops, group), op)(filepath=src)
            break
        except (AttributeError, RuntimeError) as exc:
            last = exc
    else:
        raise last
bpy.ops.export_scene.gltf(filepath=dst, export_format='GLB', export_yup=True, use_visible=(ext == 'blend'))
"""


def unit(v):
    v = np.asarray(v, np.float64)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-30)


# ------------------------------------------------------------------ reading the file

class Scene:
    """Triangles, UVs, base colours, skins and clips of one glTF file."""

    def __init__(self, path, tool):
        self.path, self.tool = Path(path), tool
        data = self.path.read_bytes()
        binary = None
        if data[:4] == b"glTF":
            at, doc = 12, None
            while at + 8 <= len(data):
                size, kind = struct.unpack_from("<I4s", data, at)
                chunk = data[at + 8:at + 8 + size]
                if kind == b"JSON":
                    doc = json.loads(chunk.decode("utf-8"))
                elif kind[:3] == b"BIN" and binary is None:
                    binary = chunk
                at += 8 + size
        else:
            doc = json.loads(data.decode("utf-8-sig"))
        if not isinstance(doc, dict) or "asset" not in doc:
            raise tool.Problem(3, "not a glTF file: %s" % path)
        self.doc, self.notes = doc, []
        self.buffers = [binary if "uri" not in b else self.fetch(b["uri"]) for b in doc.get("buffers", [])]
        self.nodes = doc.get("nodes", [])
        self.parent = {c: i for i, n in enumerate(self.nodes) for c in n.get("children", [])}
        self.pictures = {}
        self.parts = self.read_parts()

    def fetch(self, uri):
        if uri.startswith("data:"):
            return base64.b64decode(uri.split(",", 1)[1])
        target = self.path.parent / unquote(uri)
        if not target.is_file():
            raise self.tool.Problem(3, "the model names a file that is not there: %s" % uri)
        return target.read_bytes()

    def view_bytes(self, index):
        view = self.doc["bufferViews"][index]
        start = view.get("byteOffset", 0)
        return self.buffers[view["buffer"]][start:start + view["byteLength"]], view.get("byteStride")

    def accessor(self, index):
        a = self.doc["accessors"][index]
        kind, width, count = DTYPES[a["componentType"]], WIDTHS[a["type"]], a["count"]
        size = np.dtype(kind).itemsize * width
        if "bufferView" in a:
            raw, stride = self.view_bytes(a["bufferView"])
            start, stride = a.get("byteOffset", 0), stride or size
            block = np.frombuffer(raw, np.uint8)
            rows = np.lib.stride_tricks.as_strided(block[start:], (count, size), (stride, 1)) \
                if start + stride * (count - 1) + size <= len(block) and count else np.zeros((0, size), np.uint8)
            if len(rows) != count:
                raise self.tool.Problem(3, "the model is cut short: accessor %d leaves its buffer" % index)
            out = np.ascontiguousarray(rows).view(kind).reshape(count, width).copy()
        else:
            out = np.zeros((count, width), kind)
        if "sparse" in a:
            s = a["sparse"]
            raw, _ = self.view_bytes(s["indices"]["bufferView"])
            at = np.frombuffer(raw, DTYPES[s["indices"]["componentType"]], s["count"], s["indices"].get("byteOffset", 0))
            raw, _ = self.view_bytes(s["values"]["bufferView"])
            out[at] = np.frombuffer(raw, kind, s["count"] * width, s["values"].get("byteOffset", 0)).reshape(-1, width)
        if a.get("normalized") and kind is not np.float32:
            out = np.maximum(out.astype(np.float64) / np.iinfo(kind).max, -1.0)
        return out

    def picture(self, texture):
        """BGR uint8 of a texture index, or None when this Python cannot decode it."""
        tex = self.doc["textures"][texture]
        source = tex.get("source")
        for ext in tex.get("extensions", {}).values():
            source = ext.get("source", source) if source is None else source
        if source is None:
            return None, None
        if source not in self.pictures:
            image = self.doc["images"][source]
            raw = self.view_bytes(image["bufferView"])[0] if "bufferView" in image else self.fetch(image["uri"])
            img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                self.notes.append("texture %d (%s) cannot be decoded here; its material is measured as untextured"
                                  % (source, image.get("mimeType") or image.get("uri", "?")))
            self.pictures[source] = img
        return source, self.pictures[source]

    def worlds(self, clip=None, time=0.0, turned=None):
        """World matrix of every node, plus animated morph weights, at one moment of a clip (or the file's own pose).

        `turned` = (node, quaternion) turns one joint in its own space, for a rig that has no clips."""
        moved, weights = {}, {}
        if turned:
            (x1, y1, z1, w1), (x2, y2, z2, w2) = self.nodes[turned[0]].get("rotation", (0, 0, 0, 1)), turned[1]
            moved[turned[0]] = {"rotation": (w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                                             w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2)}
        for channel in (clip or {}).get("channels", []):
            node, path = channel["target"].get("node"), channel["target"]["path"]
            if node is None:
                continue
            sampler = clip["samplers"][channel["sampler"]]
            times = self.accessor(sampler["input"])[:, 0].astype(np.float64)
            values = self.accessor(sampler["output"]).astype(np.float64)
            mode = sampler.get("interpolation", "LINEAR")
            values = values.reshape(len(times), -1) if path == "weights" or mode != "CUBICSPLINE" else values
            if mode == "CUBICSPLINE":
                values = values.reshape(len(times), 3, -1)[:, 1]
            k = int(np.clip(np.searchsorted(times, time, "right") - 1, 0, len(times) - 1))
            j = min(k + 1, len(times) - 1)
            t = 0.0 if j == k or mode == "STEP" else float(np.clip((time - times[k]) / max(times[j] - times[k], 1e-9), 0, 1))
            a, b = values[k], values[j]
            if path == "rotation":
                b = -b if a @ b < 0 else b
                value = unit(a * (1 - t) + b * t)
            else:
                value = a * (1 - t) + b * t
            if path == "weights":
                weights[node] = value
            else:
                moved.setdefault(node, {})[path] = value
        done = {}

        def world(i):
            if i in done:
                return done[i]
            n, change = self.nodes[i], moved.get(i, {})
            if "matrix" in n and not change:
                local = np.array(n["matrix"], np.float64).reshape(4, 4).T
            else:
                x, y, z, w = change.get("rotation", n.get("rotation", (0, 0, 0, 1)))
                turn = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                                 [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                                 [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
                local = np.eye(4)
                local[:3, :3] = turn * np.asarray(change.get("scale", n.get("scale", (1, 1, 1))))
                local[:3, 3] = change.get("translation", n.get("translation", (0, 0, 0)))
            up = self.parent.get(i)
            done[i] = local if up is None else world(up) @ local
            return done[i]

        for i in range(len(self.nodes)):
            world(i)
        return done, weights

    def read_parts(self):
        shown, stack = set(), list(self.doc["scenes"][self.doc.get("scene", 0)].get("nodes", [])) \
            if self.doc.get("scenes") else [i for i in range(len(self.nodes)) if i not in self.parent]
        while stack:
            i = stack.pop()
            if i not in shown:
                shown.add(i)
                stack += self.nodes[i].get("children", [])
        parts = []
        for i in sorted(shown):
            node = self.nodes[i]
            if "mesh" not in node:
                continue
            mesh = self.doc["meshes"][node["mesh"]]
            for k, prim in enumerate(mesh["primitives"]):
                mode, at = prim.get("mode", 4), prim["attributes"]
                if mode not in (4, 5, 6) or "POSITION" not in at:
                    continue
                points = self.accessor(at["POSITION"]).astype(np.float64)
                index = self.accessor(prim["indices"])[:, 0].astype(np.int64) if "indices" in prim else np.arange(len(points))
                if mode == 4:
                    faces = index[:len(index) // 3 * 3].reshape(-1, 3)
                elif mode == 5:
                    faces = np.stack([index[:-2], index[1:-1], index[2:]], 1)
                    faces[1::2] = faces[1::2][:, [1, 0, 2]]
                else:
                    faces = np.stack([np.full(len(index) - 2, index[0]), index[1:-1], index[2:]], 1)
                if faces.size and faces.max() >= len(points):
                    raise self.tool.Problem(3, "the model is damaged: a triangle names a vertex that does not exist")
                material = self.doc["materials"][prim["material"]] if "material" in prim else {}
                pbr = material.get("pbrMetallicRoughness", {})
                gloss = material.get("extensions", {}).get("KHR_materials_pbrSpecularGlossiness", {})
                slot = pbr.get("baseColorTexture") or gloss.get("diffuseTexture") or material.get("emissiveTexture")
                uv, source, picture = None, None, None
                if slot:
                    move = slot.get("extensions", {}).get("KHR_texture_transform", {})
                    name = "TEXCOORD_%d" % move.get("texCoord", slot.get("texCoord", 0))
                    source, picture = self.picture(slot["index"])
                    if name in at and picture is not None:
                        uv = self.accessor(at[name]).astype(np.float64)
                        if move:
                            c, s = math.cos(move.get("rotation", 0)), math.sin(move.get("rotation", 0))
                            uv = (uv * np.asarray(move.get("scale", (1, 1)))) @ np.array([[c, -s], [s, c]]) + np.asarray(move.get("offset", (0, 0)))
                part = {"name": "%s%s" % (node.get("name") or mesh.get("name") or "mesh%d" % node["mesh"], "" if len(mesh["primitives"]) == 1 else "#%d" % k),
                        "node": i, "points": points, "faces": faces, "uv": uv, "picture": source if uv is not None else None,
                        "factor": np.asarray(pbr.get("baseColorFactor", gloss.get("diffuseFactor", (1, 1, 1, 1))), np.float64),
                        "both_sides": bool(material.get("doubleSided")), "colour": None, "skin": None, "morphs": [],
                        "weights": mesh.get("weights") or node.get("weights")}
                if "COLOR_0" in at:
                    c = self.accessor(at["COLOR_0"]).astype(np.float64)
                    part["colour"] = c[:, :3]
                if "skin" in node and "JOINTS_0" in at and "WEIGHTS_0" in at:
                    sets = [n for n in range(4) if "JOINTS_%d" % n in at and "WEIGHTS_%d" % n in at]
                    part["joints"] = np.concatenate([self.accessor(at["JOINTS_%d" % n]).astype(np.int64) for n in sets], 1)
                    share = np.concatenate([self.accessor(at["WEIGHTS_%d" % n]).astype(np.float64) for n in sets], 1)
                    part["share"], part["skin"] = share / np.maximum(share.sum(1, keepdims=True), 1e-9), node["skin"]
                part["morphs"] = [self.accessor(t["POSITION"]).astype(np.float64) for t in prim.get("targets", []) if "POSITION" in t]
                parts.append(part)
        return parts

    def posed(self, part, worlds, weights):
        points = part["points"]
        amounts = weights.get(part["node"], part["weights"])
        if part["morphs"] and amounts is not None:
            points = points + sum(w * m for w, m in zip(amounts, part["morphs"]) if w)
        if part["skin"] is None:
            m = worlds[part["node"]]
            return points @ m[:3, :3].T + m[:3, 3]
        skin = self.doc["skins"][part["skin"]]
        bind = self.accessor(skin["inverseBindMatrices"]).astype(np.float64).reshape(-1, 4, 4).transpose(0, 2, 1) \
            if "inverseBindMatrices" in skin else np.repeat(np.eye(4)[None], len(skin["joints"]), 0)
        joints = np.stack([worlds[j] for j in skin["joints"]]) @ bind
        blended = np.einsum("vj,vjab->vab", part["share"], joints[np.minimum(part["joints"], len(joints) - 1)])
        return np.einsum("vab,vb->va", blended[:, :3, :3], points) + blended[:, :3, 3]


def through_blender(path, tool, folder):
    blender = os.environ.get("BLENDER_EXE") or shutil.which("blender")
    if not blender:
        raise tool.Problem(4, "%s needs Blender to be read, and Blender is not on PATH" % path.suffix,
                           "export the model as .glb, or install Blender (uabs creative --install blender)")
    script, target = Path(folder) / "convert.py", Path(folder) / "model.glb"
    script.write_text(BLENDER_SCRIPT, encoding="utf-8")
    command = [blender, "--background", "--factory-startup", "--python-exit-code", "7", "--python", str(script), "--", str(path.resolve()), str(target)]
    try:
        done = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=600, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise tool.Problem(4, "Blender did not finish reading %s in 10 minutes" % path.name)
    if done.returncode or not target.is_file():
        lines = [line.strip() for line in (done.stderr + "\n" + done.stdout).splitlines() if "rror" in line]
        raise tool.Problem(3, "Blender could not convert %s: %s" % (path.name, (lines or ["exit %d" % done.returncode])[-1][:300]))
    return target


# ------------------------------------------------------------------ surface maths

class Surface:
    """Every triangle of the model in one set of arrays, in the file's own pose."""

    def __init__(self, scene):
        self.scene, self.parts = scene, scene.parts
        worlds, weights = scene.worlds()
        self.points = [scene.posed(p, worlds, weights) for p in self.parts]
        starts = np.cumsum([0] + [len(p) for p in self.points])
        # A mirrored node turns the winding of its mesh over (glTF 2.0); a skinned mesh does not follow its node.
        over = [p["skin"] is None and np.linalg.det(worlds[p["node"]][:3, :3]) < 0 for p in self.parts]
        self.faces = np.concatenate([(p["faces"][:, ::-1] if m else p["faces"]) + s for p, s, m in zip(self.parts, starts, over)])
        self.owner = np.concatenate([np.full(len(p["faces"]), i) for i, p in enumerate(self.parts)])
        self.all = np.concatenate(self.points)
        self.low, self.high = self.all.min(0), self.all.max(0)
        self.size = float(np.linalg.norm(self.high - self.low)) or 1.0
        self.normal, self.area = self.shape_of(self.all)
        keep = self.area > (self.size * 1e-7) ** 2
        self.degenerate = int((~keep).sum())
        self.faces, self.owner, self.normal, self.area = self.faces[keep], self.owner[keep], self.normal[keep], self.area[keep]
        if not len(self.faces):
            raise scene.tool.Problem(3, "the model has no surface: every triangle is empty")
        self.uv = np.concatenate([p["uv"] if p["uv"] is not None else np.zeros((len(p["points"]), 2)) for p in self.parts])
        self.textured = np.array([p["uv"] is not None for p in self.parts])[self.owner]
        _, self.weld = np.unique(np.round((self.all - self.low) / (self.size * 1e-5)).astype(np.int64), axis=0, return_inverse=True)
        self.weld = self.weld.ravel()
        self.piece = self.pieces()
        self.streak = np.zeros(len(self.faces), bool)
        self.measure_texels()

    def shape_of(self, points):
        a, b, c = (points[self.faces[:, i]] for i in range(3))
        cross = np.cross(b - a, c - a)
        length = np.linalg.norm(cross, axis=1)
        return cross / np.maximum(length, 1e-30)[:, None], length / 2

    def pieces(self):
        """Connected piece of every triangle, after joining vertices that share a place."""
        w = self.weld[self.faces]
        tag = np.arange(w.max() + 1)
        while True:
            low = tag[w].min(1)
            new = tag.copy()
            for i in range(3):
                np.minimum.at(new, w[:, i], low)
            new = new[new]
            if np.array_equal(new, tag):
                break
            tag = new
        _, piece = np.unique(tag[w[:, 0]], return_inverse=True)
        return piece.ravel()

    def measure_texels(self):
        """Per triangle: is a texture that has detail stretched into streaks here?"""
        self.flat_colour, self.stretched = np.zeros(len(self.faces), bool), np.zeros(len(self.faces), bool)
        for source, picture in self.scene.pictures.items():
            if picture is None:
                continue
            mine = np.flatnonzero(self.textured & np.isin(self.owner, [i for i, p in enumerate(self.parts) if p["picture"] == source]))
            if not len(mine):
                continue
            h, w = picture.shape[:2]
            f = self.faces[mine]
            uv = self.uv[f] * (w, h)
            e1, e2 = self.all[f[:, 1]] - self.all[f[:, 0]], self.all[f[:, 2]] - self.all[f[:, 0]]
            t = unit(e1)
            b = np.cross(self.normal[mine], t)
            # texels per unit along the two directions of the triangle's own plane
            flat = np.stack([np.stack([(e1 * t).sum(1), (e2 * t).sum(1)], 1), np.stack([(e1 * b).sum(1), (e2 * b).sum(1)], 1)], 1)
            jac = np.stack([uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]], 2) @ np.linalg.inv(flat)
            s = np.linalg.svd(jac, compute_uv=False)
            span = np.ptp(uv, axis=1).max(1)
            self.flat_colour[mine] = span < 1.0
            grey = cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY).astype(np.float32)
            reach = (max(9, max(h, w) // 57 | 1),) * 2  # the same patch of the picture at 512 and at 4096 pixels
            busy = cv2.blur(np.abs(grey - cv2.blur(grey, reach)), reach)
            at = np.floor(uv.mean(1)).astype(np.int64) % (w, h)
            long = (s[:, 0] > SMEAR * np.maximum(s[:, 1], 1e-12)) & (span >= 2.0)
            self.stretched[mine] = long
            self.streak[mine] = long & (busy[at[:, 1], at[:, 0]] > 2.0)

    def share(self, mask, of=None):
        total = self.area.sum() if of is None else self.area[of].sum()
        return float(self.area[mask].sum() / total) if total else 0.0


def fit_projection(surface, rng):
    """The one flat or camera projection that explains most of the textured surface, and what it does to the sides.

    Laying a picture over a model makes the UVs one linear (or camera) function of the 3D position.
    An unwrapped model needs a different function per island, so no single one explains much of it."""
    best = None
    for source, picture in surface.scene.pictures.items():
        if picture is None:
            continue
        owners = [i for i, p in enumerate(surface.parts) if p["picture"] == source]
        mine = np.flatnonzero(np.isin(surface.owner, owners) & surface.textured & ~surface.flat_colour)
        if len(mine) < 8:
            continue
        area = surface.area[mine]
        f = surface.faces[rng.choice(mine, 3000, p=area / area.sum())]
        centre, scale = (surface.low + surface.high) / 2, surface.size / 2
        P = np.concatenate([(surface.all[f] - centre) / scale, np.ones((len(f), 3, 1))], 2)
        UV = surface.uv[f]
        spread = np.percentile(UV.reshape(-1, 2), 98, axis=0) - np.percentile(UV.reshape(-1, 2), 2, axis=0)
        if spread.min() < 0.02:
            continue  # a palette or a gradient strip, not a picture
        tol = 0.012 * spread.max()
        picks = rng.integers(0, len(f), (500, 3))
        flat_a = P[picks[:, :2]].reshape(500, 6, 4)
        flat_b = UV[picks[:, :2]].reshape(500, 6, 2)
        maps = np.linalg.pinv(flat_a, rcond=1e-3) @ flat_b                       # 500 x 4 x 2: flat projections
        wrong = np.abs(np.einsum("tcp,mpk->mtck", P[:800], maps) - UV[None, :800]).max((2, 3)) > tol
        order = np.argsort(wrong.mean(1))[:5]
        candidates = [("flat", maps[m]) for m in order]
        cam_a, cam_b = P[picks].reshape(500, 9, 4), UV[picks].reshape(500, 9, 2)
        zero = np.zeros_like(cam_a)
        rows = np.concatenate([np.concatenate([cam_a, zero, -cam_a * cam_b[..., :1]], 2),
                               np.concatenate([zero, cam_a, -cam_a * cam_b[..., 1:]], 2)], 1)
        cams = np.linalg.svd(rows)[2][:, -1].reshape(500, 3, 4)
        seen = np.einsum("tcp,mkp->mtck", P[:800], cams)
        with np.errstate(divide="ignore", invalid="ignore"):
            wrong = ~(np.abs(seen[..., :2] / seen[..., 2:] - UV[None, :800]).max((2, 3)) <= tol)
        candidates += [("camera", cams[m]) for m in np.argsort(wrong.mean(1))[:5]]
        g = surface.faces[mine]
        points = np.concatenate([(surface.all[g] - centre) / scale, np.ones((len(g), 3, 1))], 2)
        for kind, m in candidates:
            if kind == "flat":
                error = np.abs(points @ m - surface.uv[g]).max((1, 2))
                sizes = np.linalg.svd(m[:3], compute_uv=False)
                if sizes[1] < 0.1 * sizes[0]:
                    continue
                axis = np.repeat(unit(np.cross(m[:3, 0], m[:3, 1]))[None], len(g), 0)
            else:
                seen = points @ m.T
                with np.errstate(divide="ignore", invalid="ignore"):
                    error = np.abs(seen[..., :2] / seen[..., 2:] - surface.uv[g]).max((1, 2))
                eye = np.linalg.svd(m)[2][-1]
                if abs(eye[3]) < 1e-6 or np.linalg.svd(m[:, :3], compute_uv=False)[1] < 1e-6:
                    continue
                axis = unit(eye[:3] / eye[3] - points[:, :, :3].mean(1))
            fits = error <= tol
            share = float(area[fits].sum() / area.sum())
            if best and share <= best["share"] + (0.02 if kind == "camera" else 0):
                continue
            facing = (surface.normal[mine] * axis).sum(1)
            if area[fits & (facing > 0)].sum() < area[fits & (facing < 0)].sum():
                facing, axis = -facing, -axis
            inside = max(area[fits].sum(), 1e-30)
            best = {"share": share, "kind": kind, "from": axis[fits].mean(0) if fits.any() else axis[0],
                    "grazing": float(area[fits & (np.abs(facing) < GRAZING)].sum() / inside),
                    "through": float(area[fits & (facing <= -GRAZING)].sum() / inside), "picture": source}
    return best


def paint_smear(surface, rng):
    """Does the paint itself hardly change along one direction, whatever the UV layout?

    Projecting a picture and then baking it into a clean unwrap hides the projection from the UVs, but
    the sides still carry streaks: colour runs along the old camera axis. Returns (along / across, axis)
    for the most streaked direction, or None where that says nothing (flat colour, or no side and no face
    to compare)."""
    starts = np.cumsum([0] + [len(p["points"]) for p in surface.parts])
    useful = np.array([p["uv"] is not None or p["colour"] is not None for p in surface.parts])[surface.owner]
    mine = np.flatnonzero(useful)
    if len(mine) < 24:
        return None
    area = surface.area[mine]
    pick = rng.choice(mine, 8000, p=area / area.sum())
    corners = surface.all[surface.faces[pick]]
    normal = surface.normal[pick]
    e1 = unit(corners[:, 1] - corners[:, 0])
    e2 = np.cross(normal, e1)
    # Colour is read in a small patch of each triangle: across a whole large one, spots of paint average to noise.
    spot, longest = rng.dirichlet((1, 1, 1), len(pick))[:, None], np.linalg.norm(corners - np.roll(corners, 1, 1), axis=2).max(1)
    bary = spot + (rng.dirichlet((1.5, 1.5, 1.5), (len(pick), 10)) - spot) * np.minimum(1.0, PATCH * surface.size / longest)[:, None, None]
    colour = np.zeros((len(pick), 10, 3))
    for i, part in enumerate(surface.parts):
        row = np.flatnonzero(surface.owner[pick] == i)
        if not len(row):
            continue
        f = surface.faces[pick[row]]
        c = np.ones((len(row), 10, 3))
        if part["uv"] is not None:
            picture = surface.scene.pictures[part["picture"]]
            h, w = picture.shape[:2]
            uv = np.einsum("nkc,ncd->nkd", bary[row], surface.uv[f]).reshape(-1, 2) % 1.0
            x, y = (uv[:, 0] * w - 0.5).astype(np.float32), (uv[:, 1] * h - 0.5).astype(np.float32)
            read = [cv2.remap(picture, x[k:k + 30000, None], y[k:k + 30000, None], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                    for k in range(0, len(x), 30000)]
            c = np.concatenate(read).reshape(len(row), 10, 3) / 255.0
        if part["colour"] is not None:
            c = c * np.einsum("nkc,ncd->nkd", bary[row], part["colour"][f - starts[i]])
        colour[row] = c
    spots = np.einsum("nkc,ncd->nkd", bary, corners) - corners[:, :1]
    flat = np.stack([(spots * e1[:, None]).sum(2), (spots * e2[:, None]).sum(2), np.ones(spots.shape[:2])], 2)
    slope = np.einsum("nab,nbc->nac", np.linalg.pinv(flat, rcond=1e-9), colour)[:, :2]      # along e1, along e2
    # Every spot votes with about the same weight: the hard seam where two pictures meet must not outvote the streaks.
    steep = np.sqrt((slope ** 2).sum((1, 2)))
    typical = np.median(steep[steep > 1e-3 / surface.size]) if (steep > 1e-3 / surface.size).sum() > 200 else 0
    if not typical:
        return None
    slope *= np.minimum(1.0, typical / np.maximum(steep, 1e-12))[:, None, None]
    world = np.einsum("nda,nac->ndc", np.stack([e1, e2], 2), slope)
    energy = (world ** 2).sum((1, 2))
    k = np.arange(400) + 0.5
    tilt, spin = np.arccos(1 - k / 400), np.pi * (1 + 5 ** 0.5) * k
    ways = np.concatenate([np.eye(3), np.stack([np.cos(spin) * np.sin(tilt), np.sin(spin) * np.sin(tilt), np.cos(tilt)], 1)])
    best = None
    for way in ways:
        lean = np.abs(normal @ way)
        sides, faces = lean < 0.5, lean > 0.7
        # Grain on a plank or stripes on a pillar are streaks too, but almost nothing faces along them.
        if sides.mean() < 0.1 or faces.mean() < 0.15 or energy[faces].mean() < 0.3 * energy[sides].mean():
            continue
        t1 = unit(way - (normal[sides] @ way)[:, None] * normal[sides])
        t2 = np.cross(normal[sides], t1)
        along = (np.einsum("nd,ndc->nc", t1, world[sides]) ** 2).sum()
        across = (np.einsum("nd,ndc->nc", t2, world[sides]) ** 2).sum()
        if across > 1e-9 * sides.sum() / surface.size ** 2 and (best is None or along / across < best[0]):
            best = (float(along / across), way, float(sides.mean()))
    return best


def turned_faces(corners, area):
    """Triangles that face the other way than their neighbours do, on the smaller side of each connected surface.

    Two triangles on one edge agree when they walk it in opposite directions. Every triangle stands in the graph twice,
    as it is and turned over; an edge joins the copies that agree. What then belongs with the first triangle only when
    turned over is one side, the rest the other; a surface where both copies meet (a Moebius strip) has no sides."""
    count = len(corners)
    whole = np.flatnonzero((corners != np.roll(corners, 1, 1)).all(1))
    ends = np.concatenate([corners[whole][:, [i, (i + 1) % 3]] for i in range(3)])
    face, forward = np.tile(whole, 3), ends[:, 0] < ends[:, 1]
    _, edge, uses = np.unique(np.sort(ends, 1), axis=0, return_inverse=True, return_counts=True)
    order = np.argsort(edge.ravel(), kind="stable")
    one, two = order[uses[edge.ravel()[order]] == 2].reshape(-1, 2).T      # an edge of three or more triangles says nothing
    over = np.where(forward[one] == forward[two], count, 0)
    a = np.concatenate([face[one], face[one] + count])
    b = np.concatenate([face[two] + over, face[two] + count - over])
    tag = np.arange(2 * count)
    while True:
        low, new = np.minimum(tag[a], tag[b]), tag.copy()
        for at in (a, b, tag[a], tag[b]):
            np.minimum.at(new, at, low)
        new = new[new]
        if np.array_equal(new, tag):
            break
        tag = new
    asis, over = tag[:count], tag[count:]
    second, surface = asis > over, np.minimum(asis, over)
    whole_area, second_area = np.bincount(surface, area, count), np.bincount(surface, area * second, count)
    return (second != (second_area * 2 > whole_area)[surface]) & (asis != over)


def cells_of(low, high, cell):
    """(triangle, cell key) rows for every grid cell a triangle's box touches."""
    a, b = np.floor(low / cell).astype(np.int64), np.floor(high / cell).astype(np.int64)
    n = b - a + 1
    count = n.prod(1)
    tri = np.repeat(np.arange(len(a)), count)
    k = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    n, a = n[tri], a[tri]
    x, y, z = k % n[:, 0], k // n[:, 0] % n[:, 1], k // (n[:, 0] * n[:, 1])
    c = a + np.stack([x, y, z], 1) + (1 << 20)
    return tri, (c[:, 0] << 42) | (c[:, 1] << 21) | c[:, 2]


def crossings(points, faces, weld):
    """Triangle pairs that pass through each other: (first, second, place). Neighbours that share a corner do not count."""
    corner = points[faces]
    low, high = corner.min(1), corner.max(1)
    base = low.min(0)
    low, high = low - base, high - base
    cell = max(float(np.percentile((high - low).max(1), 90)), float(high.max()) / 1000, 1e-9)
    while (np.floor(high / cell) - np.floor(low / cell) + 1).prod(1).sum() > 6_000_000:
        cell *= 1.6
    tri, key = cells_of(low, high, cell)
    order = np.argsort(key, kind="stable")
    tri, key = tri[order], key[order]
    end = np.searchsorted(key, key, "right")
    count = end - np.arange(len(key)) - 1
    found, welded = [], weld[faces]
    done = np.concatenate([[0], np.cumsum(count)])
    start = 0
    while start < len(key):
        stop = max(start + 1, int(np.searchsorted(done, done[start] + 3_000_000, "right")) - 1)
        n = count[start:stop]
        first = np.repeat(np.arange(start, stop), n)
        second = first + 1 + np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        i, j = tri[first], tri[second]
        near = ((low[i] <= high[j]) & (low[j] <= high[i])).all(1)
        i, j = np.minimum(i[near], j[near]), np.maximum(i[near], j[near])
        pair = np.unique(i * len(faces) + j)
        i, j = pair // len(faces), pair % len(faces)
        apart = ~(welded[i][:, :, None] == welded[j][:, None, :]).any((1, 2))
        i, j = i[apart], j[apart]
        hit = np.zeros(len(i), bool)
        place = np.zeros((len(i), 3))
        for p, q in ((i, j), (j, i)):
            t0, e1, e2 = corner[q, 0], corner[q, 1] - corner[q, 0], corner[q, 2] - corner[q, 0]
            for a, b in ((0, 1), (1, 2), (2, 0)):
                o, d = corner[p, a], corner[p, b] - corner[p, a]
                h = np.cross(d, e2)
                det = (e1 * h).sum(1)
                with np.errstate(divide="ignore", invalid="ignore"):
                    f = 1 / det
                    s = o - t0
                    u = f * (s * h).sum(1)
                    c = np.cross(s, e1)
                    v = f * (d * c).sum(1)
                    t = f * (e2 * c).sum(1)
                    ok = (np.abs(det) > 1e-14) & (u > 1e-4) & (v > 1e-4) & (u + v < 1 - 1e-4) & (t > 1e-4) & (t < 1 - 1e-4)
                new = ok & ~hit
                place[new] = o[new] + d[new] * t[new, None]
                hit |= ok
        if hit.any():
            found.append((i[hit], j[hit], place[hit]))
        start = stop
    if not found:
        return np.zeros(0, np.int64), np.zeros(0, np.int64), np.zeros((0, 3))
    i, j, place = (np.concatenate([row[k] for row in found]) for k in range(3))
    _, first = np.unique(i * len(faces) + j, return_index=True)
    return i[first], j[first], place[first]


# ------------------------------------------------------------------ drawing the sides

def scatter(surface, rng):
    """Points spread evenly over the surface with their colour, so any view can be drawn from them."""
    edges = np.cumsum(surface.area)
    face = np.searchsorted(edges, (np.arange(SAMPLES) + rng.random(SAMPLES)) / SAMPLES * edges[-1])
    face = np.minimum(face, len(edges) - 1)
    a, b = np.sqrt(rng.random(SAMPLES)), rng.random(SAMPLES)
    bary = np.stack([1 - a, a * (1 - b), a * b], 1)
    f = surface.faces[face]
    place = np.einsum("nc,ncd->nd", bary, surface.all[f])
    colour = np.full((SAMPLES, 3), 0.6)
    owner = surface.owner[face]
    starts = np.cumsum([0] + [len(p["points"]) for p in surface.parts])
    for i, part in enumerate(surface.parts):
        mine = np.flatnonzero(owner == i)
        if not len(mine):
            continue
        c = np.repeat(part["factor"][None, :3], len(mine), 0) if part["uv"] is not None or (part["factor"][:3] < 1).any() else colour[mine]
        if part["uv"] is not None:
            picture = surface.scene.pictures[part["picture"]]
            h, w = picture.shape[:2]
            uv = np.einsum("nc,ncd->nd", bary[mine], surface.uv[f[mine]])
            at = np.floor(uv * (w, h)).astype(np.int64) % (w, h)
            c = c * (picture[at[:, 1], at[:, 0], ::-1] / 255.0) ** 2.2
        if part["colour"] is not None:
            c = c * np.einsum("nc,ncd->nd", bary[mine], part["colour"][f[mine] - starts[i]])
        colour[mine] = c
    both = np.array([p["both_sides"] for p in surface.parts])[owner]
    return {"place": place, "normal": surface.normal[face], "colour": np.clip(colour, 0, 1) ** (1 / 2.2) * 255,
            "both": both, "streak": surface.streak[face]}


def camera(yaw, height):
    a, e = math.radians(yaw), math.radians(height)
    towards = np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
    up = np.array([-math.sin(a) * math.sin(e), math.cos(e), -math.cos(a) * math.sin(e)])
    return np.cross(up, towards), up, towards


def draw(dots, centre, size, yaw, height):
    right, up, towards = camera(yaw, height)
    local = dots["place"] - centre
    scale = (SIDE - 24) / size
    x = np.floor(SIDE / 2 + local @ right * scale).astype(np.int64)
    y = np.floor(SIDE / 2 - local @ up * scale).astype(np.int64)
    pixel = np.clip(y, 0, SIDE - 1) * SIDE + np.clip(x, 0, SIDE - 1)
    depth = local @ towards
    far = np.int64((depth.max() - depth) / size * (1 << 30)) << 21 | np.arange(len(pixel))  # nearest first, the point's number in the low bits
    nearest = np.full(SIDE * SIDE, np.iinfo(np.int64).max)
    np.minimum.at(nearest, pixel, far)
    some = nearest != np.iinfo(np.int64).max
    point = np.where(some, nearest & ((1 << 21) - 1), 0)
    front = np.where(some, depth[point], -np.inf).reshape(SIDE, SIDE)
    # Between two sparse samples a pixel can show a surface further back: take the neighbour that hides it.
    padded, ids = np.pad(front, 1, constant_values=-np.inf), np.pad(point.reshape(SIDE, SIDE), 1)
    turns = [(a, b) for a in (0, 1, 2) for b in (0, 1, 2) if (a, b) != (1, 1)]
    around = np.stack([padded[a:a + SIDE, b:b + SIDE] for a, b in turns])
    behind = ((around > front + 0.015 * size).sum(0) >= 4) & some.reshape(SIDE, SIDE)
    pick = around.argmax(0)
    named = np.take_along_axis(np.stack([ids[a:a + SIDE, b:b + SIDE] for a, b in turns]), pick[None], 0)[0]
    point = np.where(behind, named, point.reshape(SIDE, SIDE)).ravel()
    front = np.where(behind, around.max(0), front)
    first, at = point[some], np.flatnonzero(some)
    facing = dots["normal"][first] @ towards
    mask = np.zeros(SIDE * SIDE, bool)
    mask[at] = True
    plain = np.zeros((SIDE * SIDE, 3), np.float32)
    plain[at] = dots["colour"][first, ::-1]
    light = np.ones(SIDE * SIDE, np.float32)
    light[at] = 0.45 + 0.55 * np.abs(facing)
    hole = np.zeros(SIDE * SIDE, bool)
    hole[at] = (facing < -0.05) & ~dots["both"][first]
    streak = np.zeros(SIDE * SIDE, bool)
    streak[at] = dots["streak"][first]
    shape = (SIDE, SIDE)
    # A lone row of far-side points along an outline is sampling, not a hole.
    hole = cv2.morphologyEx(hole.reshape(shape).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    return {"mask": mask.reshape(shape), "plain": plain.reshape(SIDE, SIDE, 3), "light": light.reshape(shape),
            "hole": hole, "streak": streak.reshape(shape), "front": front, "axes": (right, up, towards)}


def fine(view):
    """Brightness detail of a view without its large shapes, and where it is trustworthy."""
    grey = cv2.cvtColor(np.clip(view["plain"], 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
    mask = view["mask"].astype(np.float32)
    weight = np.maximum(cv2.GaussianBlur(mask, (0, 0), 6), 1e-3)
    grey = cv2.GaussianBlur(grey * mask, (0, 0), 1.2) / np.maximum(cv2.GaussianBlur(mask, (0, 0), 1.2), 1e-3)
    high = grey - cv2.GaussianBlur(grey * mask, (0, 0), 6) / weight
    return high, cv2.erode(view["mask"].astype(np.uint8), np.ones((7, 7), np.uint8)) > 0


def subject_of(picture, alpha):
    """The subject of a reference picture, from its alpha or its even backdrop; None when neither is there."""
    if alpha is not None and np.mean(alpha < 8) > 0.02:
        return alpha > 128
    edge = np.concatenate([picture[0], picture[-1], picture[:, 0], picture[:, -1]]).astype(np.float32)
    back = np.median(edge, axis=0)
    if np.mean(np.abs(edge - back).max(1) < 18) < 0.9:
        return None
    mask = (np.abs(picture.astype(np.float32) - back).max(2) > 24).astype(np.uint8)
    return cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0


def boxed(mask, edge=128):
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return None
    crop = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.uint8) * 255
    k = edge / max(crop.shape)
    crop = cv2.resize(crop, (max(1, round(crop.shape[1] * k)), max(1, round(crop.shape[0] * k))), interpolation=cv2.INTER_AREA) > 127
    out = np.zeros((edge, edge), bool)
    y, x = (edge - crop.shape[0]) // 2, (edge - crop.shape[1]) // 2
    out[y:y + crop.shape[0], x:x + crop.shape[1]] = crop
    return out


def pasted_share(reference, picture):
    """How much of the reference picture sits in a texture as one undistorted copy (0..1)."""
    small = [cv2.cvtColor(p if max(p.shape[:2]) <= 1024 else cv2.resize(p, None, fx=1024 / max(p.shape[:2]), fy=1024 / max(p.shape[:2]), interpolation=cv2.INTER_AREA),
                          cv2.COLOR_BGR2GRAY) for p in (reference, picture)]
    best = 0.0
    for flip in (False, True):
        a, b = small[0], cv2.flip(small[1], 1) if flip else small[1]
        finder = cv2.SIFT_create(2500)
        (ka, da), (kb, db) = finder.detectAndCompute(a, None), finder.detectAndCompute(b, None)
        if da is None or db is None or len(ka) < 12 or len(kb) < 12:
            continue
        pairs = [m[0] for m in cv2.BFMatcher().knnMatch(da, db, k=2) if len(m) == 2 and m[0].distance < 0.75 * m[1].distance]
        if len(pairs) < 12:
            continue
        src = np.float32([ka[m.queryIdx].pt for m in pairs])
        dst = np.float32([kb[m.trainIdx].pt for m in pairs])
        cv2.setRNGSeed(7)
        found, good = cv2.estimateAffine2D(src, dst, ransacReprojThreshold=4.0)
        if found is None or good.sum() < 12:
            continue
        hits, every = src[good.ravel() == 1], np.float32([k.pt for k in ka])
        grid = lambda pts: set(map(tuple, (pts // (max(a.shape) / 12)).astype(int)))  # noqa: E731
        best = max(best, len(grid(hits)) / max(1, len(grid(every))))
    return best


# ------------------------------------------------------------------ poses

def busiest_joints(scene, surface):
    """Joints that move part of the skin but not all of it, by how much surface they carry."""
    carried, total = {}, 0.0
    corner_area = np.repeat(surface.area / 3, 3)
    per_point = np.bincount(surface.faces.ravel(), corner_area, len(surface.all))
    start = 0
    for part in surface.parts:
        size = len(part["points"])
        if part["skin"] is not None:
            joints = scene.doc["skins"][part["skin"]]["joints"]
            load = np.bincount(np.minimum(part["joints"], len(joints) - 1).ravel(), (part["share"] * per_point[start:start + size, None]).ravel(), len(joints))
            total += per_point[start:start + size].sum()
            for joint, amount in zip(joints, load):
                carried[joint] = carried.get(joint, 0.0) + float(amount)
        start += size

    def below(joint):
        return carried.get(joint, 0.0) + sum(below(c) for c in scene.nodes[joint].get("children", []))
    moving = {j: below(j) for j in carried}
    return sorted((j for j, v in moving.items() if 0.01 * total < v < 0.9 * total), key=lambda j: -moving[j])


def poses_of(scene, surface, budget, rest_pairs):
    """Clip moments compared with the file's own pose: stretched skin and parts that newly pass through each other."""
    clips = [(c.get("name") or "clip%d" % i, c) for i, c in enumerate(scene.doc.get("animations", []))]
    if budget < 1:
        return []
    moments = [(name, clip, None) for name, clip in clips[:max(1, budget // 2)]]
    if len(clips) > len(moments):
        scene.notes.append("only the first %d of %d clips were tested: --poses %d tests every clip" % (len(moments), len(clips), 2 * len(clips)))
    if not clips:
        moments = [("bend %s" % scene.nodes[j].get("name", "joint %d" % j), None, j) for j in busiest_joints(scene, surface)[:budget]]
    if not moments:
        return []
    f = surface.faces
    edges = np.stack([f, np.roll(f, -1, 1)], 2)
    rest = np.linalg.norm(surface.all[edges[..., 0]] - surface.all[edges[..., 1]], axis=2)
    solid = rest > surface.size * 1e-5
    each, rows, half = max(2, budget // len(moments)) if clips else 2, [], math.radians(BEND) / 2
    for name, clip, joint in moments:
        ends = [scene.accessor(s["input"])[-1, 0] for s in clip["samplers"]] if clip else []
        length = float(max(ends)) if ends else 0.0
        for k in range(each):
            time = length * (k + 0.5) / each
            if clip:
                worlds, weights = scene.worlds(clip, time)
            else:
                turn = (math.sin(half), 0, 0, math.cos(half)) if k == 0 else (0, 0, math.sin(half), math.cos(half))
                worlds, weights = scene.worlds(turned=(joint, turn))
            points = np.concatenate([scene.posed(p, worlds, weights) for p in scene.parts])
            now = np.linalg.norm(points[edges[..., 0]] - points[edges[..., 1]], axis=2)
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = np.where(solid, now / rest, 1.0)
            whole = np.median(ratio[solid]) if solid.any() else 1.0
            ratio = ratio / max(whole, 1e-9)
            bad = (ratio.max(1) > 1.8) | (ratio.min(1) < 0.4)
            row = {"clip": name, "time": round(time, 3), "stretched_share": surface.share(bad), "stretch_max": float(ratio.max())}
            if bad.any():
                worst = np.argmax(np.abs(np.log(np.maximum(ratio, 1e-6))).max(1))
                row["worst"] = surface.parts[surface.owner[worst]]["name"]
            if rest_pairs is not None:
                i, j, place = crossings(points, f, surface.weld)
                new = ~np.isin(i * len(f) + j, rest_pairs)
                row["new_crossing_share"] = len(np.unique(np.concatenate([i[new], j[new]]))) / len(f)
                if new.any():
                    both = np.stack([surface.owner[i[new]], surface.owner[j[new]]], 1)
                    names, n = np.unique(np.sort(both, 1), axis=0, return_counts=True)
                    top = names[np.argmax(n)]
                    row["crossing_parts"] = [surface.parts[top[0]]["name"], surface.parts[top[1]]["name"]]
                    row["crossing_at"] = [round(float(v), 4) for v in np.median(place[new], 0)]
            rows.append(row)
    return rows


# ------------------------------------------------------------------ the command

def run(args, tool):
    r = tool.r
    path = Path(args.model)
    with tempfile.TemporaryDirectory(prefix="eyeproof-model-") as folder:
        return measure(args, tool, load(path, tool, folder), path, r, folder)


def load(path, tool, folder):
    if not path.is_file():
        raise tool.Problem(3, "no such file: %s" % path)
    source = path
    if path.suffix.lower() not in NATIVE:
        if path.suffix.lower() not in THROUGH_BLENDER:
            raise tool.Problem(2, "%s is not a model this reads" % (path.suffix or path.name), "export it as .glb")
        source = through_blender(path, tool, folder)
    try:
        scene = Scene(source, tool)
        if set(COMPRESSED) & set(scene.doc.get("extensionsUsed", [])):
            raise KeyError("compressed")
    except (KeyError, IndexError, ValueError, struct.error) as exc:
        if source != path or not (os.environ.get("BLENDER_EXE") or shutil.which("blender")):
            raise tool.Problem(3, "cannot read the model (%s: %s)" % (type(exc).__name__, exc), "export it again as a plain .glb without compression")
        scene = Scene(through_blender(path, tool, folder), tool)
    if not scene.parts:
        raise tool.Problem(3, "the model has no triangles: %s" % path.name)
    return scene


def in_sight(view, places, centre, size):
    """Which of these places the camera of a drawn view really sees."""
    right, up, towards = view["axes"]
    scale = (SIDE - 24) / size
    x = np.clip(SIDE / 2 + (places - centre) @ right * scale, 0, SIDE - 1).astype(int)
    y = np.clip(SIDE / 2 - (places - centre) @ up * scale, 0, SIDE - 1).astype(int)
    return (places - centre) @ towards >= view["front"][y, x] - 0.01 * size


def measure(args, tool, scene, path, r, folder):
    rng = np.random.default_rng(11)
    surface = Surface(scene)
    suspects = []

    def suspect(kind, value, why, **more):
        suspects.append({"kind": kind, "value": r(value), "why": why, **more})

    extent = surface.high - surface.low
    result = {"model": str(path), "triangles": len(surface.faces), "parts": len(scene.parts), "pieces": int(surface.piece.max() + 1),
              "size": [r(v, 4) for v in extent], "degenerate_triangles": surface.degenerate}
    thin = float(extent.min() / max(extent.max(), 1e-12))
    result["thinnest_to_longest"] = r(thin)
    if thin < 0.02:
        suspect("flat", thin, "the whole model is a card: from the side there is nothing")
    if args.height:
        result["height_to_wanted"] = r(float(extent[1]) / args.height)
        if not 0.8 <= extent[1] / args.height <= 1.25:
            suspect("wrong-size", extent[1] / args.height, "the model is this many times the height you asked for (glTF units are metres, Y is up)")

    # Topology: open edges, and closed pieces whose surface faces inwards.
    w = surface.weld[surface.faces]
    side = np.sort(np.concatenate([w[:, [0, 1]], w[:, [1, 2]], w[:, [2, 0]]]), 1)
    _, back, uses = np.unique(side, axis=0, return_inverse=True, return_counts=True)
    open_edge = (uses[back.ravel()] == 1).reshape(3, -1).any(0)
    closed = np.ones(surface.piece.max() + 1, bool)
    closed[surface.piece[open_edge]] = False
    a, b, c = (surface.all[surface.faces[:, i]] - surface.low for i in range(3))
    volume = np.bincount(surface.piece, (a * np.cross(b, c)).sum(1) / 6)
    inverted = closed & (volume < -1e-9 * surface.size ** 3)
    result["open_edge_share"] = r(surface.share(open_edge))
    result["inside_out_pieces"] = int(inverted.sum())
    if inverted.any():
        suspect("inside-out", surface.share(inverted[surface.piece]), "closed pieces face inwards: they vanish or light wrongly in an engine")

    turned = turned_faces(w, surface.area)
    result["turned_share"] = r(surface.share(turned))
    if result["turned_share"] >= 0.002:
        sizes = np.bincount(surface.owner[turned], surface.area[turned], len(scene.parts))
        suspect("turned-faces", result["turned_share"], "these faces point the other way than the faces beside them: a one-sided material shows holes "
                "there, and normals baked or smoothed over the edge are wrong", parts=[scene.parts[i]["name"] for i in np.argsort(-sizes)[:4] if sizes[i]])

    # Texture on the surface.
    has = surface.textured & ~surface.flat_colour
    result["textured_share"] = r(surface.share(surface.textured))
    if has.any():
        smeared = surface.share(surface.streak, of=has)
        result["smeared_share"], result["stretched_share"] = r(smeared), r(surface.share(surface.stretched, of=has))
        if smeared >= 0.03:
            suspect("smeared", smeared, "texture detail is pulled into streaks over this share of the textured surface")
        projection = fit_projection(surface, rng)
        if projection:
            result["projection"] = {"share": r(projection["share"]), "kind": projection["kind"], "grazing": r(projection["grazing"]),
                                    "through": r(projection["through"]), "from": [r(v) for v in unit(projection["from"])]}
            spoiled = projection["share"] * (projection["grazing"] + projection["through"])
            if projection["share"] >= 0.4 and spoiled >= 0.15:
                suspect("projected-picture", spoiled, "one picture is projected over the model: this share of the textured surface is a side it "
                        "only grazes or a back it shines through to")
    paint = paint_smear(surface, rng)
    if paint:
        result["paint_smear"] = {"along_to_across": r(paint[0]), "axis": [r(v) for v in paint[1]], "side_share": r(paint[2])}
        if paint[0] < SMEARED_PAINT and not {"projected-picture", "smeared"} & {row["kind"] for row in suspects}:
            suspect("smeared-paint", paint[0], "on the sides the colour hardly changes along one axis: a picture pushed through the model and baked, "
                    "or an intended grain or stripe. Open the sides", axis=result["paint_smear"]["axis"])

    # Every side, drawn and measured.
    dots = scatter(surface, rng)
    centre, turn = (surface.low + surface.high) / 2, args.front
    size = 2 * max(np.abs((surface.all - centre) @ axis).max() for _, yaw, height in VIEWS for axis in camera(yaw + turn, height)[:2])
    views, drawn = [], {}
    for name, yaw, height in VIEWS:
        v = drawn[name] = draw(dots, centre, size, yaw + turn, height)
        solid = max(1, int(v["mask"].sum()))
        views.append({"view": name, "covers": r(solid / SIDE ** 2), "open": r(v["hole"].sum() / solid), "smeared": r(v["streak"].sum() / solid)})
    detail = {name: fine(v) for name, v in drawn.items()}
    for row in views:
        high, sure = detail[row["view"]]
        row["detail"] = r(np.abs(high[sure]).mean() if sure.any() else 0.0, 2)
    by_name = {row["view"]: row for row in views}
    for name, other in (("back", "front"), ("yaw270", "yaw90"), ("yaw225", "yaw45"), ("yaw315", "yaw135")):
        a, sure_a = detail[name]
        b, sure_b = detail[other]
        b, sure = b[:, ::-1], sure_a & sure_b[:, ::-1]
        if sure.sum() > 400 and a[sure].std() > 2 and b[sure].std() > 2:
            by_name[name]["mirrors_opposite"] = r(np.corrcoef(a[sure], b[sure])[0, 1])
    result["views"] = views
    worst = max(views, key=lambda row: row["open"])
    if worst["open"] >= 0.02:
        suspect("open", worst["open"], "here the camera sees the inside of a one-sided surface: an engine draws a hole", view=worst["view"])
    result["mirrored_back"] = by_name["back"].get("mirrors_opposite")
    if (result["mirrored_back"] or 0) >= 0.85:
        suspect("mirrored-back", result["mirrored_back"], "the back shows the front's detail mirrored; right for a symmetric object, wrong for a character or a prop with a face")
    front = by_name["front"]["detail"]
    ring = [by_name[n]["detail"] for n in ("yaw90", "back", "yaw270")]
    result["side_detail_to_front"] = r(min(ring) / front) if front >= 2 else None
    if front >= 2 and min(ring) < 0.2 * front:
        suspect("bare-side", min(ring) / front, "a side has almost none of the front's surface detail", view=("yaw90", "back", "yaw270")[int(np.argmin(ring))])

    view_names = [name for name, _, _ in VIEWS]
    for given in args.reference or []:
        seen_from, _, rest = given.partition("=")
        seen_from, source = (seen_from, rest) if rest and seen_from in view_names else ("front", given)
        picture, alpha = tool.read_image(source)
        sheet_row = {"picture": source, "view": seen_from}
        result.setdefault("references", []).append(sheet_row)
        copies = [pasted_share(tool.backed(picture, alpha)[0], p) for p in scene.pictures.values() if p is not None]
        sheet_row["pasted_share"] = r(max(copies, default=0.0))
        if max(copies, default=0) >= 0.4:
            suspect("reference-pasted", max(copies), "a texture carries this share of the reference picture as one copy: the likeness is the picture, not the model")
        want = subject_of(picture, alpha)
        if want is not None and want.any():
            goal = boxed(want)
            overlap = {}
            for name in {seen_from, *(n for n, _, h in VIEWS if h == 0)}:
                got = boxed(cv2.morphologyEx(drawn[name]["mask"].astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0)
                overlap[name] = float((goal & got).sum() / max(1, (goal | got).sum()))
            best = max(overlap, key=overlap.get)
            sheet_row.update(outline_overlap=r(overlap[seen_from]), best_view=best, best_overlap=r(overlap[best]))
            if overlap[best] > overlap[seen_from] + 0.1:
                suspect("other-view", overlap[best], "the picture's outline fits %s better than %s: the model is turned (see --front), or it does not match" % (best, seen_from), view=best)
            elif overlap[seen_from] < 0.7:
                suspect("outline", overlap[seen_from], "the outline does not match the picture from the side it shows", view=seen_from)
        else:
            sheet_row["outline_overlap"] = None
    if args.reference:
        shown = {row["view"] for row in result["references"]}
        result["views_without_reference"] = [n for n in view_names if n not in shown]

    # Parts through parts, at rest and in motion.
    marks, rest_pairs = np.zeros((0, 3)), None
    if args.no_crossings or len(surface.faces) > CROSSING_LIMIT:
        result["crossings"] = None
        scene.notes.append("crossings not measured" + ("" if args.no_crossings else ": more than %d triangles" % CROSSING_LIMIT))
    else:
        i, j, marks = crossings(surface.all, surface.faces, surface.weld)
        rest_pairs = i * len(surface.faces) + j
        own = surface.piece[i] == surface.piece[j]
        names, n = np.unique(np.sort(np.stack([surface.owner[i], surface.owner[j]], 1), 1), axis=0, return_counts=True) if len(i) else ([], [])
        top = sorted(zip(n, map(tuple, names)), reverse=True)[:5]
        result["crossings"] = {"triangle_share": r(len(np.unique(np.concatenate([i, j]))) / len(surface.faces)),
                               "within_one_piece": int(own.sum()), "between_pieces": int((~own).sum()),
                               "parts": [{"a": scene.parts[p]["name"], "b": scene.parts[q]["name"], "pairs": int(k)} for k, (p, q) in top]}
        folded = len(np.unique(np.concatenate([i[own], j[own]]))) / len(surface.faces)
        if folded >= 0.005:
            suspect("folds-through-itself", folded, "one connected surface passes through itself")
        allowed = [tuple(rule.lower().split(":", 1)) if ":" in rule else (rule.lower(), "*") for rule in args.allow or []]
        label = np.array([p["name"] for p in scene.parts], object)

        def meant(p, q):
            p, q = str(p).lower(), str(q).lower()
            return any((fnmatch.fnmatch(p, a) and fnmatch.fnmatch(q, b)) or (fnmatch.fnmatch(q, a) and fnmatch.fnmatch(p, b)) for a, b in allowed)
        pairs = {(p, q) for p, q in zip(surface.owner[i[~own]], surface.owner[j[~own]])}
        settled = {pair for pair in pairs if meant(label[pair[0]], label[pair[1]])}
        odd = ~own & np.array([(p, q) not in settled for p, q in zip(surface.owner[i], surface.owner[j])], bool)
        cut = len(np.unique(np.concatenate([i[odd], j[odd]]))) / len(surface.faces)
        if cut >= 0.005:
            both = np.sort(np.stack([surface.owner[i[odd]], surface.owner[j[odd]]], 1), 1)
            worst_pair, n = np.unique(both, axis=0, return_counts=True)
            p, q = worst_pair[np.argmax(n)]
            here = marks[odd][(both == (p, q)).all(1)]
            sight = {name: float(np.mean(in_sight(drawn[name], here, centre, size))) for name in view_names}
            suspect("parts-cross", cut, "separate pieces cut into each other: intended contact or clipping. Settle an intended one with --allow A:B",
                    parts=[label[p], label[q]], view=max(sight, key=sight.get))
    moments = poses_of(scene, surface, args.poses, rest_pairs)
    if moments:
        result["poses"] = [{k: r(v) if isinstance(v, float) else v for k, v in row.items()} for row in moments]
        bent = max(moments, key=lambda row: row["stretched_share"])
        if bent["stretched_share"] >= 0.01:
            suspect("warps-in-motion", bent["stretched_share"], "surface stretched past 1.8 times or crushed below 0.4 times its rest length", clip=bent["clip"], time=r(bent["time"]))
        crossed = max(moments, key=lambda row: row.get("new_crossing_share", 0))
        if crossed.get("new_crossing_share", 0) >= 0.005:
            suspect("clips-in-motion", crossed["new_crossing_share"], "parts pass through each other here and not at rest", clip=crossed["clip"],
                    time=r(crossed["time"]), parts=crossed.get("crossing_parts"))

    elif any(p["skin"] is not None for p in scene.parts):
        scene.notes.append("the model is rigged but was not tested in any pose" + ("" if args.poses else " (--poses 0)"))
    if moments and not scene.doc.get("animations"):
        scene.notes.append("no clips in the file: %d joints were turned %d degrees one at a time instead" % (len({row["clip"] for row in moments}), BEND))

    if args.compare:
        other = Surface(load(Path(args.compare), tool, folder))
        dots_b, rows = scatter(other, np.random.default_rng(11)), []
        for name, yaw, height in VIEWS:
            a, b = drawn[name], draw(dots_b, centre, size, yaw + turn, height)
            shared = a["mask"] & b["mask"]
            soft = [cv2.GaussianBlur(v["plain"], (0, 0), 2) for v in (a, b)]
            rows.append({"view": name, "outline_overlap": r(shared.sum() / max(1, (a["mask"] | b["mask"]).sum())),
                         "colour_difference": r(float(np.abs(soft[0] - soft[1])[shared].mean()) if shared.any() else 0.0, 1)})
        low = min(rows, key=lambda row: row["outline_overlap"])
        result["compared_with"] = {"model": str(args.compare), "triangles": len(other.faces), "worst_view": low["view"], "views": rows}
        if low["outline_overlap"] < 0.95:
            suspect("shape-changed", low["outline_overlap"], "the outline differs from the other model here", view=low["view"])

    result["suspects_total"], result["suspects"] = len(suspects), suspects
    result["view"] = sheet(args, tool, path, drawn, by_name, marks, centre, size)
    if scene.notes:
        result["notes"] = scene.notes
    result["note"] = ("suspects are measured candidates: open the sheet and settle each one. Zero suspects clears only what is measured here, "
                      "never likeness or taste. In the sheet magenta = hole, red outline = smeared, yellow = where surfaces cross in sight")
    return result


def sheet(args, tool, path, drawn, by_name, marks, centre, size):
    tiles = []
    scale = (SIDE - 24) / size
    for name, _, _ in VIEWS:
        v, row = drawn[name], by_name[name]
        shaded = np.clip(v["plain"] * v["light"][..., None], 0, 255).astype(np.uint8)
        gap = (cv2.morphologyEx(v["mask"].astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0) & ~v["mask"]
        spread = cv2.dilate(shaded, np.ones((3, 3), np.uint8))
        tile = np.full((SIDE, SIDE, 3), 58, np.uint8)
        tile[v["mask"]] = shaded[v["mask"]]
        tile[gap] = spread[gap]
        tile[v["hole"]] = (255, 0, 255)
        streak = cv2.morphologyEx(v["streak"].astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        lines, _ = cv2.findContours(streak, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(tile, [c for c in lines if cv2.contourArea(c) > 60], -1, (40, 40, 255), 1, cv2.LINE_AA)
        if len(marks):
            right, up, _ = v["axes"]
            shown = (marks - centre)[in_sight(v, marks, centre, size)]
            x = np.clip(SIDE / 2 + shown @ right * scale, 0, SIDE - 1).astype(int)
            y = np.clip(SIDE / 2 - shown @ up * scale, 0, SIDE - 1).astype(int)
            tile[y, x] = (0, 230, 255)
        tool.label(tile, name, 8, 18, 0.5)
        said = "".join("  %s %.0f%%" % (k, 100 * row[k]) for k in ("open", "smeared") if row[k] >= 0.01)
        if said:
            tool.label(tile, said.strip(), 8, SIDE - 10, 0.45, (120, 200, 255))
        tiles.append(cv2.copyMakeBorder(tile, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=(20, 20, 20)))
    canvas = np.vstack([np.hstack(tiles[k:k + 4]) for k in range(0, len(tiles), 4)])
    return tool.write_image(tool.out_path(args, path, "model"), tool.fit(canvas, args.edge))
