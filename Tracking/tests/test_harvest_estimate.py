"""
Uji emas untuk harvest_estimate.py (design-tracking.md bagian 14).
Jalankan:  python test_harvest_estimate.py      (atau: pytest -q)
Setiap uji wajib lulus sebelum angka di dokumen dianggap benar.
"""
from datetime import date, timedelta

import harvest_estimate as he

P = {
    ("mango", "grafted"): he.CropProfile("mango", "grafted", 1095, 1460, 330, 400, 40, 13.0, 32.0, thermal_sensitivity=0.3),
    ("mango", "seed"): he.CropProfile("mango", "seed", 1825, 2920, 330, 400, 40, 13.0, 32.0, thermal_sensitivity=0.3),
    ("citrus", "grafted"): he.CropProfile("citrus", "grafted", 730, 1095, 150, 210, 20, 13.0, None, thermal_sensitivity=1.0),
    ("citrus", "seed"): he.CropProfile("citrus", "seed", 1825, 2555, 150, 210, 20, 13.0, None, thermal_sensitivity=1.0),
    ("tomato", "seed"): he.CropProfile("tomato", "seed", 90, 120, 7, 10, 1, 10.0, 30.0),
    ("tomato", "grafted"): he.CropProfile("tomato", "grafted", 80, 110, 7, 10, 1, 10.0, 30.0),
}
MANGO = P[("mango", "grafted")]
TOMATO = P[("tomato", "seed")]
D = date.fromisoformat


def const_weather(end_excl, days, tmax, tmin, forecast=3):
    """Cuaca konstan `days` hari sebelum end_excl + `forecast` hari prakiraan."""
    return {end_excl - timedelta(days=i): he.DayWeather(tmax, tmin) for i in range(-forecast + 1, days + 1)}


def ep(code, days, opened, resolved=None, i="e1", label="X"):
    return he.Episode(i, code, label, D(opened), D(resolved) if resolved else None, days)


# ---- T01 contoh design 8.5 tanpa cuaca ----
def test_t01_design_example_profile_only():
    e = he.estimate(MANGO, D("2021-08-01"), D("2026-11-08"), [D("2025-12-10")], {})
    assert (e.base_start, e.base_end) == (D("2026-11-05"), D("2027-01-14"))
    assert (e.start, e.end) == (D("2026-11-05"), D("2027-01-14"))
    assert e.weather_used is False and e.status == "harvest_window"


# ---- T02 antraknosa 14 hari ----
def test_t02_anthracnose_delay():
    eps = [ep("mango_anthracnose", 14, "2026-10-01", label="Antraknosa")]
    e = he.estimate(MANGO, D("2021-08-01"), D("2026-11-08"), [D("2025-12-10")], {}, eps)
    assert (e.start, e.end, e.delay_days) == (D("2026-11-19"), D("2027-01-28"), 14)
    assert e.status == "estimated"


# ---- T03 batas 60 hari per siklus ----
def test_t03_delay_cap():
    eps = [ep("citrus_greening", 30, "2026-02-01", i="a"), ep("mango_die_back", 21, "2026-03-01", i="b"),
           ep("mango_anthracnose", 14, "2026-04-01", i="c")]
    e = he.estimate(MANGO, D("2021-08-01"), D("2026-11-08"), [D("2025-12-10")], {}, eps)
    assert e.delay_days == 60


# ---- T04 episode yang sudah sembuh SEBELUM siklus berjalan tidak dihitung ----
def test_t04_old_episode_not_counted():
    eps = [ep("mango_anthracnose", 14, "2025-09-01", "2025-11-01")]
    e = he.estimate(MANGO, D("2021-08-01"), D("2026-11-08"), [D("2025-12-10")], {}, eps)
    assert e.delay_days == 0


# ---- T05 cuaca = cuaca acuan -> hasil sama persis dengan profil ----
def test_t05_reference_weather_no_shift():
    today = D("2026-11-08")
    w = const_weather(today, 40, 32, 23)
    e = he.estimate(MANGO, D("2021-08-01"), today, [D("2025-12-10")], w)
    assert e.weather_used and abs(e.rate - 1.0) < 1e-9 and e.tolerance == 0.0
    assert (e.weather_shift_start, e.weather_shift_end) == (0, 0)


