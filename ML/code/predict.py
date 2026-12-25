"""predict: satu pintu backend untuk hasil scan (format JSON sesuai design.md bagian 7).

Pemakaian:
    from predict import Scanner
    sc = Scanner(models_dir="models", info_path="disease_info.json")
    hasil = sc.scan("foto.jpg", "mangga")

Butuh: leafprep.py, features.py, disease_info.json, models/<tanaman>/model.joblib + config.json.
"""
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

import joblib
import numpy as np

import leafprep
import features

WIB = timezone(timedelta(hours=7))
# Peringatan kualitas foto (TIDAK menolak foto, hanya menyarankan foto ulang). Ambang bisa disetel.
WARN = dict(
    border=0.05,      # > 5% keliling foto tertutup daun -> daun terpotong frame
    area_small=0.08,  # daun < 8% foto -> terlalu jauh, detail bercak hilang
    area_large=0.80,  # daun > 80% foto -> terlalu dekat / background hampir tidak ada
    soft=0.12,        # batas daun kurang tegas -> background ramai / mirip warna daun
    blur=25.0,        # ketajaman (variansi Laplacian di dalam daun) di bawah ini -> foto buram
    dark=0.22,        # kecerahan rata-rata daun di bawah ini -> terlalu gelap
    glare=0.12,       # > 12% piksel daun hampir putih -> silau / pantulan cahaya
)
WARN_TEXT = {
    "daun_terpotong": "Sebagian daun terpotong di tepi foto. Usahakan seluruh daun masuk ke dalam frame.",
    "daun_terlalu_jauh": "Daun terlihat kecil di foto. Dekatkan kamera supaya detail bercak terlihat.",
    "terlalu_dekat": "Daun memenuhi hampir seluruh foto. Mundurkan kamera sedikit dan sisakan background polos di sekeliling daun.",
    "background_ramai": "Batas daun kurang jelas. Letakkan daun di atas kertas atau background polos yang kontras.",
    "foto_buram": "Foto terlihat buram. Pegang kamera lebih stabil dan pastikan fokus di daun.",
    "terlalu_gelap": "Foto terlalu gelap. Foto di tempat yang lebih terang.",
    "silau": "Ada pantulan cahaya atau silau di daun. Hindari cahaya langsung atau lampu kilat.",
}


def photo_warnings(rgb, mask, q, warn=None):
    """Cek kualitas foto dari hasil leafprep. Kembalikan daftar kode peringatan."""
    from scipy import ndimage
    w = warn or WARN
    out = []
    if q.get("border", 0) > w["border"]:
        out.append("daun_terpotong")
    if q.get("area", 1) < w["area_small"]:
        out.append("daun_terlalu_jauh")
    if q.get("area", 0) > w["area_large"]:
        out.append("terlalu_dekat")
    if q.get("soft", 0) > w["soft"]:
        out.append("background_ramai")
    a = np.asarray(rgb, dtype=np.float32) / 255.0
    m = np.asarray(mask) > 127
    inner = ndimage.binary_erosion(m, iterations=4)
    if inner.sum() > 500:
        gray = a @ np.array([0.299, 0.587, 0.114], np.float32)
        if float(ndimage.laplace(gray * 255.0)[inner].var()) < w["blur"]:
            out.append("foto_buram")
        v = a.max(axis=2)[inner]
        if float(v.mean()) < w["dark"]:
            out.append("terlalu_gelap")
        sat = (a.max(axis=2) - a.min(axis=2))[inner]
        if float(((v > 0.92) & (sat < 0.12)).mean()) > w["glare"]:
            out.append("silau")
    return out


STATUS_LABEL = {"confident": "Yakin", "uncertain": "Ragu", "unknown": "Tidak dikenali", "invalid_image": "Foto tidak valid"}


