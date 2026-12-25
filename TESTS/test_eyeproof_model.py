"""eyeproof model against 3D files whose defects this file builds.

Every defect has a control: the same shape made properly must stay quiet, or a
check that always fires would pass.
"""
import contextlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "_CANONICAL-SKILLS" / "visual-verification" / "scripts" / "eyeproof.py"
sys.path.insert(0, str(TOOL.parent))
sys.dont_write_bytecode = True

try:
    import cv2
    import numpy as np
except ImportError as exc:
    if shutil.which("uv") and not os.environ.get("EYEPROOF_UV"):
        cmd = ["uv", "run", "--no-project", "--quiet", "--with", "numpy", "--with", "opencv-python-headless", "python"]
        sys.exit(subprocess.call(cmd + [os.path.abspath(__file__)] + sys.argv[1:], env=dict(os.environ, EYEPROOF_UV="1")))
    if os.environ.get("CI"):
        sys.exit("eyeproof model tests need numpy and OpenCV in CI: %s" % exc)
    print("SKIP eyeproof model: %s (python -m pip install numpy opencv-python-headless)" % exc)
    sys.exit(0)

import eyeproof  # noqa: E402

eyeproof.load_libraries()


def run(*args, code=0):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        got = eyeproof.main(["model"] + [str(a) for a in args])
    assert got == code, "exit %s, wanted %s: %s" % (got, code, out.getvalue()[-800:])
    return json.loads(out.getvalue())


def kinds(result):
    return {row["kind"] for row in result["suspects"]}