# ---- T06 dataran tinggi dingin -> laju dijepit 0,75 -> mundur ----
def test_t06_cool_highland_slower():
    today = D("2026-06-01")
    w = const_weather(today, 40, 26, 17)        # g = 8.5, q = 8.5/14.5, r = 1 + 0.3*(q-1)
    e = he.estimate(MANGO, D("2021-08-01"), today, [D("2026-01-10")], w)
    assert abs(e.rate - (1 + 0.3 * (8.5 / 14.5 - 1))) < 1e-9
    assert e.weather_shift_start > 0 and e.weather_shift_end > 0


# ---- T07 tomat dihitung dari tanggal tanam (design 8.4) ----
def test_t07_tomato_from_planted():
    e = he.estimate(TOMATO, D("2026-08-05"), D("2026-09-10"), [], {})
    assert (e.start, e.end) == (D("2026-11-03"), D("2026-12-03"))   # tanam 5 Agt + 90 / +120
    assert he.lifecycle_phase(TOMATO, D("2026-08-05"), D("2026-09-10"), 0) == "juvenile"


# ---- T08 tomat setelah panen: siklus 7-10 hari ----
def test_t08_tomato_next_pick():
    e = he.estimate(TOMATO, D("2026-08-05"), D("2026-11-10"), [D("2026-11-05"), D("2026-11-08")], {})
    assert (e.start, e.end) == (D("2026-11-15"), D("2026-11-18")) and e.cycle_kind == "next_harvest"


# ---- T09 lewat masa produktif -> next_harvest null ----
def test_t09_productive_ending():
    e = he.estimate(TOMATO, D("2025-12-01"), D("2026-11-28"), [D("2026-11-26")], {})
    assert e.start is None and e.to_api() is None and e.status == "productive_ending"


# ---- T10 overdue ----
def test_t10_overdue():
    e = he.estimate(MANGO, D("2021-08-01"), D("2027-02-01"), [D("2025-12-10")], {})
    assert e.is_overdue and e.status == "overdue"


# ---- T11 kualitas panen ----
def test_t11_quality_thresholds():
    q = he.quality_from_pct
    assert [q(19.9), q(20), q(69.9), q(70), q(100), q(100.1)] == \
        ["gagal", "kurang_optimal", "kurang_optimal", "normal", "normal", "panen_raya"]
    assert he.success_pct(26.0, "mango") == 86.7            # design 9.2: kg / EXPECTED_YIELD_KG[jenis]
    assert he.success_pct(None, "mango") is None


# ---- T12 status akhir ----
def test_t12_outcome():
    assert he.outcome("productive_period_over", 0) == "completed"
    assert he.outcome("cut_down", 10) == "ended_early"
    assert he.outcome("disease", 0) == "failed"
    assert he.validate_end("disease", [], "", None, ["citrus_greening"]) == "disease_or_note_required"
    assert he.validate_end("productive_period_over", [], None, None, []) == "system_only_reason"


# ---- T13 notifikasi memakai baseline, bukan snapshot kemarin ----
def test_t13_change_baseline():
    cs = D("2025-12-10")
    base = (cs, D("2026-11-05"), D("2027-01-14"))
    s1 = (cs, D("2026-11-06"), D("2027-01-14"))
    assert he.change_check(base, s1, False) == (False, False)          # geser 1 hari
    s2 = (cs, D("2026-11-07"), D("2027-01-14"))
    assert he.change_check(base, s2, False) == (True, True)            # total 2 hari -> notifikasi
    assert he.change_check(base, s2, True) == (True, False)            # aksi pengguna -> baseline baru saja
    assert he.change_check(base, (D("2026-11-20"), s2[1], s2[2]), False) == (True, False)  # siklus baru