class TempScaledModel:
    """Model klasik + temperature scaling (1 parameter T) untuk kalibrasi confidence.
    T > 1 melunakkan probabilitas (model terlalu PD), T < 1 mempertajam.
    kind: "decision" (SVM, pakai decision_function) atau "proba" (RF/GB, pakai log predict_proba)."""

    def __init__(self, base, T=1.0, kind="proba"):
        self.base, self.T, self.kind = base, float(T), kind
        self.classes_ = np.asarray(base.classes_)

    def logits(self, X):
        if self.kind == "decision":
            return np.asarray(self.base.decision_function(X), dtype=np.float64)
        return np.log(np.clip(self.base.predict_proba(X), 1e-4, 1.0))

    def predict_proba(self, X):
        z = self.logits(X) / self.T
        z -= z.max(axis=1, keepdims=True)
        e = np.exp(z)
        return e / e.sum(axis=1, keepdims=True)

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(axis=1)]


class SoftEnsemble:
    """Rata-rata probabilitas beberapa model (mis. RF + Gradient Boosting)."""

    def __init__(self, models):
        self.models = models

    def fit(self, X, y):
        for m in self.models:
            m.fit(X, y)
        self.classes_ = np.asarray(self.models[0].classes_)
        return self

    def predict_proba(self, X):
        return np.mean([m.predict_proba(X) for m in self.models], axis=0)


# ---------------- Penjelasan visual: ciri yang terdeteksi + alasan model ----------------
GROUP_TEXT = {
    "bercak": "bintik/bercak di permukaan daun",
    "warna_bercak": "warna bercak",
    "beda_warna": "area yang warnanya berbeda dari daun normal",
    "halo": "halo kuning di sekitar bercak",
    "putih": "lapisan/area keputihan",
    "gelap": "lapisan/area gelap kehitaman",
    "coklat": "area coklat/kering",
    "kuning": "area menguning",
    "hijau": "proporsi warna hijau daun",
    "oranye": "area oranye/kemerahan",
    "sebaran_warna": "sebaran warna daun",
    "belang": "warna belang/tidak merata",
    "tekstur": "tekstur permukaan (kasar/berbubuk/berbintil)",
    "bentuk_rusak": "tepi daun rusak/terpotong (cekungan)",
    "lubang": "lubang pada daun",
}
GROUP_LAYER = {"bercak": "bercak", "warna_bercak": "bercak", "beda_warna": "beda_warna", "halo": "bercak",
               "putih": "putih", "gelap": "gelap", "coklat": "coklat", "kuning": "kuning", "oranye": "coklat",
               "hijau": "beda_warna", "sebaran_warna": "beda_warna", "belang": "beda_warna", "tekstur": "tekstur",
               "bentuk_rusak": "hilang", "lubang": "lubang"}


def feature_group(n):
    if n.startswith(("les_count", "les_small", "les_size")):
        return "bercak"
    if n.startswith(("les_L_mean", "les_a_mean", "les_b_mean")):
        return "warna_bercak"
    if n.startswith(("les_frac", "de_", "leaf_")):
        return "beda_warna"
    if n.startswith("halo_"):
        return "halo"
    if n.startswith("frac_"):
        return {"frac_whitish": "putih", "frac_dark": "gelap", "frac_brown": "coklat", "frac_yellow": "kuning",
                "frac_green": "hijau", "frac_orange_red": "oranye"}.get(n, "sebaran_warna")
    if n.startswith(("hue_bin", "hsv_h_")):
        return "sebaran_warna"
    if n.endswith("_std") or n.startswith(("lab_", "hsv_")):
        return "belang"
    if n.startswith(("lbp_", "glcm_", "edge_")):
        return "tekstur"
    if n in ("solidity", "convexity"):
        return "bentuk_rusak"
    if n.startswith("hole_"):
        return "lubang"
    return "bentuk_rusak"


