"""features: ekstraksi fitur bersama untuk training (notebook) dan backend (aplikasi).

Input: hasil leafprep.cutout -> rgb 512x512 (background hitam) + mask 512x512.
Output: satu vektor = fitur handmade (bernama) + embedding EfficientNet-B0 (1280).

Aturan: kalau ada yang diubah di sini, naikkan FEATURE_VERSION dan ekstraksi ulang.
"""
import numpy as np
from PIL import Image
from scipy import ndimage
from skimage.color import rgb2lab, rgb2hsv
from skimage.feature import local_binary_pattern, graycomatrix, graycoprops
from skimage.measure import label, regionprops

FEATURE_VERSION = "1.0"
TEX_SIZE = 256        # tekstur dihitung di 256 supaya cepat (bentuk & warna tetap 512)
EMB_SIZE = 224        # input EfficientNet-B0
LESION_DE = 18.0      # jarak warna (Delta E Lab) dari warna dominan daun untuk dianggap lesi
SPOT_SMALL = 150      # luas (piksel di 512) batas bercak kecil
HUE_BINS = 12
LBP_P, LBP_R = 8, 1
GLCM_LEVELS = 32


def _stats(prefix, v):
    if v.size == 0:
        v = np.zeros(1)
    p = np.percentile(v, [10, 50, 90])
    return {f"{prefix}_mean": v.mean(), f"{prefix}_std": v.std(),
            f"{prefix}_p10": p[0], f"{prefix}_p50": p[1], f"{prefix}_p90": p[2]}


def color_features(rgb, m):
    f = {}
    px = rgb[m].astype(np.float32) / 255.0
    lab = rgb2lab(px[None])[0]
    hsv = rgb2hsv(px[None])[0]
    for i, n in enumerate("Lab"):
        f.update(_stats(f"lab_{n}", lab[:, i]))
    for i, n in enumerate("hsv"):
        f.update(_stats(f"hsv_{n}", hsv[:, i]))
    h, s, v = hsv[:, 0] * 360, hsv[:, 1], hsv[:, 2]
    chroma = s > 0.15
    hist, _ = np.histogram(h[chroma], bins=HUE_BINS, range=(0, 360))
    hist = hist / max(chroma.sum(), 1)
    f.update({f"hue_bin{i:02d}": x for i, x in enumerate(hist)})
    n = max(len(px), 1)
    f["frac_green"] = float(((h >= 70) & (h < 170) & chroma & (v > 0.2)).sum() / n)
    f["frac_yellow"] = float(((h >= 40) & (h < 70) & chroma & (v > 0.35)).sum() / n)
    f["frac_brown"] = float((((h < 40) | (h >= 340)) & chroma & (v > 0.15) & (v < 0.65)).sum() / n)
    f["frac_orange_red"] = float((((h < 40) | (h >= 340)) & chroma & (v >= 0.65)).sum() / n)
    f["frac_dark"] = float((v < 0.18).sum() / n)            # jelaga, bercak hitam
    f["frac_whitish"] = float(((s < 0.15) & (v > 0.6)).sum() / n)  # embun tepung, leafminer
    return f, lab


def lesion_features(rgb, m, lab_px):
    """Lesi = piksel daun yang warnanya jauh dari warna dominan daun."""
    f = {}
    lab_full = np.zeros(m.shape + (3,), np.float32)
    lab_full[m] = lab_px
    ref = np.median(lab_px, axis=0)
    de = np.zeros(m.shape, np.float32)
    de[m] = np.linalg.norm(lab_px - ref, axis=1)
    les = (de > LESION_DE) & m
    les = ndimage.binary_opening(les, iterations=1)
    area = max(int(m.sum()), 1)
    f["les_frac"] = les.sum() / area
    f["de_mean"] = float(de[m].mean())
    f["de_p90"] = float(np.percentile(de[m], 90))
    lab_les, n = ndimage.label(les)
    sizes = np.bincount(lab_les.ravel())[1:] if n else np.zeros(0)
    f["les_count_per_mpx"] = n / area * 1e4          # jumlah lesi per 10 ribu piksel daun
    f["les_small_frac"] = float((sizes < SPOT_SMALL).sum() / max(n, 1))
    f["les_size_mean"] = float(sizes.mean() / area) if n else 0.0
    f["les_size_max"] = float(sizes.max() / area) if n else 0.0
    for i, c in enumerate("Lab"):
        f[f"les_{c}_mean"] = float(lab_full[les][:, i].mean()) if les.any() else float(ref[i])
        f[f"leaf_{c}_ref"] = float(ref[i])
    # halo: cincin 4 px di sekitar lesi, seberapa kuning dibanding daun
    ring = ndimage.binary_dilation(les, iterations=4) & ~les & m
    f["halo_b_minus_leaf"] = float(lab_full[ring][:, 2].mean() - ref[2]) if ring.any() else 0.0
    f["halo_L_minus_leaf"] = float(lab_full[ring][:, 0].mean() - ref[0]) if ring.any() else 0.0
    return f


