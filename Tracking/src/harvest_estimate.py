"""
Tanami - harvest_estimate.py
Modul hitung MURNI untuk fitur Tracking Tanaman (design-tracking.md bagian 9).

Tidak ada ML. Semua keluaran berasal dari rumus:
  R1  kode tanaman                    R9   rentang setelah cuaca
  R2  komoditas dari varietas         R10  keterlambatan penyakit (design 8.5)
  R3  pilih profil tanaman            R11  rentang akhir + overdue + potong masa produktif
  R4  umur, jangkar, akhir produktif  R12  persen menuju panen
  R5  fase                            R13  deteksi perubahan + notifikasi
  R6  rentang dasar (design 8.4)      R14  nomor panen, success_pct, kualitas
  R7  laju suhu harian (GDD relatif)  R15  status akhir (design 8.6)
  R8  laju rata-rata + toleransi      R16  jadwal siram + saran irigasi
                                      R17  ringkas cuaca BMKG 3 jam -> harian

Modul ini tidak menyentuh database. Backend memanggilnya dengan data yang sudah
dibaca; hasilnya dipakai untuk respons API dan disimpan oleh job harian.
Hanya pustaka standar Python 3.9+.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------
# Konstanta [USULAN] - di produksi dibaca dari tabel tracking_settings
# --------------------------------------------------------------------------
DEFAULT_SETTINGS = {
    "max_delay_days_per_cycle": 60,     # design 8.4
    "rate_window_days": 28,             # jendela laju rata-rata
    "rate_recent_days": 7,              # jendela laju terbaru (untuk toleransi)
    "min_weather_days": 7,              # minimal hari cuaca valid agar faktor suhu dipakai
    "rate_clamp_low": 0.75,             # batas bawah laju rata-rata
    "rate_clamp_high": 1.25,            # batas atas laju rata-rata
    "tolerance_min": 0.0,               # toleransi saat cuaca stabil
    "tolerance_max": 0.30,              # toleransi maksimum
    "forecast_days": 3,                 # BMKG memberi 3 hari
    "min_slots_per_day": 6,             # dari 8 slot 3-jam; kurang dari ini = hari parsial
    "notify_shift_days": 2,             # ambang notifikasi perubahan
    "horizon_days": 3650,               # batas iterasi proyeksi
    "rain_skip_mm": 5.0,                # saran irigasi: tunda siram bila hujan 24 jam >= ini
    "heat_tmax_c": 33.0,                # saran irigasi: tambah siram bila Tmax >= ini dan kering
    "normal_min_days": 14,              # minimal hari BMKG valid tersimpan agar normal iklim kelurahan dibuat
}

# Hasil harapan per catatan panen, per jenis (design 9.2: success_pct = quantity_kg / EXPECTED_YIELD_KG[commodity] x 100)
# [USULAN] sumber: lihat design-tracking.md bagian 8
EXPECTED_YIELD_KG = {"mango": 30.0, "citrus": 45.0, "tomato": 0.1}

PREFIX = {"mango": "MGA", "citrus": "JRK", "tomato": "TMT"}
DEFAULT_MATERIAL = {"mango": "grafted", "citrus": "grafted", "tomato": "seed"}
IRRIGATION_INTERVAL = {"daily": 1, "every_3_5_days": 3, "weekly": 7, "never": None}
IRRIGATION_ORDER = ["never", "weekly", "every_3_5_days", "daily"]


# --------------------------------------------------------------------------
# Struktur data
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class CropProfile:
    commodity_code: str
    planting_material: str
    first_harvest_min_days: int
    first_harvest_max_days: int
    harvest_cycle_min_days: int
    harvest_cycle_max_days: int
    productive_years: int
    tbase_c: float
    tupper_c: Optional[float]
    tmax_ref_c: float = 32.0
    tmin_ref_c: float = 23.0
    thermal_sensitivity: float = 1.0   # k: bagian siklus yang digerakkan suhu (0..1)


@dataclass(frozen=True)
class DayWeather:
    tmax_c: float
    tmin_c: float
    valid: bool = True                 # False bila slot < min_slots_per_day


@dataclass(frozen=True)
class Episode:
    id: str
    disease_code: str
    label: str
    opened_at: date
    resolved_at: Optional[date]
    delay_days: int

    @property
    def status(self) -> str:
        return "open" if self.resolved_at is None else "resolved"


@dataclass
class Estimate:
    status: str                         # estimated | harvest_window | overdue | productive_ending | ended
    cycle_start: date
    cycle_kind: str                     # first_harvest | next_harvest
    base_start: date
    base_end: date
    weather_used: bool
    weather_shift_start: int
    weather_shift_end: int
    rate: float
    rate_recent: Optional[float]
    tolerance: float
    weather_days_used: int
    forecast_days_used: int
    delay_days: int
    delays: List[dict]
    start: Optional[date]
    end: Optional[date]
    is_overdue: bool
    progress_pct: int
    dev_elapsed: float                  # E: hari-standar yang sudah dilalui
    notes: List[str] = field(default_factory=list)
    window_method: str = "profile"      # profile | bayes | survival  (sumber A,B)
    climate_used: bool = False          # hari tanpa BMKG memakai normal iklim kelurahan (R7b)

    def to_api(self) -> Optional[dict]:
        """Bentuk next_harvest di API (kunci lama design 10.5 dipertahankan)."""
        if self.start is None:
            return None
        return {
            "base_start": self.base_start.isoformat(),
            "base_end": self.base_end.isoformat(),
            "weather": {
                "used": self.weather_used,
                "shift_start_days": self.weather_shift_start,
                "shift_end_days": self.weather_shift_end,
                "rate": round(self.rate, 3),
                "tolerance": round(self.tolerance, 3),
                "days_used": self.weather_days_used,
                "forecast_days_used": self.forecast_days_used,
            },
            "delay_days": self.delay_days,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "delays": self.delays,
            "is_overdue": self.is_overdue,
            "is_estimate": True,
            "status": self.status,
            "window_method": self.window_method,
            "progress_pct": self.progress_pct,
            "notes": self.notes,
        }


# --------------------------------------------------------------------------
# R1 - kode tanaman
# --------------------------------------------------------------------------
def plant_code(commodity_code: str, seq: int) -> str:
    """MGA-001. seq = nomor urut per pengguna per jenis, mulai 1, tidak dipakai ulang."""
    return f"{PREFIX[commodity_code]}-{seq:03d}"


# --------------------------------------------------------------------------
# R2 - komoditas dari varietas (teks bebas)
# --------------------------------------------------------------------------
def normalize(text: str) -> str:
    t = text.lower().strip()
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


COMMODITY_KEYWORDS = {
    "mango": ["mangga", "mango"],
    "citrus": ["jeruk", "citrus", "lemon", "limau"],
    "tomato": ["tomat", "tomato"],
}


def commodity_from_variety(variety: str, aliases: Dict[str, Tuple[str, Optional[str]]]) -> Tuple[str, Optional[str]]:
    """
    aliases: {alias_ternormalisasi: (commodity_code, variety_canonical)}
    Urutan: (1) alias persis, (2) alias terpanjang yang muncul sebagai kata utuh,
    (3) kata kunci jenis. Gagal -> ValueError('unknown_variety').
    """
    n = normalize(variety)
    if not n:
        raise ValueError("unknown_variety")
    if n in aliases:
        return aliases[n]
    hits = [(len(a), v) for a, v in aliases.items() if re.search(rf"\b{re.escape(a)}\b", n)]
    if hits:
        hits.sort(key=lambda x: -x[0])
        return hits[0][1]
    found = {c for c, kws in COMMODITY_KEYWORDS.items() for k in kws if re.search(rf"\b{k}\b", n)}
    if len(found) == 1:
        return (found.pop(), None)
    raise ValueError("unknown_variety")


# --------------------------------------------------------------------------
# R3 - pilih profil
# --------------------------------------------------------------------------
def effective_material(commodity_code: str, material: str) -> str:
    return DEFAULT_MATERIAL[commodity_code] if material == "other" else material


def pick_profile(profiles: Dict[Tuple[str, str], CropProfile], commodity_code: str, material: str) -> CropProfile:
    return profiles[(commodity_code, effective_material(commodity_code, material))]


# --------------------------------------------------------------------------
# R4 - umur, jangkar, akhir masa produktif
# --------------------------------------------------------------------------
def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 Feb -> 28 Feb
        return d.replace(year=d.year + years, day=28)


def age_days(planted_at: date, today: date, ended_on: Optional[date] = None) -> int:
    """design 8.2: selisih hari planted_at sampai hari ini, atau tanggal pengakhiran bila sudah diakhiri."""
    return ((ended_on or today) - planted_at).days


def productive_until(planted_at: date, profile: CropProfile) -> date:
    return add_years(planted_at, profile.productive_years)


# --------------------------------------------------------------------------
# R5 - fase
# --------------------------------------------------------------------------
def lifecycle_phase(profile: CropProfile, anchor: date, today: date, harvest_count: int) -> str:
    if harvest_count > 0 or (today - anchor).days >= profile.first_harvest_min_days:
        return "productive"
    return "juvenile"


# --------------------------------------------------------------------------
# R6 - rentang dasar
# --------------------------------------------------------------------------
def base_window(profile: CropProfile, anchor: date, last_harvest: Optional[date]) -> Tuple[date, int, int, str]:
    """Mengembalikan (cycle_start, A, B, jenis). A,B = hari-standar dari cycle_start."""
    if last_harvest is None:
        return anchor, profile.first_harvest_min_days, profile.first_harvest_max_days, "first_harvest"
    return last_harvest, profile.harvest_cycle_min_days, profile.harvest_cycle_max_days, "next_harvest"


# --------------------------------------------------------------------------
# R7 - laju suhu harian
# --------------------------------------------------------------------------
def gdd(tmax: float, tmin: float, tbase: float, tupper: Optional[float]) -> float:
    """Derajat-hari: g = max(0, (min(Tmax, Tupper) + Tmin)/2 - Tbase)."""
    if tupper is not None:
        tmax = min(tmax, tupper)
    return max(0.0, (tmax + tmin) / 2.0 - tbase)


def gdd_ref(profile: CropProfile) -> float:
    return gdd(profile.tmax_ref_c, profile.tmin_ref_c, profile.tbase_c, profile.tupper_c)


def raw_rate(w: DayWeather, profile: CropProfile) -> float:
    """q_d = g(hari itu) / g_ref. q=1 berarti hari itu sama hangatnya dengan hari acuan profil."""
    return gdd(w.tmax_c, w.tmin_c, profile.tbase_c, profile.tupper_c) / gdd_ref(profile)


def daily_rate(w: DayWeather, profile: CropProfile) -> float:
    """r_d = 1 + k*(q_d - 1). k = kepekaan suhu komoditas; k=0 -> cuaca tidak berpengaruh."""
    return 1.0 + profile.thermal_sensitivity * (raw_rate(w, profile) - 1.0)


# --------------------------------------------------------------------------
# R7b - normal iklim kelurahan (perkiraan cuaca untuk hari tanpa data BMKG)
# --------------------------------------------------------------------------
def climate_normal(weather: Dict[date, DayWeather], min_days: int = 14) -> Optional[DayWeather]:
    """Rata-rata Tmax/Tmin semua hari BMKG valid yang tersimpan untuk kelurahan itu.
    Dipakai sebagai perkiraan cuaca hari-hari sebelum aplikasi mulai menyimpan data. None bila data < min_days."""
    v = [w for w in weather.values() if w.valid]
    if len(v) < min_days:
        return None
    return DayWeather(sum(w.tmax_c for w in v) / len(v), sum(w.tmin_c for w in v) / len(v), True)


def normal_rate(profile: CropProfile, normal: Optional[DayWeather]) -> Optional[float]:
    if normal is None:
        return None
    return clamp(daily_rate(normal, profile), DEFAULT_SETTINGS["rate_clamp_low"], DEFAULT_SETTINGS["rate_clamp_high"])


def dev_between(profile: CropProfile, start: date, end_excl: date, weather: Dict[date, DayWeather],
                normal: Optional[DayWeather] = None) -> float:
    """Σ r_d dari start sampai end_excl-1 (hari-standar). Prioritas: BMKG valid > normal iklim > 1.
    Dipakai ML untuk mengubah durasi kalender yang teramati menjadi durasi hari-standar."""
    norm = normal_rate(profile, normal)
    tot, d = 0.0, start
    while d < end_excl:
        w = weather.get(d)
        tot += daily_rate(w, profile) if (w is not None and w.valid) else (norm if norm is not None else 1.0)
        d += timedelta(days=1)
    return tot


# --------------------------------------------------------------------------
# R8 - laju rata-rata dan toleransi
# --------------------------------------------------------------------------
def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def mean_rate(weather: Dict[date, DayWeather], profile: CropProfile, start: date, end_excl: date) -> Tuple[Optional[float], int]:
    rs = []
    d = start
    while d < end_excl:
        w = weather.get(d)
        if w is not None and w.valid:
            rs.append(daily_rate(w, profile))
        d += timedelta(days=1)
    return (sum(rs) / len(rs) if rs else None), len(rs)


# --------------------------------------------------------------------------
# R9-R12 - perkiraan lengkap
# --------------------------------------------------------------------------
def _days_to_accumulate(remaining: float, today: date, future_rate, mult: float, horizon: int) -> int:
    """Jumlah hari n (mulai hari ini) hingga Σ r_d·mult >= remaining. Tanggal = today + n."""
    if remaining <= 0:
        return 0
    acc, n = 0.0, 0
    while acc < remaining - 1e-9 and n < horizon:
        acc += max(0.0, future_rate(today + timedelta(days=n))) * mult
        n += 1
    return n


def estimate(
    profile: CropProfile,
    planted_at: date,
    today: date,
    harvest_dates: Sequence[date],
    weather: Dict[date, DayWeather],
    episodes: Sequence[Episode] = (),
    settings: Optional[dict] = None,
    normal: Optional[DayWeather] = None,
    window: Optional[Tuple[float, float, str]] = None,
) -> Estimate:
    """window = (A, B, metode) dari harvest_ml (hari-standar) untuk menggantikan rentang profil.
    normal: normal iklim kelurahan (R7b); bila diisi, hari tanpa data BMKG memakai normal ini, bukan hari acuan."""
    s = {**DEFAULT_SETTINGS, **(settings or {})}
    harvest_dates = sorted(harvest_dates)
    last = harvest_dates[-1] if harvest_dates else None
    anchor = planted_at                                   # design 8.4: cycle_start awal = planted_at
    p_until = productive_until(planted_at, profile)
    cycle_start, A, B, kind = base_window(profile, anchor, last)
    method = "profile"
    if window is not None:
        A, B, method = float(window[0]), float(window[1]), window[2]
    base_start = cycle_start + timedelta(days=int(round(A)))
    base_end = cycle_start + timedelta(days=int(round(B)))
    notes: List[str] = []
    climate = normal is not None
    r_norm = normal_rate(profile, normal) if climate else 1.0

    # ---- R8: laju rata-rata 28 hari dan 7 hari ----
    W, W7 = s["rate_window_days"], s["rate_recent_days"]
    r28, n28 = mean_rate(weather, profile, today - timedelta(days=W), today)
    r7, _ = mean_rate(weather, profile, today - timedelta(days=W7), today)
    weather_used = r28 is not None and n28 >= s["min_weather_days"]
    if weather_used:
        r_bar = clamp(r28, s["rate_clamp_low"], s["rate_clamp_high"])
        tol = s["tolerance_min"] if r7 is None else clamp(
            s["tolerance_min"] + abs(r7 - r28) / r28, s["tolerance_min"], s["tolerance_max"])
    else:
        r_bar, tol = r_norm, 0.0
        notes.append(f"Data cuaca baru {n28} hari (butuh {s['min_weather_days']}); "
                     + ("memakai rata-rata cuaca kelurahan yang tersimpan." if climate else "perkiraan memakai profil saja."))

    # ---- R9a: perkembangan yang sudah dilalui (E) ----
    def past_rate(d: date) -> float:
        w = weather.get(d)
        if weather_used and w is not None and w.valid:
            return daily_rate(w, profile)
        return r_norm                    # tanpa data: normal iklim kelurahan (atau 1 = hari acuan bila belum ada normal)
    E, cum, cross_A, cross_B = 0.0, [], None, None
    d = cycle_start
    while d < today:
        E += past_rate(d)
        d += timedelta(days=1)
        if cross_A is None and E >= A - 1e-9:
            cross_A = d
        if cross_B is None and E >= B - 1e-9:
            cross_B = d

    # ---- R9b: proyeksi ke depan ----
    fc_days = 0
    def future_rate(d: date) -> float:
        w = weather.get(d)
        if weather_used and w is not None and w.valid and (d - today).days < s["forecast_days"]:
            return daily_rate(w, profile)
        return r_bar
    if weather_used:
        fc_days = sum(1 for i in range(s["forecast_days"])
                      if (w := weather.get(today + timedelta(days=i))) is not None and w.valid)
    H = s["horizon_days"]
    w_start = cross_A if cross_A else today + timedelta(days=_days_to_accumulate(A - E, today, future_rate, 1 + tol, H))
    w_end = cross_B if cross_B else today + timedelta(days=_days_to_accumulate(B - E, today, future_rate, 1 - tol, H))
    if not weather_used and not climate:  # tanpa cuaca sama sekali: tepat sama dengan design 8.4
        w_start, w_end = base_start, base_end

    # ---- R10: keterlambatan penyakit (dihitung per siklus, dibatasi) ----
    counted = [e for e in episodes if e.opened_at <= today and (e.resolved_at is None or e.resolved_at >= cycle_start)]
    raw = sum(e.delay_days for e in counted)
    D = min(raw, s["max_delay_days_per_cycle"])
    if raw > D:
        notes.append(f"Keterlambatan penyakit dibatasi {D} hari per siklus.")
    delays = [{"episode_id": e.id, "disease_code": e.disease_code, "label": e.label,
               "days": e.delay_days, "status": e.status} for e in counted]

    # ---- R11: rentang akhir ----
    start, end = w_start + timedelta(days=D), w_end + timedelta(days=D)
    status = "estimated"
    if start > p_until:
        start = end = None
        status = "productive_ending"
        notes.append("Masa produktif hampir habis.")
    else:
        if end > p_until:
            end = p_until
        if today > end:
            status = "overdue"
        elif today >= start:
            status = "harvest_window"
    is_overdue = status == "overdue"

    # ---- R12: persen menuju panen (menuju awal jendela) ----
    denom = A + D
    progress = 100 if denom <= 0 else int(min(100, math.floor(100 * E / denom)))

    return Estimate(
        status=status, cycle_start=cycle_start, cycle_kind=kind,
        base_start=base_start, base_end=base_end, weather_used=weather_used,
        weather_shift_start=(w_start - base_start).days, weather_shift_end=(w_end - base_end).days,
        rate=r_bar, rate_recent=r7, tolerance=tol, weather_days_used=n28 if weather_used else 0,
        forecast_days_used=fc_days, delay_days=D, delays=delays, start=start, end=end,
        is_overdue=is_overdue, progress_pct=progress, dev_elapsed=round(E, 2), notes=notes,
        window_method=method, climate_used=climate,
    )


# --------------------------------------------------------------------------
# R10b - pratinjau keterlambatan sebelum konfirmasi (design 10.6 delay_preview_days)
# --------------------------------------------------------------------------
def delay_preview(disease_code: str, harvest_delay_days: int, counted: Sequence[Episode], cap: int = 60) -> int:
    if any(e.disease_code == disease_code for e in counted):
        return 0
    used = min(sum(e.delay_days for e in counted), cap)
    return max(0, min(harvest_delay_days, cap - used))


# --------------------------------------------------------------------------
# R13 - deteksi perubahan dan notifikasi
# --------------------------------------------------------------------------
def change_check(baseline: Optional[Tuple[date, date, date]], new: Tuple[date, date, date],
                 user_caused: bool, threshold: int = 2) -> Tuple[bool, bool]:
    """
    baseline/new = (cycle_start, start, end). Mengembalikan (simpan_snapshot_baru_sebagai_baseline, kirim_notifikasi).
    - Siklus baru atau perubahan karena aksi pengguna -> baseline baru, tanpa notifikasi.
    - Selain itu, notifikasi bila |Δstart| atau |Δend| >= threshold dibanding BASELINE (bukan snapshot kemarin),
      agar geser 1 hari berkali-kali tetap terdeteksi.
    """
    if baseline is None or baseline[0] != new[0] or user_caused:
        return True, False
    ds, de = abs((new[1] - baseline[1]).days), abs((new[2] - baseline[2]).days)
    if max(ds, de) >= threshold:
        return True, True
    return False, False


# --------------------------------------------------------------------------
# R14 - panen: nomor, success_pct, kualitas
# --------------------------------------------------------------------------
QUALITY_LABEL = {"gagal": "Gagal Panen", "kurang_optimal": "Kurang Optimal",
                 "normal": "Panen Normal", "panen_raya": "Panen Raya"}


def resequence(harvest_dates: Sequence[date]) -> List[int]:
    """Nomor panen ke-n setelah diurutkan tanggal (dipakai saat catatan diubah/dihapus)."""
    order = sorted(range(len(harvest_dates)), key=lambda i: harvest_dates[i])
    seq = [0] * len(harvest_dates)
    for n, i in enumerate(order, start=1):
        seq[i] = n
    return seq


def success_pct(quantity_kg: Optional[float], commodity_code: str) -> Optional[float]:
    """design 9.2: quantity_kg / EXPECTED_YIELD_KG[commodity] x 100."""
    exp = EXPECTED_YIELD_KG.get(commodity_code)
    if quantity_kg is None or not exp:
        return None
    return round(100.0 * quantity_kg / exp, 1)


def quality_from_pct(p: Optional[float]) -> Optional[str]:
    if p is None:
        return None
    if p < 20:
        return "gagal"
    if p < 70:
        return "kurang_optimal"
    if p <= 100:
        return "normal"
    return "panen_raya"


def validate_harvest_date(d: date, planted_at: date, today: date, previous: Optional[date]) -> Optional[str]:
    if d < planted_at:
        return "before_planted"
    if d > today:
        return "future_date"
    if previous is not None and d < previous:
        return "before_previous_harvest"
    return None


# --------------------------------------------------------------------------
# R15 - status akhir
# --------------------------------------------------------------------------
def outcome(end_reason: str, harvest_count: int) -> str:
    if end_reason == "productive_period_over":
        return "completed"
    return "ended_early" if harvest_count >= 1 else "failed"


def validate_end(reason: str, disease_codes: Sequence[str], cause_note: Optional[str], note: Optional[str],
                 allowed_disease_codes: Iterable[str], from_client: bool = True) -> Optional[str]:
    if reason == "productive_period_over" and from_client:
        return "system_only_reason"
    if reason == "disease":
        allowed = set(allowed_disease_codes)
        if any(c not in allowed for c in disease_codes):
            return "disease_not_for_commodity"
        if not disease_codes and not (cause_note or "").strip():
            return "disease_or_note_required"
    if reason == "other" and not (note or "").strip():
        return "note_required"
    return None


# --------------------------------------------------------------------------
# R16 - irigasi
# --------------------------------------------------------------------------
def next_watering_on(schedule: str, last_watered: date) -> Optional[date]:
    iv = IRRIGATION_INTERVAL[schedule]
    return None if iv is None else last_watered + timedelta(days=iv)


def irrigation_advice(schedule: str, rain_next_24h_mm: Optional[float],
                      tmax_next_24h_c: Optional[float], settings: Optional[dict] = None) -> dict:
    """Saran saja; pengguna boleh menimpa (design 9.2 irrigation_changes). weather_used = prakiraan BMKG dipakai."""
    s = {**DEFAULT_SETTINGS, **(settings or {})}
    if rain_next_24h_mm is None:
        return {"action": "keep", "suggested_schedule": schedule, "weather_used": False,
                "reason": "Data cuaca tidak tersedia."}
    if rain_next_24h_mm >= s["rain_skip_mm"]:
        return {"action": "skip_today", "suggested_schedule": schedule, "weather_used": True,
                "reason": f"Hujan diperkirakan {rain_next_24h_mm:g} mm dalam 24 jam; penyiraman bisa ditunda."}
    if tmax_next_24h_c is not None and tmax_next_24h_c >= s["heat_tmax_c"] and rain_next_24h_mm < 1.0:
        i = IRRIGATION_ORDER.index(schedule)
        sug = IRRIGATION_ORDER[min(i + 1, len(IRRIGATION_ORDER) - 1)]
        return {"action": "increase" if sug != schedule else "keep", "suggested_schedule": sug, "weather_used": True,
                "reason": f"Panas ({tmax_next_24h_c:g} C) dan kering; pertimbangkan siram lebih sering."}
    return {"action": "keep", "suggested_schedule": schedule, "weather_used": True, "reason": "Cuaca normal."}


# --------------------------------------------------------------------------
# R17 - ringkas BMKG 3 jam -> harian
# --------------------------------------------------------------------------
def aggregate_daily(slots: Iterable[dict], min_slots: int = 6) -> Dict[date, dict]:
    """
    slots: [{local_date: date, t: int, hu: int, tp: float|None}], sudah dipilih analysis_date terbaru per waktu.
    Hasil per tanggal: tmax, tmin, tmean, rain_mm, hu_mean, slot_count, valid.
    """
    by: Dict[date, list] = {}
    for x in slots:
        by.setdefault(x["local_date"], []).append(x)
    out = {}
    for d, xs in by.items():
        ts = [x["t"] for x in xs]
        out[d] = {
            "tmax_c": max(ts), "tmin_c": min(ts), "tmean_c": round(sum(ts) / len(ts), 2),
            "rain_mm": round(sum((x.get("tp") or 0.0) for x in xs), 1),
            "hu_mean": round(sum(x["hu"] for x in xs) / len(xs), 1),
            "slot_count": len(xs), "valid": len(xs) >= min_slots,
        }
    return out