def symptom_layers(rgb, mask):
    """Area gejala yang bisa dilihat, dihitung dengan aturan yang sama seperti fitur. Kembalikan dict mask bool + kotak bercak."""
    from scipy import ndimage
    from skimage.color import rgb2lab, rgb2hsv
    a = np.asarray(rgb, dtype=np.uint8)
    m = np.asarray(mask) > 127
    px = a.astype(np.float32) / 255.0
    lab, hsv = rgb2lab(px), rgb2hsv(px)
    h, sat, val = hsv[..., 0] * 360, hsv[..., 1], hsv[..., 2]
    chroma = sat > 0.15
    ref = np.median(lab[m], axis=0)
    de = np.linalg.norm(lab - ref, axis=2) * m
    les = ndimage.binary_opening((de > features.LESION_DE) & m, iterations=1)
    L = {
        "beda_warna": les,
        "putih": m & (sat < 0.15) & (val > 0.6),
        "gelap": m & (val < 0.18),
        "coklat": m & ((h < 40) | (h >= 340)) & chroma & (val > 0.15),
        "kuning": m & (h >= 40) & (h < 70) & chroma & (val > 0.35),
    }
    filled = ndimage.binary_fill_holes(m)
    L["lubang"] = filled & ~m
    try:
        from skimage.morphology import convex_hull_image
        hull = convex_hull_image(filled)
        miss = ndimage.binary_opening(hull & ~filled, iterations=3)
    except Exception:
        miss = np.zeros_like(m)
    L["hilang"] = miss
    g = (px @ np.array([0.299, 0.587, 0.114], np.float32))
    loc = ndimage.generic_filter(g[::4, ::4], np.std, size=3) if m.any() else np.zeros((128, 128))
    loc = np.kron(loc, np.ones((4, 4)))[: m.shape[0], : m.shape[1]]
    thr = np.percentile(loc[m], 85) if m.any() else 1
    L["tekstur"] = m & (loc > thr)
    leaf_area = max(int(m.sum()), 1)
    edge_band = m & ~ndimage.binary_erosion(m, iterations=8)          # pita tepi daun: sering berisi bayangan/sisa background
    from skimage.morphology import disk
    les_box = ndimage.binary_opening(les & ~edge_band, structure=disk(2))   # hapus garis tipis (urat) supaya tidak menyambung bercak
    lab_les, n = ndimage.label(les_box)
    near_edge = ndimage.distance_transform_edt(m) < 16
    boxes = []
    from skimage.measure import regionprops
    props = {r.label: r for r in regionprops(lab_les)}
    for i, sl in enumerate(ndimage.find_objects(lab_les), start=1):
        if sl is None:
            continue
        comp = lab_les[sl] == i
        area = int(comp.sum())
        if area < 12 or area > 0.15 * leaf_area:                       # terlalu kecil (noise) atau terlalu besar (bukan bercak)
            continue
        rp = props.get(i)
        if rp is not None and rp.axis_minor_length < 5 and rp.axis_major_length > 6 * max(rp.axis_minor_length, 1):
            continue                                                   # garis tipis panjang = urat daun
        if near_edge[sl][comp].mean() > 0.6:
            continue                                                   # sebagian besar dekat tepi = bayangan / tepi daun
        if rp is not None and rp.eccentricity > 0.97 and area > 200:
            continue                                                   # memanjang ekstrem = urat / lipatan
        cl = lab[sl][comp].mean(axis=0)
        c_cl, c_ref = float(np.hypot(cl[1], cl[2])), float(np.hypot(ref[1], ref[2]))
        if cl[0] > ref[0] + 6 and not (c_cl < 12 and c_cl < c_ref):
            continue                                                   # lebih terang & masih berwarna = pantulan cahaya / tulang daun
        kind = "bintik" if area < features.SPOT_SMALL else "bercak"
        warna = ("gelap" if cl[0] < 30 else "keputihan" if (abs(cl[1]) < 6 and abs(cl[2]) < 10 and cl[0] > 65)
                 else "coklat" if cl[1] > 2 else "kuning" if cl[2] > ref[2] + 10 else "pucat")
        boxes.append(dict(y0=sl[0].start, y1=sl[0].stop, x0=sl[1].start, x1=sl[1].stop, area=area, jenis=kind, warna=warna, _id=i))
    keep = np.isin(lab_les, [b.pop("_id") for b in boxes])
    L["beda_warna"] = keep                      # area beda warna = hanya bercak yang lolos filter (tanpa urat & bayangan tepi)
    return L, boxes