# ---- T14 varietas -> komoditas ----
def test_t14_variety():
    al = {"arumanis": ("mango", "Arumanis"), "harum manis": ("mango", "Arumanis"),
          "siam pontianak": ("citrus", "Siam Pontianak"), "servo": ("tomato", "Servo F1")}
    assert he.commodity_from_variety("Harum Manis", al) == ("mango", "Arumanis")
    assert he.commodity_from_variety("Jeruk Siam Pontianak super", al) == ("citrus", "Siam Pontianak")
    assert he.commodity_from_variety("tomat cherry", al) == ("tomato", None)
    try:
        he.commodity_from_variety("durian", al)
        assert False
    except ValueError as x:
        assert str(x) == "unknown_variety"


# ---- T15 pratinjau keterlambatan ----
def test_t15_delay_preview():
    counted = [ep("mango_anthracnose", 14, "2026-10-01")]
    assert he.delay_preview("mango_anthracnose", 14, counted) == 0
    assert he.delay_preview("mango_die_back", 21, counted) == 21
    assert he.delay_preview("x", 30, [ep("a", 30, "2026-10-01"), ep("b", 25, "2026-10-01", i="2")]) == 5


# ---- T16 irigasi ----
def test_t16_irrigation():
    assert he.next_watering_on("every_3_5_days", D("2026-11-06")) == D("2026-11-09")
    assert he.next_watering_on("never", D("2026-11-06")) is None
    assert he.irrigation_advice("daily", 12.0, 30)["action"] == "skip_today"
    a = he.irrigation_advice("weekly", 0.0, 35)
    assert a["action"] == "increase" and a["suggested_schedule"] == "every_3_5_days"
    assert he.irrigation_advice("never", None, None)["weather_used"] is False


# ---- T17 BMKG harian ----
def test_t17_aggregate():
    sl = [{"local_date": D("2025-10-13"), "t": t, "hu": 80, "tp": p}
          for t, p in zip([25, 26, 29, 30, 29, 27, 26, 25], [0, 0, 0, 2.7, 3.5, 0, 0, 0])]
    sl += [{"local_date": D("2025-10-12"), "t": t, "hu": 70, "tp": 0.1} for t in [32, 30, 28]]
    a = he.aggregate_daily(sl)
    assert (a[D("2025-10-13")]["tmax_c"], a[D("2025-10-13")]["tmin_c"], a[D("2025-10-13")]["rain_mm"]) == (30, 25, 6.2)
    assert a[D("2025-10-12")]["valid"] is False


# ---- T18 toleransi melebar saat 7 hari terakhir menyimpang ----
def test_t18_tolerance_widens():
    today = D("2026-06-01")
    w = const_weather(today, 40, 32, 23)
    for i in range(1, 8):                         # 7 hari terakhir lebih dingin
        w[today - timedelta(days=i)] = he.DayWeather(29, 21)
    e = he.estimate(MANGO, D("2021-08-01"), today, [D("2026-01-10")], w)
    assert 0.0 < e.tolerance <= 0.30
    assert (e.end - e.start) > (e.base_end - e.base_start)       # rentang melebar


def test_t06b_rate_clamp():
    today = D("2026-06-01")
    w = const_weather(today, 40, 24, 15)        # jeruk k=1: g = 6.5, q = 0.448 -> dijepit 0.75
    e = he.estimate(P[("citrus", "grafted")], D("2023-01-10"), today, [D("2026-03-01")], w)
    assert abs(e.rate - 0.75) < 1e-9


def test_t19_plant_code_and_productive_until():
    assert he.plant_code("tomato", 7) == "TMT-007"
    assert he.productive_until(D("2024-02-29"), TOMATO) == D("2025-02-28")


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    ok = 0
    for i, (n, f) in enumerate(tests, 1):
        bar = "#" * int(30 * i / len(tests))
        try:
            f()
            ok += 1
            res = "LULUS"
        except AssertionError as ex:
            res = f"GAGAL {ex!r}"
        print(f"[{bar:<30}] {i:>2}/{len(tests)} {n}: {res}")
    print(f"\n{ok}/{len(tests)} uji lulus")
    raise SystemExit(0 if ok == len(tests) else 1)
