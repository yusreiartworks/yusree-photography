"""Bina galeri: Google Drive -> salinan kecil bertanda watermark -> folder site/.

Gambar asal hanya wujud dalam memori semasa proses; ia tidak pernah ditulis ke site/.
Log GitHub boleh dibaca umum, jadi nama fail dan ID Drive tidak dicetak.

  python build.py                 guna Google Drive (GDRIVE_SA_KEY, DRIVE_FOLDER_ID)
  python build.py --local FOLDER  guna folder tempatan, untuk ujian
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

import segno
from PIL import Image, ImageCms, ImageDraw, ImageFont, ImageOps
from pillow_heif import register_heif_opener

import nilai
from betul import improve

register_heif_opener()

WATERMARK = "© Yusreiartworks"  # sama dengan tulisan hak cipta laman
SIZES = {"l": 1600, "s": 800}  # sisi terpanjang, piksel
RECIPE = "7"  # naikkan nombor ini jika rupa watermark, saiz atau pembetulan cahaya diubah
TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
FOLDER = "application/vnd.google-apps.folder"
API = "https://www.googleapis.com/drive/v3/files"
TAGS = "asal|betulkan|pilihan|bukan"
ROOT = Path(__file__).parent
FONT = ROOT / "fonts" / "Marcellus-Regular.ttf"  # sama dengan tajuk laman
SITE, CACHE = ROOT / "site", ROOT / "cache"


def clean_date(text):
    """Tarikh kamera "2025:10:05 14:03:22" -> "2025-10-05T14:03:22"; kosong jika tidak sah."""
    m = re.match(r"((?:19|20)\d\d)[:\-](\d\d)[:\-](\d\d)[ T](\d\d:\d\d:\d\d)", str(text or ""))
    return f"{m[1]}-{m[2]}-{m[3]}T{m[4]}" if m and m[2] != "00" else ""


def drive_photos():
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account

    creds = service_account.Credentials.from_service_account_info(
        json.loads(os.environ["GDRIVE_SA_KEY"]),
        scopes=["https://www.googleapis.com/auth/drive.readonly"],
    )
    http = AuthorizedSession(creds)

    def get(url, **params):
        r = http.get(url, params={"supportsAllDrives": "true", **params}, timeout=180)
        if not r.ok:
            raise SystemExit(f"Google Drive menolak permintaan (HTTP {r.status_code}). "
                             "Semak kunci, ID folder dan perkongsian folder.")
        return r

    def walk(folder, album):
        token = None
        while True:
            params = {
                "q": f"'{folder}' in parents and trashed = false",
                "fields": "nextPageToken,files(id,name,mimeType,md5Checksum,createdTime,description,imageMediaMetadata(time))",
                "pageSize": 1000,
                "includeItemsFromAllDrives": "true",
            }
            if token:
                params["pageToken"] = token
            page = get(API, **params).json()
            for f in page.get("files", []):
                if f["mimeType"] == FOLDER:
                    yield from walk(f["id"], album or f["name"])
                elif f["mimeType"] in TYPES:
                    yield {
                        "key": f["id"] + f.get("md5Checksum", ""),
                        "name": f["name"], "album": album,
                        "caption": f.get("description", ""), "date": f["createdTime"],
                        "taken": clean_date(f.get("imageMediaMetadata", {}).get("time")),
                        "read": lambda i=f["id"]: get(f"{API}/{i}", alt="media").content,
                    }
            token = page.get("nextPageToken")
            if not token:
                return

    root = os.environ["DRIVE_FOLDER_ID"].strip()
    # Folder yang tidak dikongsi memberi senarai kosong, bukan ralat; semak dahulu.
    get(f"{API}/{root}", fields="id")
    yield from walk(root, "")


def local_photos(folder):
    base = Path(folder)
    for p in sorted(base.rglob("*")):
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".heic"}:
            parts = p.relative_to(base).parts
            yield {"key": str(p) + str(p.stat().st_mtime_ns), "name": p.name,
                   "album": parts[0] if len(parts) > 1 else "", "caption": "",
                   "date": datetime.fromtimestamp(p.stat().st_mtime).isoformat(),
                   "taken": "", "read": p.read_bytes}


def to_srgb(im):
    icc = im.info.get("icc_profile")
    if icc and im.mode == "RGB":
        try:
            return ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                             ImageCms.createProfile("sRGB"))
        except ImageCms.PyCMSError:
            pass
    return im.convert("RGB")


def stamp(im):
    """Tiga watermark kecil yang halus, di kiri dan kanan supaya subjek tidak terganggu."""
    w, h = im.size
    short = min(w, h)
    font = ImageFont.truetype(FONT, max(14, round(short * 0.036)))
    tw = round(font.getlength(WATERMARK))
    word = Image.new("L", (tw + 8, tw + 8), 0)
    ImageDraw.Draw(word).text((word.width / 2, word.height / 2), WATERMARK,
                              font=font, anchor="mm", fill=72)
    word = word.rotate(28, resample=Image.Resampling.BICUBIC)

    mask = Image.new("L", im.size, 0)
    for x, y in ((0.23, 0.14), (0.77, 0.5), (0.23, 0.86)):
        mask.paste(word, (round(w * x - word.width / 2), round(h * y - word.height / 2)))

    # Bayang nipis di belakang huruf putih, supaya ia kelihatan pada gambar cerah.
    off = max(1, round(short / 700))
    im.paste((0, 0, 0), (off, off), mask)
    im.paste((255, 255, 255), (0, 0), mask)
    return im


def wish(photo):
    """#asal: jangan sentuh gambar ini. #betulkan: betulkan juga masalah yang ringan."""
    tags = tags_of(photo)
    return "asal" if "asal" in tags else "betulkan" if "betulkan" in tags else ""