def symptom_summary(L, boxes, mask, healthy=False):
    if healthy:
        return [dict(kode="tidak_ada", teks="tidak ada gejala penyakit yang menonjol")]
    m = np.asarray(mask) > 127
    area = max(int(m.sum()), 1)
    out = []
    n_bintik = sum(b["jenis"] == "bintik" for b in boxes)
    n_bercak = sum(b["jenis"] == "bercak" for b in boxes)
    if n_bintik or n_bercak:
        warna = pd_mode([b["warna"] for b in boxes])
        out.append(dict(kode="bercak", teks=f"{n_bintik} bintik kecil dan {n_bercak} bercak, dominan warna {warna}",
                        jumlah=n_bintik + n_bercak))
    for k, t in (("putih", "area keputihan"), ("gelap", "area gelap kehitaman"), ("coklat", "area coklat/kering"), ("kuning", "area menguning")):
        frac = L[k].sum() / area
        if frac > 0.03:
            out.append(dict(kode=k, teks=f"{t} sekitar {frac:.0%} permukaan daun", porsi=round(float(frac), 3)))
    from scipy import ndimage
    nh = ndimage.label(L["lubang"])[1]
    if nh:
        out.append(dict(kode="lubang", teks=f"{nh} lubang pada daun", jumlah=int(nh)))
    return out


def pd_mode(xs):
    return max(set(xs), key=xs.count) if xs else "-"


def explain_reasons(model, cfg, h, ref, target, top=3, min_drop=0.02):
    """Alasan model: tiap kelompok fitur 'dinetralkan' ke nilai tipikal daun SEHAT, lihat turunnya keyakinan pada `target`."""
    names = cfg["feature_names"]
    classes = list(model.classes_)
    if target not in classes or "healthy" not in ref or target == "healthy":
        return []
    x = np.array([[h[k] for k in names]], dtype=np.float32)
    p0 = model.predict_proba(x)[0][classes.index(target)]
    groups = {}
    for j, n in enumerate(names):
        groups.setdefault(feature_group(n), []).append(j)
    drops = []
    for g, idx in groups.items():
        xp = x.copy()
        for j in idx:
            xp[0, j] = ref["healthy"].get(names[j], xp[0, j])
        drops.append((g, float(p0 - model.predict_proba(xp)[0][classes.index(target)])))
    drops.sort(key=lambda t: -t[1])
    return [dict(kode=g, teks=GROUP_TEXT[g], kontribusi_pct=int(round(d * 100))) for g, d in drops[:top] if d >= min_drop]


def render_explanation(rgb, mask, L, boxes, reasons, healthy=False):
    """Gambar anotasi: area yang terkait alasan utama diwarnai, bercak dikotak. Daun sehat: gambar polos."""
    from PIL import Image, ImageDraw
    a = np.asarray(rgb, dtype=np.uint8).copy()
    if healthy:
        return Image.fromarray(a)
    colors = dict(putih=(80, 160, 255), gelap=(230, 0, 230), coklat=(255, 140, 0), kuning=(255, 230, 0),
                  beda_warna=(255, 60, 60), lubang=(255, 0, 0))
    layers = [GROUP_LAYER[r["kode"]] for r in reasons] or ["beda_warna"]
    for lay in dict.fromkeys(layers):
        if lay not in colors or lay == "lubang" or lay not in L:     # tekstur & tepi hilang tidak diwarnai (terlalu ramai/menyesatkan)
            continue
        sel = L[lay]
        if sel.any():
            a[sel] = (0.45 * a[sel] + 0.55 * np.array(colors[lay])).astype(np.uint8)
    im = Image.fromarray(a)
    d = ImageDraw.Draw(im)
    for b in sorted(boxes, key=lambda b: -b["area"])[:60]:
        col = (255, 255, 0) if b["jenis"] == "bintik" else (255, 60, 60)
        d.rectangle([b["x0"] - 2, b["y0"] - 2, b["x1"] + 2, b["y1"] + 2], outline=col, width=2)
    if "lubang" in layers:
        from scipy import ndimage
        lb, n = ndimage.label(L["lubang"])
        for sl in ndimage.find_objects(lb):
            if sl is not None:
                d.rectangle([sl[1].start - 3, sl[0].start - 3, sl[1].stop + 3, sl[0].stop + 3], outline=colors["lubang"], width=3)
    return im


