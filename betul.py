"""Betulkan pencahayaan gambar, hanya apabila ada masalah yang jelas.

Ukuran dibuat pada wajah (jika ada), bukan pada seluruh gambar, supaya gambar yang
sengaja gelap atau berlatar putih tidak dianggap rosak. Gambar yang sudah elok
dipulangkan tanpa sebarang perubahan. Warna (white balance) tidak disentuh, kerana
warna film simulation dan lampu pentas selalunya disengajakan.

Pengesan wajah ialah YuNet (models/, lesen MIT). Ia hanya mencari kedudukan wajah,
berjalan setempat, dan tidak mengenal pasti atau menyimpan apa-apa tentang sesiapa.
"""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

MODEL = Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
LUMA = np.array([.299, .587, .114], np.float32)


def face_tones(rgb, y):
    """Kecerahan kulit pada wajah terbesar, atau None jika tiada wajah yang jelas."""
    h, w = y.shape
    s = 800 / max(h, w)
    small = cv2.resize(rgb[:, :, ::-1], None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    net = cv2.FaceDetectorYN.create(str(MODEL), "", (small.shape[1], small.shape[0]), .8)
    found = net.detect(small)[1]
    if found is None:
        return None
    fx, fy, fw, fh = max(found, key=lambda f: f[2] * f[3])[:4] / s
    if fw < .06 * min(h, w):
        return None
    skin = y[int(max(0, fy + .2 * fh)):int(fy + .85 * fh), int(max(0, fx + .2 * fw)):int(fx + .8 * fw)]
    return skin if skin.size > 400 else None


def diagnose(rgb, y):
    """Pulangkan {masalah: kekuatan 0-1}. Kosong bermaksud gambar sudah elok."""
    skin, out = face_tones(rgb, y), {}
    ramp = lambda v, a, b: float(np.clip((v - a) / (b - a), 0, 1))
    if skin is not None:
        p50 = np.median(skin)
        over = max(ramp(p50, .85, .95), ramp((skin > .96).mean(), .12, .45),
                   min(ramp((y > .97).mean(), .12, .28), ramp(p50, .66, .8)))
        under = ramp(.26 - p50, 0, .07)
        # Dua belah pipi dibandingkan; bahagian tepi ditinggalkan kerana rambut selalu ada di situ.
        h, w = skin.shape
        cheeks = skin[int(h * .25):int(h * .8)]
        dark, lit = sorted((np.median(cheeks[:, int(w * .12):int(w * .42)]),
                            np.median(cheeks[:, int(w * .58):int(w * .88)])))
        harsh = min(ramp(.24 - dark, 0, .06), ramp(lit, .55, .7))
    else:
        p5, p50, p95 = np.percentile(y, [5, 50, 95])
        over = min(ramp(p50, .72, .88), ramp((y > .97).mean(), .1, .35), ramp(p5, .12, .3))
        under = min(ramp(.2 - p50, 0, .12), ramp(.6 - p95, 0, .25))
        harsh = min(ramp((y < .08).mean(), .3, .5), ramp((y > .95).mean(), .15, .3))
    if harsh > .05:  # mencerahkan semuanya akan membakar bahagian yang sudah terang
        under = 0
    for name, v in (("terlebih cahaya", over), ("kurang cahaya", under), ("bayang keras", harsh)):
        if v > .05:
            out[name] = v
    return out


def smooth(y):
    """Kecerahan setempat tanpa halo di tepi objek (guided filter)."""
    k = max(3, round(max(y.shape) * .04)) * 2 + 1
    box = lambda a: cv2.boxFilter(a, -1, (k, k), borderType=cv2.BORDER_REFLECT)
    m = box(y)
    var = box(y * y) - m * m
    a = var / (var + .01)
    return box(a) * y + box(m - a * m)


def correct(rgb, y, what):
    base = np.clip(smooth(y), .001, 1)
    new = y
    if v := what.get("terlebih cahaya"):
        new = new ** (1 + .45 * v * np.clip((base - .3) / .45, 0, 1))  # bahagian gelap tidak disentuh
    if v := what.get("kurang cahaya"):
        new = new ** (1 - .5 * v)
    if v := what.get("bayang keras"):
        lift = np.clip(1 - base / .5, 0, 1) ** 1.2 * np.clip(base / .05, 0, 1)  # hitam pekat kekal hitam
        pull = np.clip((base - .6) / .4, 0, 1)
        new = new * (1 + 1.3 * v * lift) * (1 - .14 * v * pull)
    gain = np.clip(new, 0, 1) / np.maximum(y, .004)
    out = rgb.astype(np.float32) / 255 * np.minimum(gain, 3.5)[..., None]
    if v := what.get("terlebih cahaya"):
        # Saluran merah yang sudah penuh menjadikan kulit kekuningan; kurangkan warnanya di situ.
        hot = (v * .1 * np.clip((rgb.max(2) / 255 - .9) / .1, 0, 1) * np.clip((y - .7) / .2, 0, 1))[..., None]
        out += (np.clip(new, 0, 1)[..., None] - out) * cv2.GaussianBlur(hot, (0, 0), 6)[..., None]
    # Saluran yang melepasi had dilembutkan ke arah kelabu, supaya kulit tidak bertukar jingga.
    peak, grey = out.max(2, keepdims=True), np.clip(new, 0, 1)[..., None]
    t = np.where(peak > 1, (1 - grey) / np.maximum(peak - grey, 1e-4), 1)
    return (np.clip(grey + (out - grey) * t, 0, 1) * 255 + .5).astype(np.uint8)


def tame(rgb):
    """Kurangkan saturation sedikit apabila sebahagian besar gambar bertukar warna 'terbakar'."""
    f = rgb.astype(np.float32)
    hot = ((f.max(2) > 250) & (f.min(2) < 12)).mean()
    v = float(np.clip((hot - .08) / .2, 0, 1))
    if v <= .05:
        return rgb, 0
    g = (f @ LUMA)[..., None]
    return np.clip(g + (f - g) * (1 - .22 * v), 0, 255).astype(np.uint8), v


def improve(im, force=False):
    """Pulangkan (gambar, senarai pembetulan). Senarai kosong: gambar yang sama dipulangkan."""
    rgb = np.asarray(im)
    y = rgb.astype(np.float32) @ LUMA / 255
    what = diagnose(rgb, y)
    if force:  # diminta sendiri: betulkan masalah ringan juga
        what = {k: max(v, .5) for k, v in (what or {"bayang keras": .5}).items()}
    out = correct(rgb, y, what) if what else rgb
    out, hot = tame(out)
    notes = list(what) + (["warna terlalu pekat"] if hot else [])
    return (Image.fromarray(out), notes) if notes else (im, [])