def texture_features(rgb, m):
    f = {}
    g = np.asarray(Image.fromarray(rgb).convert("L").resize((TEX_SIZE, TEX_SIZE), Image.BILINEAR))
    mm = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize((TEX_SIZE, TEX_SIZE), Image.NEAREST)) > 127
    inner = ndimage.binary_erosion(mm, iterations=2)
    lbp = local_binary_pattern(g, LBP_P, LBP_R, method="uniform")
    hist, _ = np.histogram(lbp[inner], bins=LBP_P + 2, range=(0, LBP_P + 2))
    hist = hist / max(inner.sum(), 1)
    f.update({f"lbp_{i}": x for i, x in enumerate(hist)})
    q = (g.astype(np.float32) / 256 * (GLCM_LEVELS - 1)).astype(np.uint8) + 1
    q[~inner] = 0                                       # level 0 = di luar daun, dibuang
    gl = graycomatrix(q, distances=[1, 3], angles=[0, np.pi / 4, np.pi / 2, 3 * np.pi / 4],
                      levels=GLCM_LEVELS + 1, symmetric=True, normed=False).astype(np.float64)
    gl[0, :, :, :] = 0
    gl[:, 0, :, :] = 0
    gl /= np.maximum(gl.sum(axis=(0, 1), keepdims=True), 1)
    for prop in ("contrast", "homogeneity", "energy", "correlation", "dissimilarity"):
        v = graycoprops(gl, prop)                       # (distances, angles)
        f[f"glcm_{prop}_d1"] = float(v[0].mean())
        f[f"glcm_{prop}_d3"] = float(v[1].mean())
    lap = ndimage.laplace(g.astype(np.float32))
    f["edge_density"] = float(np.abs(lap[inner]).mean()) if inner.any() else 0.0
    return f


def shape_features(m):
    f = {}
    props = regionprops(label(m.astype(np.uint8)))
    if not props:
        return {k: 0.0 for k in ("solidity", "extent", "eccentricity", "aspect", "circularity",
                                 "convexity", "hole_count", "hole_frac", "fill_frac")}
    r = max(props, key=lambda p: p.area)
    f["solidity"] = r.solidity
    f["extent"] = r.extent
    f["eccentricity"] = r.eccentricity
    f["aspect"] = r.axis_minor_length / max(r.axis_major_length, 1)
    f["circularity"] = 4 * np.pi * r.area / max(r.perimeter ** 2, 1)
    hull = regionprops(r.image_convex.astype(np.uint8))[0]
    f["convexity"] = hull.perimeter / max(r.perimeter, 1)  # rendah = tepi bergerigi/terpotong
    filled = ndimage.binary_fill_holes(m)
    holes = filled & ~m
    _, nh = ndimage.label(holes)
    f["hole_count"] = nh
    f["hole_frac"] = holes.sum() / max(filled.sum(), 1)    # lubang: shot hole, dimakan hama
    f["fill_frac"] = m.sum() / m.size                       # seberapa penuh daun di kotak 512
    return f


def handmade(rgb, mask):
    """rgb: PIL/ndarray 512x512x3, mask: PIL/ndarray 512x512 (0/255). Kembalikan dict nama->nilai."""
    rgb = np.asarray(rgb, dtype=np.uint8)
    m = np.asarray(mask) > 127
    if m.sum() < 50:
        raise ValueError("mask kosong")
    f = {}
    cf, lab_px = color_features(rgb, m)
    f.update(cf)
    f.update(lesion_features(rgb, m, lab_px))
    f.update(texture_features(rgb, m))
    f.update(shape_features(m))
    return {k: float(v) for k, v in f.items()}


# ---------------- EfficientNet-B0 (beku, hanya ekstraksi) ----------------
_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)


def load_embedder(device=None):
    import torch, torchvision
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    w = torchvision.models.EfficientNet_B0_Weights.IMAGENET1K_V1
    net = torchvision.models.efficientnet_b0(weights=w)
    net.classifier = torch.nn.Identity()               # keluaran: 1280 setelah global average pooling
    net.eval().to(device)
    for p in net.parameters():
        p.requires_grad_(False)
    return net, device


def emb_input(rgb):
    """rgb 512 -> array float32 3x224x224 ternormalisasi (dipakai DataLoader dan backend)."""
    im = Image.fromarray(np.asarray(rgb, dtype=np.uint8)).resize((EMB_SIZE, EMB_SIZE), Image.BILINEAR)
    x = (np.asarray(im, np.float32) / 255.0 - _MEAN) / _STD
    return x.transpose(2, 0, 1).copy()


def embed(net, device, batch):
    """batch: tensor/ndarray Nx3x224x224 -> ndarray Nx1280 float32."""
    import torch
    with torch.no_grad():
        x = torch.as_tensor(batch).to(device, non_blocking=True)
        if device == "cuda":
            with torch.autocast("cuda", dtype=torch.float16):
                out = net(x)
        else:
            out = net(x)
    return out.float().cpu().numpy()


def extract_one(rgb, mask, net, device):
    """Satu pintu untuk backend: kembalikan (dict handmade, array emb 1280)."""
    h = handmade(rgb, mask)
    e = embed(net, device, emb_input(rgb)[None])[0]
    return h, e
