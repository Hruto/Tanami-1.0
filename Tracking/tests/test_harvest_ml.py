"""
Uji emas untuk harvest_ml.py dan normal iklim kelurahan (design-tracking.md bagian 20.8).
Jalankan:  python test_harvest_ml.py   (atau pytest -q)
"""
import math
from datetime import date, timedelta

import harvest_estimate as he
import harvest_ml as ml
from test_harvest_estimate import P

D = date.fromisoformat
MANGO, TOMATO = P[("mango", "grafted")], P[("tomato", "seed")]


def cycles(pid, start, gaps, planted="2015-01-01", registered="2018-01-01", weather=None, normal=None):
    d, hs = D(start), [D(start)]
    for g in gaps:
        d = d + timedelta(days=g)
        hs.append(d)
    return ml.PlantHistory(pid, "mango", "grafted", D(planted), D(registered), hs, weather or {}, normal)


# ---- M01 tanpa data -> None (rumus pakai profil); prior persis = rentang profil ----
def test_m01_no_data_equals_profile():
    assert ml.predict_window(MANGO, "cycle", [], {}) is None
    mu0, t2, o2, s2 = ml.prior_from_profile(330, 400)
    sd = math.sqrt(t2 + o2 + s2)
    assert abs(math.exp(mu0 - 1.6449 * sd) - 330) < 0.5 and abs(math.exp(mu0 + 1.6449 * sd) - 400) < 0.5


# ---- M02 banyak tanaman konsisten 350 hari -> rentang menyempit di sekitar 350 ----
def test_m02_group_learns():
    obs = []
    for i in range(20):
        obs += ml.extract_observations(cycles(f"p{i}", "2018-01-01", [350, 350, 350]), MANGO)
    g = ml.fit_groups(obs, P)
    w = ml.predict_window(MANGO, "cycle", [], g)
    assert abs(w.p50 - 350) < 3 and (w.B - w.A) < (400 - 330)


# ---- M03 data pohon sendiri menggeser prediksinya ----
def test_m03_own_history_personalizes():
    obs = []
    for i in range(10):
        obs += ml.extract_observations(cycles(f"p{i}", "2018-01-01", [360, 360]), MANGO)
    me = ml.extract_observations(cycles("me", "2018-01-01", [335, 335, 335, 335]), MANGO)
    g = ml.fit_groups(obs + me, P)
    assert ml.predict_window(MANGO, "cycle", me, g).p50 < ml.predict_window(MANGO, "cycle", [], g).p50


# ---- M04 panen pertama hanya diakui bila tanaman didaftarkan saat juvenile ----
def test_m04_first_harvest_derived():
    young = ml.PlantHistory("y", "mango", "grafted", D("2022-01-01"), D("2022-02-01"), [D("2025-06-01")])
    old = ml.PlantHistory("o", "mango", "grafted", D("2010-01-01"), D("2026-01-01"), [D("2026-03-01")])
    assert ml.first_harvest_known(young, MANGO) and not ml.first_harvest_known(old, MANGO)
    o = ml.extract_observations(young, MANGO)
    assert [x.kind for x in o] == ["first_harvest"] and o[0].cal_days == (D("2025-06-01") - D("2022-01-01")).days


# ---- M05 jeda tidak masuk akal dibuang ----
def test_m05_outlier_gap_dropped():
    o = ml.extract_observations(cycles("x", "2018-01-01", [100, 350, 900]), MANGO)
    assert [x.cal_days for x in o] == [350]


# ---- M06 tomat: siklus tidak dipelajari, panen pertama ya ----
def test_m06_tomato_first_only():
    h = ml.PlantHistory("t", "tomato", "seed", D("2026-08-05"), D("2026-08-05"), [D("2026-11-10"), D("2026-11-17")])
    o = ml.extract_observations(h, TOMATO)
    assert [x.kind for x in o] == ["first_harvest"] and o[0].cal_days == 97
    assert ml.predict_window(TOMATO, "cycle", o, {}) is None


# ---- M07 normal iklim dari data BMKG tersimpan ----
def test_m07_climate_normal():
    w = {D("2026-01-01") + timedelta(days=i): he.DayWeather(28, 19) for i in range(20)}
    n = he.climate_normal(w)
    assert (n.tmax_c, n.tmin_c) == (28, 19)
    assert he.climate_normal(dict(list(w.items())[:5])) is None              # < 14 hari
    e0 = he.estimate(TOMATO, D("2026-08-05"), D("2026-09-10"), [], {})
    e1 = he.estimate(TOMATO, D("2026-08-05"), D("2026-09-10"), [], {}, normal=n)
    assert e1.start > e0.start and e1.climate_used


# ---- M08 durasi di tempat sejuk dinormalkan ke hari-standar ----
def test_m08_standard_days_normalize():
    cool = he.DayWeather(27, 18)
    lo = ml.extract_observations(cycles("lo", "2018-01-01", [360]), MANGO)[0]
    hi = ml.extract_observations(cycles("hi", "2018-01-01", [360], normal=cool), MANGO)[0]
    assert abs(lo.std_days - 360) < 1e-6 and hi.std_days < lo.std_days


# ---- M09 jendela ML dipakai rumus ----
def test_m09_window_override():
    e = he.estimate(MANGO, D("2021-08-01"), D("2026-06-01"), [D("2025-12-10")], {}, window=(345.0, 365.0, "bayes"))
    assert (e.base_start, e.base_end, e.window_method) == (D("2026-11-20"), D("2026-12-10"), "bayes")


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
