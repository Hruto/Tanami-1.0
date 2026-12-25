"""leafprep: preprocess bersama untuk training (notebook) dan backend (aplikasi).

Aturan: notebook dan backend WAJIB memanggil fungsi yang sama dari file ini.
Kalau ada yang diubah (ukuran, ambang QC, model rembg), naikkan PREP_VERSION
dan jalankan ulang 01_preprocess, supaya model lama tidak dipakai dengan preprocess baru.

Alur per foto:
  load_image  -> putar sesuai EXIF, RGB, sisi terpanjang maks 1024
  predict_mask -> rembg (U2-Net) menghasilkan alpha 0-255
  mask_qc     -> ukur kualitas mask, ambil komponen terbesar (lubang daun TIDAK ditutup,
                 karena lubang bisa jadi gejala penyakit)
  qc_reasons  -> daftar alasan tolak (kosong = lolos)
  cutout      -> potong ke kotak daun + margin, background hitam, resize 512 rasio dijaga + padding
"""
import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage

PREP_VERSION = "1.1"  # 1.1: soft tidak menghitung pita tepi (objek tipis tidak dihukum)
REMBG_MODEL = "u2net"
MAX_SIDE_IN = 1024   # foto dikecilkan dulu sebelum rembg (lebih cepat, hasil hampir sama)
OUT_SIZE = 512       # ukuran cutout akhir; EfficientNet nanti menurunkan sendiri ke 224
MARGIN = 0.04        # margin di sekitar kotak daun, relatif terhadap sisi terpanjang
EDGE_BAND = 3        # lebar pita tepi (piksel) yang wajar "setengah yakin" karena antialiasing

# Ambang QC. Metrik mentah disimpan di CSV, jadi ambang bisa disetel ulang tanpa rembg ulang.
QC = dict(
    area_min=0.03,     # daun < 3% foto: terlalu kecil / mask hampir kosong
    area_max=0.92,     # > 92% foto: background tidak terhapus
    largest_min=0.85,  # komponen terbesar < 85% total foreground: banyak objek / mask pecah
    border_max=0.30,   # > 30% keliling foto tertutup mask: daun terpotong atau background ikut
    soft_max=0.25,     # > 25% piksel "setengah yakin" di LUAR pita tepi: rembg bingung
)

REASON_TEXT = {
    "mask_kosong": "daun tidak terdeteksi",
    "daun_terlalu_kecil": "daun terlalu kecil di foto",
    "background_tidak_terhapus": "background tidak bisa dihapus",
    "banyak_objek": "ada lebih dari satu objek / background ramai",
    "daun_terpotong_tepi": "daun terpotong di tepi foto atau background ikut terdeteksi",
    "mask_tidak_tegas": "batas daun tidak jelas",
}

_session = None


def get_session(model=REMBG_MODEL):
    global _session
    if _session is None:
        from rembg import new_session
        _session = new_session(model)
    return _session


def load_image(src):
    """src: path, file-like, atau PIL.Image."""
    im = src if isinstance(src, Image.Image) else Image.open(src)
    im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((MAX_SIDE_IN, MAX_SIDE_IN), Image.BILINEAR)
    return im


def predict_mask(im, session=None):
    from rembg import remove
    m = remove(im, session=session or get_session(), only_mask=True, post_process_mask=False)
    return np.asarray(m.convert("L") if isinstance(m, Image.Image) else m, dtype=np.uint8)


def mask_qc(alpha):
    """Kembalikan (metrik dict, mask bool komponen terbesar)."""
    fg = alpha > 127
    area = float(fg.mean())
    lab, n = ndimage.label(fg)
    if n == 0:
        return dict(area=0.0, n_comp=0, largest_frac=0.0, border=0.0, soft=1.0), fg
    sizes = np.bincount(lab.ravel())[1:]
    keep = lab == (sizes.argmax() + 1)
    edge = np.concatenate([keep[0], keep[-1], keep[:, 0], keep[:, -1]])
    unsure = (alpha > 30) & (alpha < 225)
    band = ndimage.binary_dilation(fg, iterations=EDGE_BAND) & ~ndimage.binary_erosion(fg, iterations=EDGE_BAND)
    denom = max(int((alpha > 30).sum()), 1)
    q = dict(
        area=area,
        n_comp=int(n),
        largest_frac=float(sizes.max() / sizes.sum()),
        border=float(edge.mean()),
        soft=float((unsure & ~band).sum() / denom),
        soft_raw=float(unsure.sum() / denom),
    )
    return q, keep


def qc_reasons(q, qc=None):
    qc = qc or QC
    if q.get("n_comp", 0) == 0:
        return ["mask_kosong"]
    r = []
    if q["area"] < qc["area_min"]:
        r.append("daun_terlalu_kecil")
    if q["area"] > qc["area_max"]:
        r.append("background_tidak_terhapus")
    if q["largest_frac"] < qc["largest_min"]:
        r.append("banyak_objek")
    if q["border"] > qc["border_max"]:
        r.append("daun_terpotong_tepi")
    if q["soft"] > qc["soft_max"]:
        r.append("mask_tidak_tegas")
    return r


def cutout(im, keep, size=OUT_SIZE, margin=MARGIN):
    """Potong ke daun, background hitam, resize rasio dijaga + padding ke size x size.
    Kembalikan (PIL RGB, PIL L mask 0/255)."""
    ys, xs = np.nonzero(keep)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    pad = int(round(margin * max(y1 - y0, x1 - x0)))
    H, W = keep.shape
    y0, y1, x0, x1 = max(0, y0 - pad), min(H, y1 + pad), max(0, x0 - pad), min(W, x1 + pad)
    rgb = np.asarray(im)[y0:y1, x0:x1]
    m = keep[y0:y1, x0:x1].astype(np.uint8) * 255
    h, w = m.shape
    s = size / max(h, w)
    nw, nh = max(1, round(w * s)), max(1, round(h * s))
    rgb_r = np.asarray(Image.fromarray(rgb).resize((nw, nh), Image.LANCZOS))
    m_r = np.asarray(Image.fromarray(m).resize((nw, nh), Image.BILINEAR)) > 127
    rgb_r = rgb_r * m_r[..., None]
    out_rgb = np.zeros((size, size, 3), np.uint8)
    out_m = np.zeros((size, size), np.uint8)
    ox, oy = (size - nw) // 2, (size - nh) // 2
    out_rgb[oy:oy + nh, ox:ox + nw] = rgb_r
    out_m[oy:oy + nh, ox:ox + nw] = m_r * 255
    return Image.fromarray(out_rgb), Image.fromarray(out_m)


def preprocess(src, session=None, qc=None):
    """Satu pintu untuk backend: foto -> (rgb512, mask512, metrik, alasan_tolak).
    Kalau alasan_tolak tidak kosong, aplikasi menjawab foto_ditolak."""
    im = load_image(src)
    alpha = predict_mask(im, session)
    q, keep = mask_qc(alpha)
    reasons = qc_reasons(q, qc)
    if q["n_comp"] == 0:
        return None, None, q, reasons
    rgb, m = cutout(im, keep)
    return rgb, m, q, reasons