def image_to_b64(im):
    import base64, io
    buf = io.BytesIO(); im.save(buf, "PNG"); return base64.b64encode(buf.getvalue()).decode()


def decide(proba, classes, thr_conf=0.60, thr_unk=0.40):
    """Aturan status dari design.md 7.1. Kembalikan (status, label_teratas, confidence)."""
    i = int(np.argmax(proba))
    lab, c = classes[i], float(proba[i])
    if lab == "_lainnya" or c < thr_unk:
        return "unknown", lab, c
    if c < thr_conf:
        return "uncertain", lab, c
    return "confident", lab, c


class Scanner:
    def __init__(self, models_dir="models", info_path="disease_info.json"):
        self.models_dir = Path(models_dir)
        self.info = json.loads(Path(info_path).read_text(encoding="utf-8"))
        self._models = {}

    def _load(self, crop):
        if crop not in self._models:
            d = self.models_dir / crop
            cfg = json.loads((d / "config.json").read_text(encoding="utf-8"))
            if cfg["prep_version"] != leafprep.PREP_VERSION or cfg["feature_version"] != features.FEATURE_VERSION:
                raise RuntimeError(f"versi tidak cocok untuk {crop}: model dilatih dengan prep {cfg['prep_version']} / "
                                   f"fitur {cfg['feature_version']}, kode sekarang {leafprep.PREP_VERSION} / {features.FEATURE_VERSION}")
            ref_p = d / "explain_ref.json"
            cfg["_explain_ref"] = json.loads(ref_p.read_text(encoding="utf-8")) if ref_p.exists() else {}
            self._models[crop] = (joblib.load(d / "model.joblib"), cfg)
        return self._models[crop]

    def _entry(self, crop, label):
        if label in ("_lainnya", "tak_terdeteksi"):
            return self.info["umum"]["tak_terdeteksi"]
        return self.info["penyakit"][crop][label]

    def scan(self, image, crop, scan_id=None, foto_url=None, now=None, with_explain=False, return_image=False):
        """with_explain: tambahkan 'ciri_terdeteksi', 'alasan_model', dan 'gambar_anotasi' (PNG base64).
        return_image: kembalikan juga objek PIL anotasi di kunci '_gambar_pil' (untuk notebook)."""
        model, cfg = self._load(crop)
        base = dict(scan_id=scan_id, tanggal_scan=(now or datetime.now(WIB)).isoformat(timespec="seconds"),
                    tanaman=crop, foto_url=foto_url,
                    model=dict(versi=cfg["model_version"], prep_version=cfg["prep_version"], feature_version=cfg["feature_version"]))
        rgb, mask, q, reasons = leafprep.preprocess(image)
        if reasons:
            return dict(base, status="invalid_image", status_label=STATUS_LABEL["invalid_image"], confidence=None,
                        confidence_pct=None, hasil=None, kandidat=[],
                        alasan=reasons, alasan_teks=[leafprep.REASON_TEXT[r] for r in reasons],
                        penanganan=["Foto ulang satu daun di atas kertas atau background polos, dengan cahaya terang",
                                    "Pastikan seluruh daun masuk ke dalam foto"],
                        rekomendasi_obat=[], catatan_keamanan_umum=[], anjuran_konsultasi=None,
                        peringatan=[], saran_foto_ulang=True)

        warn_codes = photo_warnings(rgb, mask, q)
        peringatan = [dict(kode=k, pesan=WARN_TEXT[k]) for k in warn_codes]
        h = features.handmade(rgb, mask)
        x = np.array([[h[k] for k in cfg["feature_names"]]], dtype=np.float32)
        proba = model.predict_proba(x)[0]
        classes = list(model.classes_)
        status, lab, c = decide(proba, classes, cfg["thr_confident"], cfg["thr_unknown"])

        top = np.argsort(proba)[::-1][:3]
        kandidat = [dict(label=classes[i], nama_awam=self._entry(crop, classes[i])["nama_awam"],
                         confidence_pct=int(round(proba[i] * 100))) for i in top if classes[i] != "_lainnya"]

        if status == "unknown":
            e = self._entry(crop, "tak_terdeteksi")
            hasil = dict(label="tak_terdeteksi", is_healthy=False, nama_awam=e["nama_awam"], nama_ilmiah=None, penyebab=None,
                         keterangan=f"Daun tampak bermasalah, tapi polanya tidak cocok dengan penyakit {crop} yang dikenali sistem.")
            penanganan, obat = e["penanganan"], []
        else:
            e = self._entry(crop, lab)
            healthy = lab == "healthy"
            nama = e["nama_awam"] if status == "confident" else (
                "Kemungkinan sehat" if healthy else f"Kemungkinan: {e['nama_awam']}")
            if status == "confident":
                ket = (f"Tidak ditemukan gejala penyakit pada daun {crop}." if healthy
                       else f"Ciri {e['ciri'].lower()} pada daun {crop} cocok dengan {e['nama_awam']}.")
            elif healthy:
                ket = ("Daun kemungkinan sehat, tapi belum cukup yakin. "
                       "Coba foto ulang dengan cahaya terang untuk memastikan.")
            else:
                ket = (f"Gejala mirip {e['nama_awam']}, tapi belum cukup yakin. "
                       "Coba foto ulang dengan cahaya terang atau konsultasikan ke penyuluh.")
            hasil = dict(label=lab, is_healthy=healthy, nama_awam=nama,
                         nama_ilmiah=None if healthy else e["nama_ilmiah"],
                         penyebab=None if healthy else e["penyebab"], keterangan=ket)
            penanganan = e["penanganan"]
            obat = e["rekomendasi_obat"] if status == "confident" else []   # obat disembunyikan saat ragu

        umum = self.info["umum"]
        show_safety = bool(obat)
        extra = {}
        if with_explain:
            L, boxes = symptom_layers(rgb, mask)
            target = lab if lab != "_lainnya" else (kandidat[0]["label"] if kandidat else lab)
            reasons = explain_reasons(model, cfg, h, cfg.get("_explain_ref", {}), target)
            sehat = lab == "healthy" and status != "unknown"
            im = render_explanation(rgb, mask, L, boxes, reasons, healthy=sehat)
            extra = dict(ciri_terdeteksi=symptom_summary(L, boxes, mask, healthy=sehat), alasan_model=reasons, gambar_anotasi=image_to_b64(im))
            if return_image:
                extra["_gambar_pil"] = im
                extra["_cutout_pil"] = rgb
        return dict(base, **extra, status=status, status_label=STATUS_LABEL[status], confidence=round(c, 4),
                    confidence_pct=int(round(c * 100)), hasil=hasil, kandidat=kandidat,
                    penanganan=penanganan, rekomendasi_obat=obat,
                    catatan_keamanan_umum=umum["catatan_keamanan_umum"] if show_safety else [],
                    anjuran_konsultasi=umum["anjuran_konsultasi"],
                    peringatan=peringatan, saran_foto_ulang=bool(peringatan) or status in ("uncertain", "unknown"))