def picture(seed=5, size=512):
    """A busy picture on an even backdrop: something a texture can be a copy of."""
    rng = np.random.default_rng(seed)
    img = np.full((size, size, 3), 245, np.uint8)
    cv2.circle(img, (size // 2, size // 2), int(size * 0.495), (90, 140, 200), -1)
    for _ in range(420):
        a, radius = rng.random() * 6.283, rng.random() ** 0.5 * size * 0.48
        at = (int(size / 2 + radius * np.cos(a)), int(size / 2 + radius * np.sin(a)))
        cv2.circle(img, at, int(rng.integers(4, 16)), tuple(int(v) for v in rng.integers(0, 255, 3)), -1, cv2.LINE_AA)
    return img


def noise(seed=9, size=512):
    rng = np.random.default_rng(seed)
    return cv2.resize(rng.integers(30, 225, (size // 8, size // 8, 3), np.uint8), (size, size), interpolation=cv2.INTER_NEAREST)


class Glb:
    """The smallest GLB writer these cases need."""

    def __init__(self):
        self.doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [], "accessors": [],
                    "bufferViews": [], "buffers": [], "materials": [], "textures": [], "images": []}
        self.data = b""

    def put(self, raw):
        self.data += b"\0" * (-len(self.data) % 4)
        self.doc["bufferViews"].append({"buffer": 0, "byteOffset": len(self.data), "byteLength": len(raw)})
        self.data += raw
        return len(self.doc["bufferViews"]) - 1

    def array(self, values, kind):
        values = np.asarray(values)
        code, dtype = {"INDEX": (5125, np.uint32), "JOINTS": (5123, np.uint16)}.get(kind, (5126, np.float32))
        name = {"FLOAT": "SCALAR", "INDEX": "SCALAR", "JOINTS": "VEC4"}.get(kind, kind)
        self.doc["accessors"].append({"bufferView": self.put(values.astype(dtype).tobytes()), "componentType": code,
                                      "count": len(values) if name != "SCALAR" else values.size, "type": name})
        return len(self.doc["accessors"]) - 1

    def mesh(self, name, points, faces, uv=None, image=None, both=False, extra=None, node=None):
        at = {"POSITION": self.array(points, "VEC3"), **(extra or {})}
        material = {"doubleSided": both, "pbrMetallicRoughness": {"baseColorFactor": [0.8, 0.7, 0.6, 1]}}
        if uv is not None:
            at["TEXCOORD_0"] = self.array(uv, "VEC2")
            self.doc["images"].append({"mimeType": "image/png", "bufferView": self.put(cv2.imencode(".png", image)[1].tobytes())})
            self.doc["textures"].append({"source": len(self.doc["images"]) - 1})
            material["pbrMetallicRoughness"] = {"baseColorTexture": {"index": len(self.doc["textures"]) - 1}}
        self.doc["materials"].append(material)
        self.doc["meshes"].append({"name": name, "primitives": [{"attributes": at, "indices": self.array(np.asarray(faces).ravel(), "INDEX"),
                                                                "material": len(self.doc["materials"]) - 1}]})
        self.doc["nodes"].append({"name": name, "mesh": len(self.doc["meshes"]) - 1, **(node or {})})
        self.doc["scenes"][0]["nodes"].append(len(self.doc["nodes"]) - 1)
        return len(self.doc["nodes"]) - 1

    def clip(self, name, node, path, values, kind):
        self.doc.setdefault("animations", []).append({"name": name, "channels": [{"sampler": 0, "target": {"node": node, "path": path}}],
                                                      "samplers": [{"input": self.array([0.0, 1.0], "FLOAT"), "output": self.array(values, kind)}]})

    def save(self, path):
        doc = {k: v for k, v in self.doc.items() if v or k == "scene"}
        doc["buffers"] = [{"byteLength": len(self.data)}]
        text = json.dumps(doc).encode()
        text += b" " * (-len(text) % 4)
        body = self.data + b"\0" * (-len(self.data) % 4)
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + 8 + len(body)) + struct.pack("<I4s", len(text), b"JSON")
                         + text + struct.pack("<I4s", len(body), b"BIN\0") + body)
        return path


SIDES = (((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (-1, 0, 0), (0, 1, 0)), ((1, 0, 0), (0, 0, -1), (0, 1, 0)),
         ((-1, 0, 0), (0, 0, 1), (0, 1, 0)), ((0, 1, 0), (1, 0, 0), (0, 0, -1)), ((0, -1, 0), (1, 0, 0), (0, 0, 1)))


def box(n=12, size=(1.0, 1.0, 1.0)):
    """A box of six n x n grids: points, faces, and an unwrap with one island per side."""
    points, faces, uv = [], [], []
    g = np.linspace(0, 1, n + 1)
    s, t = (v.ravel() for v in np.meshgrid(g, g))
    for k, (normal, along, upward) in enumerate(SIDES):
        points.append((np.array(normal) / 2 + np.outer(s - 0.5, along) + np.outer(t - 0.5, upward)) * size)
        uv.append(np.stack([(k % 3 + 0.03 + 0.94 * s) / 3, (k // 3 + 0.03 + 0.94 * (1 - t)) / 2], 1))
        a = (np.arange(n)[:, None] * (n + 1) + np.arange(n)).ravel() + k * (n + 1) ** 2
        faces.append(np.concatenate([np.stack([a, a + 1, a + n + 2], 1), np.stack([a, a + n + 2, a + n + 1], 1)]))
    return np.concatenate(points), np.concatenate(faces), np.concatenate(uv)


def ball(points):
    """The same grid blown up to a sphere: rounded sides, and still a proper unwrap."""
    return points / np.linalg.norm(points, axis=1, keepdims=True) / 2


def bake(paint, tile=256, round_it=True):
    """The atlas of box(): every texel painted by what sits at that place on the model."""
    atlas = np.zeros((2 * tile, 3 * tile, 3), np.uint8)
    u, v = (g.ravel() for g in np.meshgrid((np.arange(tile) + 0.5) / tile, (np.arange(tile) + 0.5) / tile))
    s, t = ((u - 0.03) / 0.94).clip(0, 1), 1 - ((v - 0.03) / 0.94).clip(0, 1)
    for k, (normal, along, upward) in enumerate(SIDES):
        q = np.array(normal) / 2 + np.outer(s - 0.5, along) + np.outer(t - 0.5, upward)
        atlas[k // 3 * tile:(k // 3 + 1) * tile, k % 3 * tile:(k % 3 + 1) * tile] = paint(ball(q) if round_it else q).reshape(tile, tile, 3)
    return atlas


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory(prefix="eyeproof model é ")
        cls.root = Path(cls.dir.name)
        cls.points, cls.faces, cls.uv = box()
        cls.art = picture()
        cls.reference = cls.root / "reference.png"
        cv2.imencode(".png", cls.art)[1].tofile(str(cls.reference))

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def model(self, name, points, faces, uv=None, image=None, **more):
        glb = Glb()
        glb.mesh(name, points, faces, uv, image, **more)
        return glb.save(self.root / (name + ".glb"))

    def test_an_unwrapped_model_is_quiet_and_the_sheet_shows_twelve_sides(self):
        path = self.model("good", ball(self.points), self.faces, self.uv, noise())
        got = run(path, "--reference", self.reference, "--expect", "suspects_total == 0")
        self.assertEqual(got["suspects"], [])
        self.assertLess(got["projection"]["share"], 0.4)
        self.assertLess(got["references"][0]["pasted_share"], 0.2)
        self.assertGreater(got["references"][0]["outline_overlap"], 0.95)
        self.assertEqual(len(got["views"]), 12)
        # One picture is evidence for one side; the other eleven are named as unseen.
        self.assertEqual(len(got["views_without_reference"]), 11)
        sheet = cv2.imdecode(np.fromfile(got["view"], np.uint8), 1)
        self.assertAlmostEqual(sheet.shape[1] / sheet.shape[0], 4 / 3, places=2)

    def test_a_picture_laid_flat_over_a_model_is_named(self):
        p = ball(self.points)
        flat = np.stack([p[:, 0] + 0.5, 0.5 - p[:, 1]], 1)
        got = run(self.model("flat-laid", p, self.faces, flat, self.art), "--reference", self.reference)
        self.assertLessEqual({"projected-picture", "smeared", "mirrored-back", "reference-pasted"}, kinds(got))
        self.assertGreater(got["projection"]["share"], 0.98)
        self.assertEqual([abs(round(v)) for v in got["projection"]["from"]], [0, 0, 1])
        views = {v["view"]: v for v in got["views"]}
        self.assertGreater(views["yaw90"]["smeared"], 0.3)
        self.assertLess(views["front"]["smeared"], 0.1)
        # The front alone looks right: that is the whole trap.
        self.assertGreater(got["references"][0]["outline_overlap"], 0.95)

    def test_a_projection_baked_into_a_clean_unwrap_is_still_named(self):
        """The UVs are proper here, so only the paint can tell."""
        p, back = ball(self.points), picture(6)

        def two_pictures(q):
            x = ((q[:, 0] + 0.5) * 511).astype(int).clip(0, 511)
            y = ((0.5 - q[:, 1]) * 511).astype(int).clip(0, 511)
            return np.where(q[:, 2:] > 0, self.art[y, x], back[y, x])

        def solid_paint(q):
            blobs = np.random.default_rng(3).random((160, 3)) - 0.5
            colours = np.random.default_rng(4).integers(0, 255, (160, 3))
            return colours[((q[:, None] - blobs[None]) ** 2).sum(2).argmin(1)]
        baked = run(self.model("baked", p, self.faces, self.uv, bake(two_pictures)))
        self.assertIn("smeared-paint", kinds(baked))
        self.assertEqual([abs(round(v)) for v in baked["paint_smear"]["axis"]], [0, 0, 1])
        honest = run(self.model("honest", p, self.faces, self.uv, bake(solid_paint)))
        self.assertEqual(honest["suspects"], [])
        self.assertGreater(honest["paint_smear"]["along_to_across"], 0.5)

    def test_grain_along_a_plank_is_not_smeared_paint(self):
        points, faces, uv = box(12, (0.3, 3.0, 0.3))
        table = np.random.default_rng(8).integers(40, 220, (32, 32, 3))

        def grain(q):
            return table[((q[:, 0] + 0.5) * 31).astype(int), ((q[:, 2] + 0.5) * 31).astype(int)]
        self.assertNotIn("smeared-paint", kinds(run(self.model("plank", points, faces, uv, bake(grain, round_it=False)))))

    def test_stretched_texture_is_found_at_any_resolution(self):
        uv = self.uv.copy()
        side = slice(0, 169)
        uv[side, 0] = uv[side, 0].min() + (uv[side, 0] - uv[side, 0].min()) * 0.12
        for size in (512, 2048):
            art = cv2.resize(cv2.GaussianBlur(noise(), (0, 0), 3), (size, size), interpolation=cv2.INTER_CUBIC)
            got = run(self.model("stretch%d" % size, self.points, self.faces, uv, art))
            self.assertAlmostEqual(got["smeared_share"], 1 / 6, delta=0.04, msg=str(size))

    def test_a_picture_projected_from_a_camera_is_named(self):
        p = ball(self.points)
        depth = 1.6 - p[:, 2]
        seen = np.stack([0.5 + 1.5 * p[:, 0] / depth, 0.5 - 1.5 * p[:, 1] / depth], 1)
        got = run(self.model("camera", p, self.faces, seen, self.art))
        self.assertIn("projected-picture", kinds(got))
        self.assertEqual(got["projection"]["kind"], "camera")

    def test_a_poster_and_a_palette_are_not_projection_defects(self):
        # One flat side with a picture on it is what a poster is.
        points, faces, _ = box(4, (1.0, 1.0, 0.05))
        front = np.stack([points[:, 0] + 0.5, 0.5 - points[:, 1]], 1)[:25]
        got = run(self.model("poster", points[:25], faces[:32], front, self.art, both=True))
        self.assertNotIn("projected-picture", kinds(got))
        self.assertIn("flat", kinds(got))
        # Every side on one palette colour: no detail, so nothing can smear.
        cell = np.repeat(((np.arange(len(self.points)) // 169) / 6 + 0.08)[:, None], 2, 1)
        got = run(self.model("palette", self.points, self.faces, cell, noise(size=64)))
        self.assertEqual(kinds(got) & {"smeared", "projected-picture"}, set())

    def test_holes_and_inside_out_pieces(self):
        p = ball(self.points)
        front = self.faces[p[self.faces].mean(1)[:, 2] > -0.05]
        got = run(self.model("shell", p, front))
        self.assertIn("open", kinds(got))
        views = {v["view"]: v for v in got["views"]}
        self.assertLess(views["front"]["open"], 0.01)
        self.assertGreater(views["back"]["open"], 0.5)
        self.assertNotIn("open", kinds(run(self.model("curtain", p, front, both=True))))
        self.assertIn("inside-out", kinds(run(self.model("inverted", self.points, self.faces[:, ::-1]))))
        self.assertEqual(run(self.model("solid", self.points, self.faces))["suspects_total"], 0)

    def test_faces_turned_against_their_neighbours(self):
        """A box whose walls are wound the other way than its lids: every side is there, and half of them face inwards."""
        middle = self.points[self.faces].mean(1)
        lid = np.abs(middle[:, 1]) > np.abs(middle[:, [0, 2]]).max(1)
        got = run(self.model("walls", self.points, np.where(lid[:, None], self.faces, self.faces[:, ::-1])))
        row = next(row for row in got["suspects"] if row["kind"] == "turned-faces")
        self.assertAlmostEqual(row["value"], got["turned_share"])
        self.assertAlmostEqual(row["value"], 1 / 3, delta=0.03)     # the smaller side: the two lids
        self.assertEqual(row["parts"], ["walls"])
        # Controls: sound, turned as a whole, a leaf with a front and a back, an open sheet, a strip with one side only.
        self.assertEqual(run(self.model("sound", self.points, self.faces))["turned_share"], 0)
        self.assertEqual(run(self.model("mirrored", self.points, self.faces, node={"scale": [-1, 1, 1]}))["suspects"], [])
        whole = run(self.model("whole", self.points, self.faces[:, ::-1]))
        self.assertEqual((whole["turned_share"], "inside-out" in kinds(whole)), (0, True))
        front = np.array([[0, 1, 2], [0, 2, 3]])
        leaf = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0.2], [0, 1, 0]], float)
        self.assertEqual(run(self.model("leaf", leaf, np.concatenate([front, front[:, ::-1]])))["turned_share"], 0)
        turn = np.linspace(0, 2 * np.pi, 41)[:-1]
        half = np.stack([np.cos(turn / 2) * np.cos(turn), np.sin(turn / 2), np.cos(turn / 2) * np.sin(turn)], 1) * 0.3
        ring = np.stack([np.cos(turn), 0 * turn, np.sin(turn)], 1)
        strip = np.concatenate([ring + half, ring - half])
        at, nxt = np.arange(40), np.append(np.arange(1, 40), 40)
        far, far_next = at + 40, np.append(np.arange(41, 80), 0)
        faces = np.concatenate([np.stack([at, nxt, far], 1), np.stack([nxt, far_next, far], 1)])
        self.assertEqual(run(self.model("moebius", strip, faces))["turned_share"], 0)

    def test_the_outline_is_compared_with_the_side_the_picture_shows(self):
        p = ball(self.points) * (1.0, 2.0, 0.5)
        path = self.model("slab", p, self.faces)
        for name, wide in (("front.png", 128), ("side.png", 64)):
            img = np.full((300, 300, 3), 255, np.uint8)
            cv2.ellipse(img, (150, 150), (wide // 2, 128), 0, 0, 360, (40, 40, 40), -1)
            cv2.imencode(".png", img)[1].tofile(str(self.root / name))
        front, side = self.root / "front.png", self.root / "side.png"
        both = run(path, "--reference", front, "--reference", "yaw90=%s" % side)
        self.assertEqual(both["suspects_total"], 0)
        self.assertEqual([row["view"] for row in both["references"]], ["front", "yaw90"])
        turned = run(path, "--reference", side)
        self.assertEqual(turned["suspects"][0]["kind"], "other-view")
        self.assertIn(turned["suspects"][0]["view"], ("yaw90", "yaw270"))
        self.assertIn("outline", kinds(run(self.model("wide", p * (3, 0.6, 6), self.faces), "--reference", side)))

    def test_size_and_another_version(self):
        path = self.model("metre", self.points, self.faces)
        self.assertEqual(run(path, "--height", "1.1")["suspects_total"], 0)
        self.assertIn("wrong-size", kinds(run(path, "--height", "1.8")))
        coarse, faces, _ = box(4)
        self.assertEqual(run(self.model("lod", coarse, faces), "--compare", path)["suspects_total"], 0)
        broken = coarse.copy()
        broken[:, 0] = np.where(coarse[:, 1] > 0.2, coarse[:, 0] * 0.5, coarse[:, 0])
        self.assertIn("shape-changed", kinds(run(self.model("lod-broken", broken, faces), "--compare", path)))

    def test_parts_cutting_into_each_other_at_rest_are_named_until_settled(self):
        def pair(name, gap):
            glb = Glb()
            glb.mesh("Body", self.points, self.faces)
            glb.mesh("Belt", self.points * 0.7 + (gap, 0.013, 0.017), self.faces)
            return glb.save(self.root / (name + ".glb"))
        cut = pair("cut", 0.617)
        hit = next(row for row in run(cut)["suspects"] if row["kind"] == "parts-cross")
        self.assertEqual(sorted(hit["parts"]), ["Belt", "Body"])
        self.assertEqual(run(cut, "--allow", "belt:b*")["suspects_total"], 0)
        self.assertEqual(run(pair("apart", 0.95))["suspects_total"], 0)

    def moving(self, name, distance):
        glb = Glb()
        glb.mesh("wall", self.points, self.faces)
        arm = glb.mesh("arm", self.points * 0.3, self.faces, node={"translation": [1.0, 0.02, 0.03]})
        glb.clip("swing", arm, "translation", [[1.0, 0.02, 0.03], [1.0 - distance, 0.02, 0.03]], "VEC3")
        return run(glb.save(self.root / (name + ".glb")))

    def test_a_part_that_moves_into_another_is_found_with_time_and_names(self):
        got = self.moving("clips", 0.617)
        hit = next(row for row in got["suspects"] if row["kind"] == "clips-in-motion")
        self.assertEqual((hit["clip"], sorted(hit["parts"])), ("swing", ["arm", "wall"]))
        self.assertEqual(got["crossings"]["triangle_share"], 0)
        self.assertEqual(self.moving("clear", 0.2)["suspects_total"], 0)

    def test_clips_beyond_the_limit_are_named(self):
        glb = Glb()
        arm = glb.mesh("arm", self.points, self.faces)
        for n in range(3):
            glb.clip("clip%d" % n, arm, "translation", [[0, 0, 0], [0.1, 0, 0]], "VEC3")
        path = glb.save(self.root / "three.glb")
        self.assertIn("only the first 2 of 3 clips were tested: --poses 6 tests every clip", run(path, "--poses", "4")["notes"])
        self.assertNotIn("only the first", str(run(path, "--poses", "6")))

    def bent(self, name, angle, soft, stray=False):
        """A two-bone limb, bent by its clip, or left without a clip when the angle is None. Stray = some points follow the wrong bone."""
        points, faces, _ = box(16, (0.3, 2.0, 0.3))
        glb = Glb()
        upper = np.clip((points[:, 1] + soft) / (2 * soft), 0, 1)
        joints = np.zeros((len(points), 4))
        joints[:, 1] = 1
        if stray:
            upper[(points[:, 1] > 0.7) & (points[:, 0] > 0.1)] = 0
        weights = np.stack([1 - upper, upper, 0 * upper, 0 * upper], 1)
        glb.doc["nodes"] += [{"name": "root", "children": [1]}, {"name": "elbow"}]
        glb.doc["scenes"][0]["nodes"].append(0)
        glb.doc["skins"] = [{"joints": [0, 1], "inverseBindMatrices": glb.array(np.tile(np.eye(4).ravel(), (2, 1)), "MAT4")}]
        glb.mesh("limb", points, faces, extra={"JOINTS_0": glb.array(joints, "JOINTS"), "WEIGHTS_0": glb.array(weights, "VEC4")}, node={"skin": 0})
        if angle is not None:
            half = np.radians(angle) / 2
            glb.clip("bend", 1, "rotation", [[0, 0, 0, 1], [0, 0, np.sin(half), np.cos(half)]], "VEC4")
        return run(glb.save(self.root / (name + ".glb")))

    def test_skin_that_tears_in_a_pose_is_found_and_a_soft_bend_is_not(self):
        self.assertIn("warps-in-motion", kinds(self.bent("torn", 150, 0.02)))
        self.assertNotIn("warps-in-motion", kinds(self.bent("soft", 25, 0.5)))

    def test_a_rig_without_clips_is_bent_at_its_joints(self):
        torn = self.bent("torn-rig", None, 0.6, stray=True)
        hit = next(row for row in torn["suspects"] if row["kind"] == "warps-in-motion")
        self.assertEqual(hit["clip"], "bend elbow")
        self.assertIn("no clips in the file", " ".join(torn["notes"]))
        self.assertNotIn("warps-in-motion", kinds(self.bent("soft-rig", None, 0.6)))

    def test_bad_input_says_what_to_do(self):
        self.assertIn("error", run(self.root / "gone.glb", code=3))
        note = self.root / "note.txt"
        note.write_text("x")
        self.assertIn(".glb", run(note, code=2)["fix"])
        run(self.model("again", self.points, self.faces), "--expect", "suspects_total > 5", code=5)


if __name__ == "__main__":
    unittest.main(verbosity=1)
