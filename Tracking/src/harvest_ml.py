"""
Tanami - harvest_ml.py
Lapisan pembelajaran untuk perkiraan panen (design-tracking.md bagian 20).

Rumus (harvest_estimate.py) tetap jadi fondasi. Modul ini hanya mengganti RENTANG DASAR (A, B)
dengan rentang yang dipelajari dari tanggal panen nyata; lapisan cuaca dan penyakit tetap berjalan.

  Tahap 1  profile   : A, B dari crop_profiles (tanpa data)
  Tahap 2  bayes     : partial pooling hierarkis (kelompok tanaman sejenis -> tanaman itu sendiri)
  Tahap 3  survival  : XGBoost AFT dengan sensor kanan (train_survival.py), dipakai bila model aktif

Data latih hanya dari input yang sudah ada di design.md: planted_at (Tambah Tanaman) dan
harvested_at (Catat Panen). Tidak ada input tambahan.

Semua durasi dihitung dalam HARI-STANDAR (Σ r_d, R9a) supaya efek suhu tidak dihitung dua kali.
Hanya pustaka standar + harvest_estimate.py (Tahap 3 butuh numpy + xgboost, lihat train_survival.py).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Sequence, Tuple

import harvest_estimate as he

ML_SETTINGS = {
    "z90": 1.6449,                  # rentang = kuantil 5%-95% (sama dengan arti rentang profil)
    "var_split_group": 0.50,        # porsi variansi profil: antar-kelompok (tau^2)
    "var_split_plant": 0.25,        # antar-tanaman dalam kelompok (omega^2)
    "var_split_noise": 0.25,        # antar-siklus dalam tanaman yang sama (sigma^2)
    "cycle_min_ratio": 0.5,         # durasi < 0.5 x min profil -> dibuang (salah input)
    "cycle_max_ratio": 1.6,         # durasi > 1,6 x maks profil -> dibuang (ada panen yang tidak dicatat)
}
LEARN_CYCLE = {"mango": True, "citrus": True, "tomato": False}   # tomat dicatat per minggu: jedanya bukan biologi


# --------------------------------------------------------------------------
# Struktur data
# --------------------------------------------------------------------------
@dataclass
class PlantHistory:
    plant_id: str
    commodity: str
    material: str                     # bibit efektif (other sudah diganti default)
    planted_at: date
    registered_on: date               # tanggal tanaman didaftarkan (plants.created_at, lokal)
    harvests: List[date]
    weather: Dict[date, he.DayWeather] = field(default_factory=dict)
    normal: Optional[he.DayWeather] = None


@dataclass(frozen=True)
class DurationObs:
    plant_id: str
    kind: str                         # first_harvest | cycle
    group: Tuple[str, str, str]       # (commodity, material, kind)
    std_days: float                   # durasi dalam hari-standar
    cal_days: int


@dataclass
class GroupPosterior:
    mean: float                       # rata-rata log hari-standar kelompok
    var: float                        # ketidakpastian rata-rata itu
    n_plants: int
    n_obs: int


@dataclass
class Window:
    A: float
    B: float
    method: str
    p50: float
    n_group_plants: int
    n_own: int


# --------------------------------------------------------------------------
# Prior dari profil
# --------------------------------------------------------------------------
def profile_window(profile: he.CropProfile, kind: str) -> Tuple[float, float]:
    if kind == "first_harvest":
        return profile.first_harvest_min_days, profile.first_harvest_max_days
    return profile.harvest_cycle_min_days, profile.harvest_cycle_max_days


def prior_from_profile(A: float, B: float, s: dict = ML_SETTINGS) -> Tuple[float, float, float, float]:
    """(mu0, tau2, omega2, sigma2) dalam skala log.
    Rentang profil [A, B] dianggap interval 90%, sehingga tanpa data rentang prediksi = rentang profil persis."""
    mu0 = (math.log(A) + math.log(B)) / 2
    V = ((math.log(B) - math.log(A)) / (2 * s["z90"])) ** 2
    return mu0, V * s["var_split_group"], V * s["var_split_plant"], V * s["var_split_noise"]


# --------------------------------------------------------------------------
# Ekstraksi observasi durasi (dalam hari-standar)
# --------------------------------------------------------------------------
def first_harvest_known(h: PlantHistory, profile: he.CropProfile) -> bool:
    """Panen ke-1 dianggap panen pertama pohon itu bila tanaman didaftarkan saat masih juvenile
    (belum mencapai umur mulai berbuah) dan panen itu dicatat setelah didaftarkan.
    Diturunkan dari data yang ada, tanpa input tambahan."""
    if not h.harvests:
        return False
    juvenile_at_reg = (h.registered_on - h.planted_at).days < profile.first_harvest_min_days
    return juvenile_at_reg and min(h.harvests) >= h.registered_on


def extract_observations(h: PlantHistory, profile: he.CropProfile, s: dict = ML_SETTINGS) -> List[DurationObs]:
    out: List[DurationObs] = []
    hs = sorted(h.harvests)

    def std(a: date, b: date) -> float:
        return he.dev_between(profile, a, b, h.weather, h.normal)

    fmin, fmax = profile.first_harvest_min_days, profile.first_harvest_max_days
    if first_harvest_known(h, profile) and \
            s["cycle_min_ratio"] * fmin <= (hs[0] - h.planted_at).days <= s["cycle_max_ratio"] * fmax:
        out.append(DurationObs(h.plant_id, "first_harvest", (h.commodity, h.material, "first_harvest"),
                               std(h.planted_at, hs[0]), (hs[0] - h.planted_at).days))

    if LEARN_CYCLE.get(h.commodity, False):
        cmin, cmax = profile.harvest_cycle_min_days, profile.harvest_cycle_max_days
        for a, b in zip(hs, hs[1:]):
            gap = (b - a).days
            if gap < s["cycle_min_ratio"] * cmin or gap > s["cycle_max_ratio"] * cmax:
                continue
            out.append(DurationObs(h.plant_id, "cycle", (h.commodity, h.material, "cycle"), std(a, b), gap))
    return out


# --------------------------------------------------------------------------
# Tahap 2 - Bayesian hierarkis (normal-normal, skala log)
# --------------------------------------------------------------------------
def _plant_summary(obs: Sequence[DurationObs], sigma2: float) -> Tuple[float, float]:
    """Rata-rata log untuk satu tanaman, dan variansinya (sigma^2 / n)."""
    m = sum(math.log(o.std_days) for o in obs) / len(obs)
    return m, sigma2 / len(obs)


def fit_groups(all_obs: Sequence[DurationObs], profiles: Dict[Tuple[str, str], he.CropProfile],
               s: dict = ML_SETTINGS) -> Dict[Tuple[str, str, str], GroupPosterior]:
    """Posterior rata-rata kelompok dari semua tanaman di kelompok itu (partial pooling)."""
    by_group: Dict[tuple, Dict[str, List[DurationObs]]] = {}
    for o in all_obs:
        by_group.setdefault(o.group, {}).setdefault(o.plant_id, []).append(o)
    post = {}
    for g, plants in by_group.items():
        prof = profiles[(g[0], g[1])]
        mu0, tau2, omega2, sigma2 = prior_from_profile(*profile_window(prof, g[2]), s)
        prec, num = 1.0 / tau2, mu0 / tau2
        for pobs in plants.values():
            m, v = _plant_summary(pobs, sigma2)
            prec += 1.0 / (v + omega2)
            num += m / (v + omega2)
        post[g] = GroupPosterior(num / prec, 1.0 / prec, len(plants), sum(len(v) for v in plants.values()))
    return post


def predict_window(profile: he.CropProfile, kind: str, own_obs: Sequence[DurationObs],
                   groups: Dict[tuple, GroupPosterior], s: dict = ML_SETTINGS) -> Optional[Window]:
    """Rentang 90% durasi berikutnya (hari-standar). None bila belum ada data sama sekali (pakai profil)."""
    if kind == "cycle" and not LEARN_CYCLE.get(profile.commodity_code, False):
        return None
    A, B = profile_window(profile, kind)
    mu0, tau2, omega2, sigma2 = prior_from_profile(A, B, s)
    g = groups.get((profile.commodity_code, profile.planting_material, kind))
    m_p, v_p = (g.mean, g.var + omega2) if g is not None else (mu0, tau2 + omega2)
    own = [o for o in own_obs if o.kind == kind]
    if kind == "cycle" and own:                       # panen pertama hanya sekali per tanaman
        m_o, v_o = _plant_summary(own, sigma2)
        prec = 1.0 / v_p + 1.0 / v_o
        m_p = (m_p / v_p + m_o / v_o) / prec
        v_p = 1.0 / prec
    if g is None and not own:
        return None
    sd = math.sqrt(v_p + sigma2)
    z = s["z90"]
    return Window(math.exp(m_p - z * sd), math.exp(m_p + z * sd), "bayes", math.exp(m_p),
                  g.n_plants if g else 0, len(own) if kind == "cycle" else 0)


# --------------------------------------------------------------------------
# Tahap 3 - fitur untuk model survival (dipakai train_survival.py dan saat prediksi)
# Semua fitur berasal dari input design.md atau data turunan (BMKG, catatan perawatan, episode).
# --------------------------------------------------------------------------
FEATURES = [
    "is_mango", "is_citrus", "is_tomato", "is_seed", "is_first_harvest",
    "normal_tmean_c", "log_quantity", "log_prof_A", "log_prof_B",
    "irrigation_interval", "fert_per_30d", "pest_per_30d", "disease_delay_days",
    "start_month_sin", "start_month_cos",
]
IRR_DAYS = {"daily": 1, "every_3_5_days": 4, "weekly": 7, "never": 30}


def feature_row(commodity: str, material: str, kind: str, normal: Optional[he.DayWeather], quantity: int,
                profile: he.CropProfile, irrigation: str, fert_count: int, pest_count: int,
                disease_delay: int, interval_start: date, interval_days: int) -> Dict[str, float]:
    A, B = profile_window(profile, kind)
    per30 = 30.0 / max(interval_days, 1)
    ang = 2 * math.pi * (interval_start.month - 1) / 12
    tmean = (normal.tmax_c + normal.tmin_c) / 2 if normal else (profile.tmax_ref_c + profile.tmin_ref_c) / 2
    return {
        "is_mango": float(commodity == "mango"), "is_citrus": float(commodity == "citrus"),
        "is_tomato": float(commodity == "tomato"), "is_seed": float(material == "seed"),
        "is_first_harvest": float(kind == "first_harvest"), "normal_tmean_c": float(tmean),
        "log_quantity": math.log(max(quantity, 1)),
        "log_prof_A": math.log(A), "log_prof_B": math.log(B),
        "irrigation_interval": float(IRR_DAYS.get(irrigation, 4)),
        "fert_per_30d": fert_count * per30, "pest_per_30d": pest_count * per30,
        "disease_delay_days": float(disease_delay),
        "start_month_sin": math.sin(ang), "start_month_cos": math.cos(ang),
    }


def survival_window(model, meta: dict, row: Dict[str, float]) -> Window:
    """Kuantil 5%-95% dari model AFT (distribusi normal pada log waktu)."""
    import numpy as np
    import xgboost as xgb
    x = np.array([[row[f] for f in meta["features"]]], dtype=np.float32)
    mu = float(model.predict(xgb.DMatrix(x, feature_names=meta["features"]), output_margin=True)[0])
    sd, z = meta["sigma"], ML_SETTINGS["z90"]
    return Window(math.exp(mu - z * sd), math.exp(mu + z * sd), "survival", math.exp(mu), -1, -1)
