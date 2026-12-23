"""eyeproof against pictures and clips whose truth is known because this file draws them.

Every defect clip has a control: the same moving scene without the defect must stay
quiet, or a detector that always fires would pass.
"""
import contextlib
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
        sys.exit("eyeproof tests need numpy and OpenCV in CI: %s" % exc)
    print("SKIP eyeproof: %s (python -m pip install numpy opencv-python-headless)" % exc)
    sys.exit(0)

import eyeproof  # noqa: E402

eyeproof.load_libraries()

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
if os.environ.get("EYEPROOF_NEEDS_FFMPEG") and not HAVE_FFMPEG:
    sys.exit("this CI job installs FFmpeg for the video tests, and it is not on PATH")
W, H, FPS = 640, 360, 30


def run(*args, code=0):
    """The command in this process: starting Python and OpenCV 60 times was most of the clock. test_cli starts the real one."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        got = eyeproof.main([str(a) for a in args])
    assert got == code, "exit %s, wanted %s: %s" % (got, code, out.getvalue()[-800:])
    return json.loads(out.getvalue())


def save(path, img):
    cv2.imencode(".png", img)[1].tofile(str(path))
    return path


def backdrop(width=W * 2, seed=3):
    rng = np.random.default_rng(seed)
    noise = rng.integers(60, 190, (H // 12, width // 12, 3), np.uint8)
    return cv2.GaussianBlur(cv2.resize(noise, (width, H), interpolation=cv2.INTER_CUBIC), (0, 0), 3)


def sprite(frame, cx, cy):
    x, y = int(round(cx)) - 16, int(round(cy)) - 16
    cv2.rectangle(frame, (x, y), (x + 31, y + 31), (20, 20, 230), -1)
    cv2.rectangle(frame, (x + 5, y + 5), (x + 14, y + 14), (250, 250, 250), -1)
    cv2.circle(frame, (x + 22, y + 22), 5, (20, 220, 20), -1)
    return frame


def encode(path, frames):
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, H),
                             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", str(path)],
                            stdin=subprocess.PIPE)
    for frame in frames:
        proc.stdin.write(np.ascontiguousarray(frame).tobytes())
    proc.stdin.close()
    assert proc.wait() == 0
    return path


def scene(n=90):
    """A panning camera with a moving object: ordinary game footage with nothing wrong."""
    back = backdrop()
    return [sprite(back[:, 2 * i:2 * i + W].copy(), 80 + 4 * i, 180 + 60 * math.sin(i / 12)) for i in range(n)]


class Images(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory(prefix="eyeproof test é ")
        cls.root = Path(cls.dir.name)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_colour_difference_matches_the_published_ciede2000_table(self):
        # Sharma, Wu, Dalal 2005, table 1: the pairs that expose wrong hue handling.
        table = (((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425), ((50, -1.3802, -84.2814), (50, 0, -82.7485), 1.0),
                 ((50, 2.49, -0.001), (50, -2.49, 0.0011), 7.2195), ((50, 2.5, 0), (73, 25, -18), 27.1492),
                 ((50, 2.5, 0), (50, 0, -2.5), 4.3065), ((2.0776, 0.0795, -1.135), (0.9033, -0.0636, -0.5514), 0.9082))
        for a, b, want in table:
            got = float(eyeproof.delta_e(np.array([[a]], float), np.array([[b]], float))[0, 0])
            self.assertAlmostEqual(got, want, places=3)

    def test_compare_finds_the_small_change_and_ignores_none(self):
        a = backdrop(W)
        b = a.copy()
        b[100:112, 300:320] = (0, 0, 255)
        pa, pb = save(self.root / "a.png", a), save(self.root / "b.png", b)
        same = run("compare", pa, pa, "--expect", "identical==true", "--expect", "regions_total==0", "--expect", "ssim==1")
        self.assertTrue(same["ok"])
        diff = run("compare", pa, pb, "--out", self.root / "cmp.png", "--expect", "regions_total==1")
        x, y, w, h = diff["regions"][0]["box"]
        self.assertTrue(296 <= x <= 300 and 96 <= y <= 100 and 20 <= w <= 28 and 12 <= h <= 20, diff["regions"])
        failed = run("compare", pa, pb, "--expect", "identical==true", code=5)
        self.assertFalse(failed["ok"])

    def test_compare_measures_a_shift_and_can_undo_it(self):
        back = backdrop()
        pa, pb = save(self.root / "s1.png", back[:, 20:20 + W]), save(self.root / "s2.png", back[:, 13:13 + W])
        got = run("compare", pa, pb, "--align")
        self.assertAlmostEqual(got["shift"]["dx"], 7, delta=0.3)
        self.assertAlmostEqual(got["shift"]["dy"], 0, delta=0.3)
        self.assertLess(run("compare", pa, pb)["ssim"], got["ssim"])

    def test_measure_reads_gaps_alignment_and_contrast(self):
        img = np.full((200, 400, 3), 255, np.uint8)
        img[50:90, 40:100] = 0x77
        img[53:93, 131:191] = 0
        got = run("measure", save(self.root / "m.png", img), "--box", "40,50,60,40", "--box", "131,53,60,40",
                  "--box", "20,40,100,60", "--expect", "pairs.0.gap_x==31", "--expect", "pairs.0.top==3")
        self.assertTrue(got["ok"])
        # #777777 on white is the textbook pair that just misses the 4.5:1 text threshold.
        self.assertAlmostEqual(got["boxes"][2]["contrast_ratio"], 4.48, delta=0.02)

    def test_count_separates_items_and_flags_touching_ones(self):
        img = np.full((300, 500, 3), 230, np.uint8)
        for k in range(17):
            cv2.circle(img, (40 + (k % 9) * 50, 60 + (k // 9) * 90), 14, (40, 40, 200) if k < 12 else (200, 120, 40), -1, cv2.LINE_AA)
        path = save(self.root / "c.png", img)
        self.assertEqual(run("count", path)["count"], 17)
        self.assertEqual(run("count", path, "--colour", "#c82828")["count"], 12)
        cv2.rectangle(img, (40, 55), (90, 65), (40, 40, 200), -1)
        self.assertEqual(run("count", save(self.root / "c2.png", img))["possibly_merged"], 1)
        dots = np.full((200, 200, 3), 230, np.uint8)
        dots[20::40, 20::40] = 0
        got = run("count", save(self.root / "dots.png", dots))
        self.assertEqual((got["count"], got["ignored_smaller_than_min_area"]), (0, 25))

    def test_find_locates_a_scaled_part_and_rejects_an_absent_one(self):
        img = backdrop(W)
        part = np.zeros((48, 48, 3), np.uint8)
        sprite(part, 24, 24)
        big = cv2.resize(part, (72, 72), interpolation=cv2.INTER_CUBIC)
        clean = save(self.root / "f0.png", img)
        img[200:272, 400:472] = big
        got = run("find", save(self.root / "f.png", img), save(self.root / "p.png", part), "--expect", "found==true")
        x, y, w, _ = got["hits"][0]["box"]
        self.assertTrue(abs(x - 400) <= 3 and abs(y - 200) <= 3 and abs(w - 72) <= 4, got)
        self.assertFalse(run("find", clean, self.root / "p.png")["found"])

    def test_look_names_a_blank_capture_and_its_borders(self):
        self.assertTrue(run("look", save(self.root / "blank.png", np.full((90, 160, 3), 26, np.uint8)))["blank"])
        img = np.zeros((360, 640, 3), np.uint8)
        img[40:320] = backdrop(W)[40:320]
        got = run("look", save(self.root / "bars.png", img))
        self.assertFalse(got["blank"])
        self.assertEqual((got["flat_border"]["top"], got["flat_border"]["bottom"]), (40, 40))

    def test_measured_positions_have_known_answers(self):
        img = np.full((200, 400, 3), 255, np.uint8)
        img[50:90, 40:100] = (0, 0, 255)
        path = save(self.root / "k.png", img)
        got = run("measure", path, "--box", "40,50,60,40", "--box", "141,103,30,20", "--box", "20,40,100,60")
        want = {"gap_x": 41, "gap_y": 13, "left": 101, "right": 71, "top": 53, "bottom": 33, "centre_dx": 86, "centre_dy": 43, "overlap": False}
        self.assertEqual({k: got["pairs"][0][k] for k in want}, want)
        self.assertAlmostEqual(got["boxes"][2]["contrast_ratio"], 4.0, delta=0.02)
        self.assertEqual(run("measure", path, "--point", "40,150", "--point", "43,146")["distance_px"], 5)
        a = backdrop(W)
        b = a.copy()
        b[200:212, 300:320] = (0, 0, 255)
        got = run("compare", save(self.root / "k1.png", a), save(self.root / "k2.png", b), "--box", "250,150,200,150")
        x, y = got["regions"][0]["box"][:2]
        self.assertTrue(296 <= x <= 300 and 196 <= y <= 200, got["regions"])
        bars = backdrop(W)
        bars[:, :30] = bars[:, W - 50:] = 0
        border = run("look", save(self.root / "k3.png", bars))["flat_border"]
        self.assertEqual((border["left"], border["right"]), (30, 50))

    def test_identical_means_every_byte_of_colour_and_alpha(self):
        disc = np.zeros((100, 100, 4), np.uint8)
        clear = save(self.root / "clear.png", disc)
        cv2.circle(disc, (50, 50), 30, (0, 0, 0, 255), -1)
        icon = save(self.root / "icon.png", disc)
        got = run("compare", icon, clear)
        self.assertEqual((got["identical"], got["regions_total"], got["alpha_max_diff"]), (False, 1, 255))
        self.assertFalse(run("compare", icon, save(self.root / "flat.png", disc[:, :, :3]))["identical"])
        self.assertFalse(run("compare", icon, save(self.root / "twice.png", cv2.resize(disc, (200, 200), interpolation=cv2.INTER_NEAREST)))["identical"])
        self.assertTrue(run("compare", icon, icon, "--expect", "identical == True")["ok"])
        # A white part added on a clear area is a change, whichever colour lies underneath.
        white = disc.copy()
        cv2.circle(white, (85, 85), 12, (255, 255, 255, 255), -1)
        self.assertEqual(run("compare", icon, save(self.root / "white.png", white))["regions_total"], 1)
        self.assertEqual(run("count", icon, "--colour", "#000000")["items"][0]["box"], [20, 20, 61, 61])
        # A black drawing on transparency is a picture, not a blank one.
        self.assertFalse(run("look", icon)["blank"])
        self.assertEqual(run("measure", icon, "--box", "0,0,100,100")["boxes"][0]["contrast_ratio"], 21)

    def test_a_photo_with_a_rotation_tag(self):
        img = backdrop(400)[:200]
        tag = bytes.fromhex("ffe1002245786966000049492a0008000000010012010300010000000600000000000000")
        paths = []
        for name in ("ra.jpg", "rb.jpg"):
            data = cv2.imencode(".jpg", img)[1].tobytes()
            (self.root / name).write_bytes(data[:2] + tag + data[2:])
            paths.append(self.root / name)
            img = img.copy()
            img[10:40, 350:390] = 0
        self.assertEqual([run("look", paths[0])[k] for k in ("width", "height")], [200, 400])
        box = ",".join(map(str, run("compare", *paths)["regions"][0]["box"]))
        self.assertFalse(run("compare", *paths, "--box", box)["identical"])

    def test_two_views_never_share_a_file(self):
        path = save(self.root / "two.png", backdrop(W))
        views = [run("view", path, "--box", box)["view"] for box in ("0,0,40,40", "80,80,40,40", "0,0,40,40")]
        self.assertEqual((views[0] == views[1], views[0] == views[2]), (False, True))
        for view in set(views):
            Path(view).unlink()

    def test_view_ruler_shows_source_pixels(self):
        got = run("view", save(self.root / "v.png", backdrop(W)), "--box", "600,300,40,60", "--out", self.root / "v2.png")
        self.assertEqual(got["box"], [600, 300, 40, 60])
        self.assertLessEqual(max(cv2.imdecode(np.fromfile(got["view"], np.uint8), 1).shape), 1568)

    def test_errors_are_one_json_document_and_the_source_is_safe(self):
        path = save(self.root / "safe.png", backdrop(W))
        before = path.read_bytes()
        self.assertIn("fix", run("compare", path, path, "--out", path, code=2))
        self.assertEqual(path.read_bytes(), before)
        run("look", self.root / "none.png", code=3)
        run("look", code=2)
        self.assertIn("fields", run("look", path, "--expect", "nope==1", code=2)["fix"])
        self.assertEqual(run("look", path, "--expect", "blank<1", code=5)["ok"], False)
        run("compare", path, path, "--expect", "psnr_db >= 40", code=2)  # no value is not a failed claim
        (self.root / "empty.png").write_bytes(b"")
        self.assertIn("error", run("look", self.root / "empty.png", code=3))
        self.assertIn("error", run("view", path, "--out", self.root / "x.xyz", code=3))
        self.assertIn("error", run("measure", path, "--box", "inf,0,1,1", code=2))

    def test_cli_prints_one_json_line_and_returns_the_code(self):
        path = save(self.root / "cli.png", backdrop(W))
        for extra, code in (([], 0), (["--expect", "blank == true"], 5), (["--nope"], 2)):
            done = subprocess.run([sys.executable, str(TOOL), "look", str(path), *extra], capture_output=True, timeout=180)
            self.assertEqual((done.returncode, done.stderr), (code, b""))
            self.assertIsInstance(json.loads(done.stdout.decode("utf-8")), dict)

    def test_canary_grades_once(self):
        folder = self.root / "canary"
        run("canary", "new", folder)
        data = json.loads((folder / "canary.json").read_text())
        truth = {}
        for field, choices in (("word", eyeproof.WORDS), ("small", eyeproof.WORDS), ("count", range(40)), ("odd", range(9)), ("gap", ("LEFT", "RIGHT"))):
            truth[field] = next(c for c in choices if eyeproof.canary_hash(data["salt"], field, c) == data["hashes"][field])
        truth["count"] = truth["count"] + 1
        got = run("canary", "check", folder, *[v for k, value in truth.items() for v in ("--" + k, value)])
        self.assertTrue(got["sees_pixels"])
        self.assertEqual(got["score"], "4/5")
        self.assertIn("use count", " ".join(got["measure_instead_of_judging"]))
        run("canary", "check", folder, "--word", truth["word"], code=3)

    @unittest.skipUnless(os.name == "nt", "Windows OCR")
    def test_text_reads_ui_words_with_boxes(self):
        img = np.full((240, 700, 3), 30, np.uint8)
        cv2.putText(img, "Start Game", (60, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (240, 240, 240), 2, cv2.LINE_AA)
        path = save(self.root / "ui.png", img)
        done = subprocess.run([sys.executable, str(TOOL), "text", str(path), "--contains", "start game", "--contains", "Quit",
                               "--expect", "contains_all==true"], capture_output=True, timeout=180)
        got = json.loads(done.stdout.decode("utf-8"))
        if done.returncode == 4 and "no OCR language pack" in got["error"]:
            self.skipTest(got["error"])
        self.assertEqual((done.returncode, got["contains"]), (5, {"start game": True, "Quit": False}))
        self.assertTrue(abs(got["words"][0]["box"][0] - 60) < 12, got["words"])


@unittest.skipUnless(HAVE_FFMPEG, "FFmpeg is not on PATH")
class Clips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory(prefix="eyeproof clips ")
        cls.root = Path(cls.dir.name)
        cls.clean = scene()

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def video(self, name, frames, *extra, **kw):
        return run("video", encode(self.root / (name + ".mp4"), frames), "--out", self.root / (name + ".png"), *extra, **kw)

    def test_a_clean_clip_stays_quiet(self):
        got = self.video("clean", self.clean, "--expect", "events==0", "--expect", "flicker_found==false")
        self.assertEqual((got["frames"], got["fps_real"]), (90, 30.0))
        self.assertAlmostEqual(got["camera_px_per_frame"], 2, delta=0.4)

    def test_one_wrong_frame_is_found(self):
        frames = [f.copy() for f in self.clean]
        frames[41] = cv2.flip(frames[41], 1)
        got = self.video("odd", frames)
        self.assertEqual([(e["kind"], e["frame"]) for e in got["events"]], [("one-frame-glitch", 41)])
        self.assertTrue(Path(got["view"]).is_file())

    def test_hitch_and_freeze_are_told_apart(self):
        frames = self.clean[:30] + [self.clean[29]] * 2 + self.clean[30:60] + [self.clean[59]] * 25 + self.clean[60:]
        got = self.video("hitch", frames, "--expect", "repeated_frames==2", "--expect", "frozen==1")
        self.assertTrue(got["ok"], got["expectations"])
        self.assertAlmostEqual(got["frozen"][0][0], 61 / 30, delta=0.05)

    def test_z_fighting_area_is_boxed(self):
        frames = [f.copy() for f in self.clean]
        for i in range(20, 60):
            if i % 2:
                frames[i][240:300, 440:540] = (200, 200, 200)
            else:
                frames[i][240:300, 440:540] = (90, 90, 90)
        got = self.video("zfight", frames, "--expect", "flicker_found==true")
        x, y, w, h = got["flicker"]["box"]
        self.assertTrue(400 <= x <= 445 and 215 <= y <= 245 and x + w <= 585 and y + h <= 325, got["flicker"])

    @unittest.skipUnless(os.name == "nt", "launchers are how Chocolatey and Scoop put FFmpeg on a Windows PATH")
    def test_stopping_early_lets_go_of_the_clip_behind_a_launcher(self):
        launcher = self.root / "ffmpeg.cmd"
        launcher.write_text('@"%s" %%*\n' % shutil.which("ffmpeg"), encoding="ascii")
        clip = encode(self.root / "held.mp4", self.clean)
        with mock.patch.dict(os.environ, FFMPEG_EXE=str(launcher)):
            for _ in range(5):
                frames = eyeproof.Clip(clip).frames()
                next(frames)
                frames.close()
                clip.rename(clip.with_suffix(".moved"))  # Windows refuses while the real ffmpeg has the file open
                clip.with_suffix(".moved").rename(clip)

    def test_rates_and_black_time_have_known_answers(self):
        frames = [np.zeros_like(f) if 30 <= i < 45 else f for i, f in enumerate(self.clean)]
        self.assertEqual(self.video("black", frames)["black"], [[1.0, 1.467]])
        night = [np.zeros_like(f) for f in self.clean]
        for i, frame in enumerate(night):
            frame[20:40, 20 + i:220 + i] = (0, 0, 220)
        self.assertEqual(self.video("night", night)["black"], [])
        frames = [self.clean[0].copy() for _ in range(60)]
        for frame in frames[1::2]:
            frame[100:300, 200:500] = 255 - frame[100:300, 200:500]
        got = self.video("strobe", frames)
        self.assertAlmostEqual(got["flicker"]["flips_per_s"], 30, delta=1.5)
        self.assertEqual(got["one_frame_glitches"], 0)
        frames = [f.copy() for f in self.clean]
        for i in (41, 44):
            frames[i] = cv2.flip(frames[i], 1)
        self.assertEqual(self.video("two", frames)["one_frame_glitches"], 2)

    def test_a_game_at_half_the_recording_rate(self):
        """Every frame twice, as in a 30 fps game captured at 60: still a moving camera, no cuts, and blinking is seen."""
        got = self.video("doubled", [f for f in self.clean for _ in (0, 1)])
        self.assertAlmostEqual(got["unique_fps"], 15, delta=0.5)
        self.assertAlmostEqual(got["camera_px_per_frame"], 2, delta=0.4)
        self.assertEqual((got["cuts"], got["flicker_found"]), ([], False))
        for hold in (2, 5):
            frames = [f.copy() for f in self.clean]
            for i, frame in enumerate(frames):
                if i // hold % 2:
                    frame[200:320, 300:440] = 245
            box = self.video("blink%d" % hold, frames, "--expect", "flicker_found == true")["flicker"]["box"]
            self.assertTrue(260 <= box[0] <= 300 and 170 <= box[1] <= 200 and box[0] + box[2] <= 480 and box[1] + box[3] <= 350, box)

    def test_clean_footage_raises_no_alarm(self):
        """Things a game shows all day that repeat, stand still or move in steps."""
        y, x = np.mgrid[0:H, 0:W + 400]
        rows = y // 24
        bricks = np.where((y % 24 < 3) | ((x + rows % 2 * 16) % 32 < 3), 200, 90).astype(np.uint8)
        posts = np.where(x % 48 < 20, 210, 70).astype(np.uint8)
        walls = {"bricks": (bricks, 8), "fence": (posts, 6)}
        clips = {name: [cv2.merge([wall[:, i * step % 384:][:, :W]] * 3) for i in range(60)] for name, (wall, step) in walls.items()}
        back = backdrop(W)
        clips["propeller"] = []
        for i in range(60):
            frame = back.copy()
            for blade in range(3):
                angle = math.radians(15 * i + 120 * blade)
                tip = (int(320 + 120 * math.cos(angle)), int(180 + 120 * math.sin(angle)))
                cv2.line(frame, (320, 180), tip, (250, 250, 250), 18)
            clips["propeller"].append(frame)
        wide = backdrop(W + 760)
        clips["fast-pan"] = [wide[:, 12 * i:12 * i + W] for i in range(60)]
        for name, frames in clips.items():
            got = self.video("clean-" + name, frames)
            self.assertEqual((got["flicker_found"], got["cuts"], got["frozen"], got["one_frame_glitches"]), (False, [], [], 0), name)

    def test_a_shaking_camera_is_not_flicker_and_says_what_it_may_be(self):
        wide = backdrop(W + 760)
        at = [300 + int(round(15 * math.sin(i * 2 * math.pi / 7.3) + 8 * math.sin(i * 2 * math.pi / 4.1))) for i in range(90)]
        got = self.video("shake", [wide[:, x:x + W] for x in at])
        self.assertFalse(got["flicker_found"])
        for event in got["events"]:
            if event["kind"] == "one-frame-glitch":
                self.assertIn("camera shake", event["why"])

    def test_cuts_between_still_pictures(self):
        got = self.video("slides", [backdrop(W, seed) for seed in range(6) for _ in range(30)])
        self.assertEqual((got["cuts"], got["camera_px_per_frame"]), ([1.0, 2.0, 3.0, 4.0, 5.0], 0))

    def test_a_short_cut_scene_has_two_cuts(self):
        got = self.video("short", [backdrop(W, seed) for seed, count in ((1, 30), (2, 4), (3, 30)) for _ in range(count)])
        self.assertEqual(got["cuts"], [1.0, 1.133])

    def test_flicker_is_placed_where_and_when_it_happens(self):
        frames = [f.copy() for f in self.clean]
        for i in range(60, 72, 2):
            frames[i][60:120, 480:560] = 250
        got = self.video("glyph", frames)["flicker"]
        self.assertTrue(440 <= got["box"][0] and got["box"][0] + got["box"][2] <= 600 and got["box"][1] + got["box"][3] <= 160, got)
        event = [e for e in run("video", self.root / "glyph.mp4", "--no-view")["events"] if e["kind"] == "flicker"][0]
        self.assertAlmostEqual(event["t"], 2.0, delta=0.1)

    def test_a_glitch_in_a_fast_pan_is_seen(self):
        wide = backdrop(W + 760)
        frames = [wide[:, 12 * i:12 * i + W].copy() for i in range(60)]
        frames[30] = cv2.add(frames[30], (30, 30, 30, 0))
        self.assertEqual(self.video("flash-pan", frames)["one_frame_glitches"], 1)

    def test_dropped_frames_and_raw_streams_keep_their_clock(self):
        path = encode(self.root / "drops.mp4", self.clean)
        for name in ("drops.mkv", "drops.avi"):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-vf", "select=mod(n\\,7)", "-fps_mode", "vfr",
                            "-c:v", "libx264", str(self.root / name)], check=True)
            got = run("video", self.root / name, "--no-view")
            self.assertAlmostEqual(got["fps_real"], 25.8, delta=0.4, msg=name)
            self.assertNotIn("decode_problems", got)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-c", "copy", "-f", "h264", str(self.root / "raw.h264")], check=True)
        self.assertAlmostEqual(run("video", self.root / "raw.h264", "--no-view")["fps_real"], 30, delta=0.1)
        run("frames", path, "--around", "3.0")  # the last frame is on screen until the end

    def test_a_slow_camera_is_not_a_freeze(self):
        ramp = np.repeat(np.linspace(70, 180, W + 120, dtype=np.float32)[None, :, None], H, 0).repeat(3, 2)
        sky = (ramp + 12 * np.sin(np.arange(H) / 40)[:, None, None]).astype(np.uint8)
        got = self.video("sky", [sky[:, i:i + W] for i in range(120)])
        self.assertEqual(got["frozen"], [])

    def test_a_trimmed_or_streamed_clip_keeps_its_real_times(self):
        frames = [f.copy() for f in self.clean]
        frames[70] = cv2.flip(frames[70], 1)
        path = encode(self.root / "whole.mp4", frames)
        for name, before in (("cut.mp4", ["-ss", "1"]), ("whole.ts", []), ("whole.avi", [])):
            subprocess.run(["ffmpeg", "-v", "error", "-y", *before, "-i", str(path), "-c", "copy", str(self.root / name)], check=True)
        got = run("video", self.root / "cut.mp4", "--no-view")
        self.assertEqual([(e["kind"], e["t"]) for e in got["events"]], [("one-frame-glitch", 1.333)])
        self.assertEqual((got["frames"], got["motion_timeline"][0][0]), (60, 0))
        for name in ("whole.mp4", "whole.ts", "whole.avi"):
            got = run("video", self.root / name, "--start", "2", "--end", "2.8", "--no-view")
            self.assertEqual([e["t"] for e in got["events"]], [2.333], name)
        run("frames", path, "--around", "99", code=2)
        data = bytearray((self.root / "whole.ts").read_bytes())
        data[len(data) // 2:len(data) // 2 + 20000] = bytes(20000)
        (self.root / "hurt.ts").write_bytes(data)
        self.assertIn("decode_problems", run("video", self.root / "hurt.ts", "--no-view"))

    def test_pop_in_and_cut(self):
        still = backdrop()[:, :W]
        frames = [sprite(still.copy(), 60 + 3 * i, 60) for i in range(60)]
        for f in frames[30:]:
            f[200:280, 400:520] = (240, 240, 240)
        got = self.video("pop", frames)
        self.assertEqual((got["pops"], got["events"][0]["frame"]), (1, 30))
        other = cv2.bitwise_not(cv2.flip(backdrop()[:, :W], 0))
        got = self.video("cut", self.clean[:40] + [sprite(other.copy(), 100 + 3 * i, 100) for i in range(40)])
        self.assertEqual(got["event_counts"], {"cut": 1})
        # A fast camera turn is not a cut.
        wide = backdrop(W * 4)
        whip = [wide[:, x:x + W] for x in list(range(0, 40, 2)) + list(range(40, 1240, 200)) + list(range(1240, 1280, 2))]
        self.assertEqual(self.video("whip", whip)["cuts"], [])

    def test_track_recovers_gravity_and_catches_a_teleport(self):
        back = backdrop()[:, :W]
        fall = [sprite(back.copy(), 80 + 200 * t, 60 + 0.5 * 500 * t * t) for t in (i / FPS for i in range(30))]
        got = run("track", encode(self.root / "fall.mp4", fall), "--box", "64,44,32,32", "--out", self.root / "fall.png",
                  "--expect", "jumps_total==0", "--expect", "lost_frames==0", "--expect", "fit.y.curve_r2>=0.999")
        self.assertTrue(got["ok"], got["expectations"])
        self.assertAlmostEqual(got["fit"]["y"]["accel_px_s2"], 500, delta=12)
        self.assertAlmostEqual(got["fit"]["x"]["speed_px_s"], 200, delta=4)
        warp = [sprite(back.copy(), 80 + 3 * i + (150 if i >= 20 else 0), 100) for i in range(40)]
        got = run("track", encode(self.root / "warp.mp4", warp), "--box", "64,84,32,32")
        self.assertEqual([j["frame"] for j in got["jumps"]], [20])
        # A small snap of something standing still is a jump; setting off at speed is not.
        for name, move, jumps in (("snap", lambda i: 20 if i >= 20 else 0, [20]), ("run", lambda i: 10 * max(0, i - 15), []),
                                  ("steps", lambda i: 8 * (i // 5), [])):  # drawn at a fifth of the recording rate
            clip = encode(self.root / (name + ".mp4"), [sprite(back.copy(), 80 + move(i), 100) for i in range(40)])
            self.assertEqual([j["frame"] for j in run("track", clip, "--box", "64,84,32,32")["jumps"]], jumps, name)

    def test_camera_removal_separates_a_fixed_prop_from_a_sliding_one(self):
        back = backdrop()
        fixed = [sprite(back.copy(), 400, 200)[:, 3 * i:3 * i + W] for i in range(50)]
        slide = [sprite(back.copy(), 400 + i, 200)[:, 3 * i:3 * i + W] for i in range(50)]
        box = ["--box", "384,184,32,32", "--camera"]
        got = run("track", encode(self.root / "fixed.mp4", fixed), *box)
        self.assertLess(got["range_px"][0], 2.5)
        got = run("track", encode(self.root / "slide.mp4", slide), *box)
        self.assertAlmostEqual(got["net_px"][0], 49, delta=3)

    def test_frames_sheet_uses_the_asked_moment(self):
        path = encode(self.root / "sheet.mp4", self.clean)
        got = run("frames", path, "--around", "1.5", "--count", "6", "--out", self.root / "sheet.png")
        self.assertEqual([i for i, _ in got["frames"]], list(range(42, 48)))
        self.assertTrue(got["consecutive"])
        whole = run("video", path, "--start", "1", "--end", "2", "--no-view")
        self.assertEqual(whole["frames"], 30)
        # Frame numbers count from the start of the file in every command, whatever --start says.
        late = run("frames", path, "--start", "1", "--at", "1.5", "--out", self.root / "late.png")
        self.assertEqual(late["frames"][0][0], 45)
        # The sheet must show frame 45 itself, not a neighbour: read its picture back.
        solo = run("frames", path, "--at", "1.5", "--edge", str(W), "--out", self.root / "solo.png")
        shown = cv2.imdecode(np.fromfile(solo["view"], np.uint8), 1)[40:]
        errors = [float(cv2.absdiff(shown, self.clean[k][40:]).mean()) for k in range(43, 48)]
        self.assertEqual(int(np.argmin(errors)), 2, errors)


if __name__ == "__main__":
    unittest.main(verbosity=1)
