"""Nilai teknik setiap gambar: susunan (framing), fokus, cahaya dan latar.

Yang dinilai ialah cara gambar diambil, bukan rupa orang di dalamnya. Kedudukan wajah
hanya digunakan untuk mengetahui di mana subjek berada; identiti tidak dikenal pasti.
Peraturan ini tidak dapat menilai ekspresi, cerita atau detik, jadi ia panduan sahaja.
"""
import cv2
import numpy as np

from betul import LUMA, MODEL

VERSION = "1"  # naikkan jika cara menilai diubah; gambar akan dinilai semula
WEIGHT = {"thirds": 35, "ruang": 15, "fokus": 20, "cahaya": 15, "latar": 15}
NAMES = {"thirds": "rule of thirds", "ruang": "ruang kepala dan arah pandang", "fokus": "fokus tajam pada mata",
         "cahaya": "cahaya elok", "latar": "subjek terpisah daripada latar"}
PASS = 75  # markah minimum; rule of thirds juga mesti dipenuhi


def ramp(v, a, b):
    return float(np.clip((v - a) / (b - a), 0, 1))


def subject(rgb):
    h, w = rgb.shape[:2]
    s = 800 / max(h, w)
    small = cv2.resize(rgb[:, :, ::-1], None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    found = cv2.FaceDetectorYN.create(str(MODEL), "", (small.shape[1], small.shape[0]), .8).detect(small)[1]
    return [] if found is None else sorted((f[:14] / s for f in found), key=lambda f: -f[2] * f[3])


def judge(im):
    """Pulangkan {"skor": 0-100, "bahagian": {nama: 0-1}, "pilihan": bool}."""
    rgb = np.asarray(im)
    y = rgb.astype(np.float32) @ LUMA / 255
    h, w = y.shape
    # Ketajaman dibahagi dengan kecerahan setempat, supaya gambar gelap dinilai adil.
    detail = np.abs(cv2.Laplacian(cv2.GaussianBlur(y, (0, 0), 1), cv2.CV_32F)) / (cv2.blur(y, (31, 31)) + .08)
    faces, part = subject(rgb), {}
    if faces:
        group = [f for f in faces if f[2] > .5 * faces[0][2]]
        eyes = np.mean([(f[4:6] + f[6:8]) / 2 for f in group], axis=0)
        x0, y0 = min(f[0] for f in group), min(f[1] for f in group)
        x1, y1 = max(f[0] + f[2] for f in group), max(f[1] + f[3] for f in group)
        f = faces[0]
        fw, fh, gap = f[2], f[3], max(4, float(np.hypot(*(f[4:6] - f[6:8]))))
        r = max(5, gap * .35)
        sharp = []
        for ex, ey in (f[4:6], f[6:8]):
            box = detail[int(max(0, ey - r * .7)):int(ey + r * .7), int(max(0, ex - r)):int(ex + r)]
            sharp.append(np.percentile(box, 90) if box.size else 0)
        eye = max(sharp)
        part["fokus"] = ramp(eye, .02, .055)
        # Kepala tidak terpotong dan tidak terlalu jauh dari atas; wajah dekat boleh dipotong sedikit.
        top = (y0 - .25 * fh) / h
        # Ruang luas di atas kepala dibenarkan jika mata memang diletakkan pada garisan sepertiga.
        placed = len(group) > 1 or min(abs(eyes[1] / h - 1 / 3), abs(eyes[1] / h - 2 / 3)) < .06
        head = 1.0 if fw > .4 * w else min(ramp(top, -.03, .03), 1 if placed else 1 - ramp(top, .3, .5))
        yaw = (f[8] - (f[4] + f[6]) / 2) / gap
        front, back = (x0, w - x1) if yaw < 0 else (w - x1, x0)
        look = 1.0 if abs(yaw) < .3 else ramp(front / max(back, 1), .3, .8)
        part["ruang"] = .6 * head + .4 * look
        skin = y[int(max(0, f[1] + .2 * fh)):int(f[1] + .85 * fh), int(max(0, f[0] + .2 * fw)):int(f[0] + .8 * fw)]
        mid = float(np.median(skin))
        part["cahaya"] = min(ramp(mid, .2, .32), 1 - ramp(mid, .85, .95), 1 - ramp((skin > .96).mean(), .03, .2))
        out = np.ones_like(y, bool)
        out[int(max(0, y0 - .7 * fh)):, int(max(0, x0 - 1.1 * fw)):int(x1 + 1.1 * fw)] = False
        # Potret sangat dekat tidak meninggalkan latar untuk diukur.
        part["latar"] = ramp(eye / max(np.percentile(detail[out], 90), .002), 1, 3) if out.mean() > .04 else 1.0
    else:
        mass = cv2.resize(detail, (90, 90), interpolation=cv2.INTER_AREA)
        mass = np.where(mass > np.percentile(mass, 85), mass, 0)
        yy, xx = np.mgrid[0:90, 0:90]
        eyes = np.array([(xx * mass).sum(), (yy * mass).sum()]) / max(mass.sum(), 1e-6) / 90 * (w, h)
        tiles = cv2.resize(detail, (12, 12), interpolation=cv2.INTER_AREA)
        part["fokus"] = ramp(np.percentile(detail, 97), .03, .1)
        part["ruang"] = 1.0
        part["cahaya"] = min(1 - ramp((y > .98).mean(), .05, .25), 1 - ramp((y < .03).mean(), .25, .6))
        part["latar"] = ramp(np.percentile(tiles, 95) / max(np.median(tiles), .002), 1.5, 4)
    dx, dy = (min(abs(v - 1 / 3), abs(v - 2 / 3)) for v in eyes / (w, h))
    near, far = sorted((1 - ramp(dx, .035, .1), 1 - ramp(dy, .035, .1)), reverse=True)
    part["thirds"] = .8 * near + .2 * far
    score = round(sum(WEIGHT[k] * v for k, v in part.items()))
    return {"skor": score, "bahagian": {k: round(v, 2) for k, v in part.items()},
            "pilihan": score >= PASS and part["thirds"] >= .55}


def report(rows):
    """Ringkasan kemahiran daripada penilaian automatik. rows: [(tahun, hasil judge)]."""
    if not rows:
        return {}
    mean = lambda v: round(sum(v) / len(v))
    def sums(rs):
        return {"gambar": len(rs), "pilihan": sum(r["pilihan"] for r in rs), "purata": mean([r["skor"] for r in rs])}
    all_ = [r for _, r in rows]
    s = sums(all_)
    share = s["pilihan"] / s["gambar"]
    level = "Editorial" if share >= .6 and s["purata"] >= 82 else "Mahir" if share >= .3 and s["purata"] >= 68 else "Biasa"
    return {**s, "tahap": level, "bahagian": {NAMES[k]: mean([100 * r["bahagian"][k] for r in all_]) for k in WEIGHT},
            "tahun": {t: sums([r for u, r in rows if u == t]) for t in sorted({t for t, _ in rows}, reverse=True)}}