def tags_of(photo):
    """#pilihan dan #bukan: pilih atau tolak gambar pilihan sendiri, mengatasi penilaian automatik."""
    return {t.lower() for t in re.findall(rf"(?i)#({TAGS})\b", f"{photo['name']} {photo['caption']}")}


def untag(text):
    return re.sub(rf"(?i)\s*#({TAGS})\b", "", text).strip()


def title_of(name):
    """Nama fail kamera (DSCF9999, IMG_2026...) bukan tajuk; nama lain ialah tajuk."""
    stem = Path(name).stem.replace("_", " ").strip()
    if re.match(r"(?i)(img|dscf?|dscn|pxl|mvimg)[\s\-]*\d{3,}", stem):
        return ""
    if re.fullmatch(r"(?i)(img|dscf?|dscn|pxl|p|wa|mvimg|photo|screenshot)?[\s\d\-().~]*(wa\d+)?", stem):
        return ""
    return stem


def qr_card(url, title):
    """Kad QR untuk dikongsi atau dicetak: tajuk, kod dan alamat laman."""
    qr = Image.open(io.BytesIO(segno_png(url))).convert("RGB")
    card = Image.new("RGB", (1080, 1350), "#fafafa")
    draw = ImageDraw.Draw(card)
    draw.rectangle((36, 36, 1043, 1313), outline="#c3c3c7", width=3)
    draw.text((540, 150), title, font=ImageFont.truetype(FONT, 76), fill="#1d1d1f", anchor="mm")
    side = qr.width * (800 // qr.width)  # gandaan bulat supaya petak kekal tajam
    card.paste(qr.resize((side, side), Image.Resampling.NEAREST), ((1080 - side) // 2, 640 - side // 2))
    draw.text((540, 1130), "Imbas untuk lihat galeri", font=ImageFont.truetype(FONT, 46), fill="#1d1d1f", anchor="mm")
    address, size = url.removeprefix("https://").rstrip("/"), 38
    while ImageFont.truetype(FONT, size).getlength(address) > 940:
        size -= 1
    draw.text((540, 1215), address, font=ImageFont.truetype(FONT, size), fill="#48484b", anchor="mm")
    return card


def segno_png(url):
    out = io.BytesIO()
    segno.make(url, error="q", micro=False).save(out, kind="png", scale=1, border=4, light="#fafafa", dark="#1d1d1f")
    return out.getvalue()


def process(photo):
    want = wish(photo)
    pid = hashlib.sha256(f"{RECIPE}|{WATERMARK}|{want}|{photo['key']}".encode()).hexdigest()[:20]
    files = {s: CACHE / f"{pid}-{s}.jpg" for s in SIZES}
    # Tarikh gambar diambil: daripada Drive, jika tiada daripada EXIF gambar itu sendiri.
    taken, note = photo["taken"], CACHE / f"{pid}.txt"
    marks = CACHE / f"{pid}-n{nilai.VERSION}.json"
    if not all(f.exists() for f in (*files.values(), marks)) or not (taken or note.exists()):
        with Image.open(io.BytesIO(photo["read"]())) as raw:
            exif = raw.getexif().get_ifd(0x8769)
            note.write_text(clean_date(exif.get(36867) or exif.get(36868)))
            full = to_srgb(ImageOps.exif_transpose(raw))
        full.thumbnail((SIZES["l"],) * 2, Image.Resampling.LANCZOS)
        if want != "asal":  # gambar yang sudah elok dipulangkan tanpa perubahan
            try:
                full, fixed = improve(full, force=want == "betulkan")
                print("Pembetulan:", ", ".join(fixed) or "tidak perlu")
            except Exception as e:  # gambar tetap dipaparkan seperti asal
                print(f"Pembetulan gagal, gambar asal digunakan: {type(e).__name__}")
        try:
            marks.write_text(json.dumps(nilai.judge(full)))
        except Exception as e:  # gambar tetap dipaparkan, cuma tanpa penilaian
            print(f"Penilaian gagal: {type(e).__name__}")
            marks.write_text("null")
        for s, edge in SIZES.items():
            im = full.copy()
            im.thumbnail((edge, edge), Image.Resampling.LANCZOS)
            clean = Image.new("RGB", im.size)  # tiada EXIF atau lokasi GPS
            clean.paste(im)
            tmp = files[s].with_suffix(".tmp")
            stamp(clean).save(tmp, "JPEG", quality=84, optimize=True, progressive=True)
            tmp.replace(files[s])
    taken = taken or note.read_text()
    date = taken or photo["date"]  # tiada tarikh kamera: guna tarikh muat naik
    for f in files.values():
        shutil.copy(f, SITE / "img" / f.name)
    with Image.open(files["l"]) as im:
        w, h = im.size
    mark, tags = json.loads(marks.read_text()), tags_of(photo)
    pick = "pilihan" in tags or bool(mark and mark["pilihan"]) and "bukan" not in tags
    why = [nilai.NAMES[k] for k, v in mark["bahagian"].items() if v >= .7] if pick and mark else []
    why.sort(key=lambda n: n != nilai.NAMES["thirds"])
    return {"id": pid, "w": w, "h": h, "title": title_of(untag(Path(photo["name"]).stem) + ".jpg"),
            "caption": untag(photo["caption"]), "album": photo["album"],
            "year": date[:4], "day": date[:10], "dated": bool(taken), "pick": pick, "why": why,
            "date": date, "guess": not taken, "mark": mark, "file": marks.name}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local")
    args = ap.parse_args()
    photos = list(local_photos(args.local) if args.local else drive_photos())

    shutil.rmtree(SITE, ignore_errors=True)
    shutil.copytree(ROOT / "web", SITE)
    (SITE / "img").mkdir()
    # Alamat laman ikut nama akaun GitHub semasa, jadi ia tidak ditulis dalam kod.
    owner, _, repo = os.environ.get("GITHUB_REPOSITORY", "local/local").partition("/")
    page = SITE / "index.html"
    url, html = f"https://{owner.lower()}.github.io/{repo}/", page.read_text("utf-8")
    page.write_text(html.replace("{{URL}}", url), "utf-8")
    qr_card(url, re.search(r"<title>(.*?)</title>", html)[1]).save(SITE / "qr.png", optimize=True)
    # Nombor versi pada nama fail, supaya pelayar tidak memaparkan reka bentuk lama.
    for name, user in (("floral.svg", "style.css"), ("style.css", "index.html"), ("app.js", "index.html"),
                       ("qr.png", "index.html")):
        v = hashlib.sha256((SITE / name).read_bytes()).hexdigest()[:8]
        f = SITE / user
        f.write_text(f.read_text("utf-8").replace(name, f"{name}?v={v}"), "utf-8")
    CACHE.mkdir(exist_ok=True)

    out, failed = [], 0
    for p in photos:
        try:
            out.append(process(p))
        except (OSError, ValueError, Image.DecompressionBombError) as e:
            failed += 1
            print(f"Satu gambar dilangkau: {type(e).__name__}")
    if photos and not out:
        raise SystemExit("Semua gambar gagal diproses; laman lama dikekalkan.")

    out.sort(key=lambda p: p["date"], reverse=True)
    if out:  # gambar pratonton apabila pautan dikongsi di WhatsApp dan sebagainya
        shutil.copy(SITE / "img" / f"{out[0]['id']}-l.jpg", SITE / "img" / "cover.jpg")
    print("Tahun:", dict(Counter(p["year"] for p in out)),
          "| hari:", len({p["day"] for p in out}),
          "| tanpa tarikh kamera:", sum(p["guess"] for p in out))
    summary = nilai.report([(p["year"], p["mark"]) for p in out if p["mark"]])
    (SITE / "laporan.json").write_text(json.dumps(summary, ensure_ascii=False), "utf-8")
    print("Gambar pilihan:", sum(p["pick"] for p in out))
    used = {p["file"] for p in out}
    for p in out:
        del p["date"], p["guess"], p["mark"], p["file"]
    (SITE / "photos.json").write_text(json.dumps(out, ensure_ascii=False), "utf-8")
    used |= {f"{p['id']}-{s}.jpg" for p in out for s in SIZES} | {f"{p['id']}.txt" for p in out}
    for f in CACHE.iterdir():
        if f.name not in used:
            f.unlink()
    print(f"Siap: {len(out)} gambar dipaparkan, {failed} dilangkau.")


if __name__ == "__main__":
    main()
