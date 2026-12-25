#!/usr/bin/env python3
"""
Tanami - tracking_job.py
Prototipe job harian fitur Tracking (design-tracking.md bagian 7 & 12) di atas SQLite.

Perintah:
  python tracking_job.py build    --db tanami_tracking.db              # skema + seed + data demo + cuaca sintetis
  python tracking_job.py run      --db tanami_tracking.db [--today YYYY-MM-DD]
  python tracking_job.py scenario --db tanami_tracking.db --name cold_week [--today ...]
  python tracking_job.py show     --db tanami_tracking.db [--today ...]   # cetak next_harvest semua tanaman (JSON)

Yang dilakukan `run` (urutan sama dengan job produksi):
  1. complete_productive_period : akhiri otomatis tanaman yang lewat productive_until (outcome completed)
  2. estimate_and_notify        : hitung perkiraan (harvest_estimate.py), simpan snapshot bila berubah,
                                  kirim 'harvest_estimate_changed' bila geser >= 2 hari dari baseline
  3. care_reminders             : watering, harvest_due, harvest_check, productive_ending, scan_followup

Hanya pustaka standar. Memakai tqdm bila terpasang; bila tidak, bar sederhana bawaan.
"""
import argparse
import json
import os
import random
import sqlite3
import sys
import uuid
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harvest_estimate as he  # noqa: E402
import harvest_ml as ml  # noqa: E402

MODEL_VERSION = "tracking-hybrid-v1.3"
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TODAY = date(2026, 11, 24)

try:
    from tqdm import tqdm as _tqdm

    def progress(it, desc):
        return _tqdm(list(it), desc=desc, ncols=80)
except ImportError:  # bar sederhana
    def progress(it, desc):
        items = list(it)
        n = len(items) or 1
        for i, x in enumerate(items, 1):
            bar = "#" * int(30 * i / n)
            print(f"\r{desc:<28} [{bar:<30}] {i}/{n}", end="", flush=True)
            yield x
        print()


def D(s):
    return date.fromisoformat(s[:10]) if s else None


def uid():
    return str(uuid.uuid4())


# ===================================================================
# Muat data referensi
# ===================================================================
def load_settings(con):
    s = dict(he.DEFAULT_SETTINGS)
    s.update({k: v for k, v in con.execute("SELECT key, value FROM tracking_settings")})
    for k in ("rate_window_days", "rate_recent_days", "min_weather_days", "forecast_days",
              "min_slots_per_day", "notify_shift_days", "max_delay_days_per_cycle", "harvest_due_days",
              "productive_ending_days", "scan_followup_days", "survival_min_events"):
        if k in s:
            s[k] = int(s[k])
    return s


def load_profiles(con):
    out = {}
    for r in con.execute("SELECT * FROM crop_profiles"):
        out[(r["commodity_code"], r["planting_material"])] = he.CropProfile(
            r["commodity_code"], r["planting_material"], r["first_harvest_min_days"], r["first_harvest_max_days"],
            r["harvest_cycle_min_days"], r["harvest_cycle_max_days"], r["productive_years"],
            r["tbase_c"], r["tupper_c"], r["tmax_ref_c"], r["tmin_ref_c"], r["thermal_sensitivity"])
    return out


def load_weather(con, adm4):
    return {D(r["local_date"]): he.DayWeather(r["tmax_c"], r["tmin_c"], bool(r["is_valid"]))
            for r in con.execute("SELECT * FROM weather_daily WHERE adm4_code = ?", (adm4,))}


def farm_weather(con, adm4, cache, settings):
    """Cuaca harian kelurahan + normal iklimnya (R7b: rata-rata semua hari BMKG tersimpan)."""
    if adm4 not in cache:
        wx = load_weather(con, adm4)
        cache[adm4] = (wx, he.climate_normal(wx, settings.get("normal_min_days", 14)))
    return cache[adm4]


def plant_context(con, p, today, profiles):
    prof = he.pick_profile(profiles, p["commodity_code"], p["planting_material"])
    harvests = [D(r[0]) for r in con.execute(
        "SELECT harvested_at FROM harvest_records WHERE plant_id = ? ORDER BY harvested_at", (p["id"],))]
    eps = [he.Episode(r["id"], r["disease_code"], r["name_id"], D(r["opened_at"]), D(r["resolved_at"]), r["delay_days"])
           for r in con.execute("""SELECT e.*, d.name_id FROM disease_episodes e JOIN diseases d ON d.code = e.disease_code
                                   WHERE e.plant_id = ?""", (p["id"],))]
    farm = con.execute("SELECT * FROM farms WHERE id = ?", (p["farm_id"],)).fetchone()
    return prof, harvests, eps, farm


# ===================================================================
# Lapisan ML (design-tracking 20): histori -> observasi -> kelompok -> rentang
# ===================================================================
def plant_history(con, p, profiles, wx_cache, settings):
    prof = he.pick_profile(profiles, p["commodity_code"], p["planting_material"])
    farm = con.execute("SELECT * FROM farms WHERE id = ?", (p["farm_id"],)).fetchone()
    wx, normal = farm_weather(con, farm["adm4_code"], wx_cache, settings)
    hs = [D(r[0]) for r in con.execute("SELECT harvested_at FROM harvest_records WHERE plant_id=? ORDER BY harvested_at",
                                       (p["id"],))]
    return prof, ml.PlantHistory(p["id"], p["commodity_code"], prof.planting_material, D(p["planted_at"]),
                                 D(p["created_at"]), hs, wx, normal)


def fit_ml(con, profiles, settings):
    """Dipanggil sekali per job: kumpulkan observasi dari SEMUA tanaman (termasuk yang sudah diakhiri)."""
    wx_cache, obs_by_plant, all_obs = {}, {}, []
    for p in con.execute("SELECT * FROM plants").fetchall():
        prof, h = plant_history(con, p, profiles, wx_cache, settings)
        o = ml.extract_observations(h, prof)
        obs_by_plant[p["id"]] = o
        all_obs += o
    groups = ml.fit_groups(all_obs, profiles)
    surv = None
    row = con.execute("SELECT * FROM ml_models WHERE kind='survival' AND status='active'").fetchone()
    if row is not None:
        import xgboost as xgb
        meta = json.load(open(os.path.join(row["path"], "meta.json")))
        model = xgb.Booster(model_file=os.path.join(row["path"], "model.json"))
        surv = (model, meta)
    return {"groups": groups, "obs": obs_by_plant, "wx": wx_cache, "surv": surv}


def ml_window(con, p, prof, ctx, today, normal):
    """Urutan: survival (bila model aktif) -> bayes (bila ada data) -> None (profil)."""
    hs = con.execute("SELECT harvested_at FROM harvest_records WHERE plant_id=? ORDER BY harvested_at", (p["id"],)).fetchall()
    kind = "cycle" if hs else "first_harvest"
    if kind == "cycle" and not ml.LEARN_CYCLE[p["commodity_code"]]:
        return None
    if ctx["surv"] is not None:
        start = D(hs[-1][0]) if hs else D(p["planted_at"])
        cnt = lambda a: con.execute("SELECT count(*) FROM care_logs WHERE plant_id=? AND action=? AND performed_at>=?",
                                    (p["id"], a, start.isoformat())).fetchone()[0]
        # keterlambatan penyakit tetap ditambahkan oleh rumus (R10), jadi fitur penyakit = 0 di sini
        row = ml.feature_row(p["commodity_code"], prof.planting_material, kind, normal, p["quantity"], prof,
                             p["irrigation_schedule"], cnt("fertilizing"), cnt("pest_control"), 0, start,
                             max((today - start).days, 1))
        w = ml.survival_window(ctx["surv"][0], ctx["surv"][1], row)
        return (w.A, w.B, "survival")
    w = ml.predict_window(prof, kind, ctx["obs"].get(p["id"], []), ctx["groups"])
    return None if w is None else (w.A, w.B, "bayes")


def compute(con, p, today, profiles, settings, ctx=None):
    prof, harvests, eps, farm = plant_context(con, p, today, profiles)
    wx, normal = farm_weather(con, farm["adm4_code"], ctx["wx"] if ctx else {}, settings)
    window = ml_window(con, p, prof, ctx, today, normal) if ctx is not None else None
    est = he.estimate(prof, D(p["planted_at"]), today, harvests, wx, eps, settings, normal=normal, window=window)
    return est, prof, harvests, eps, farm


# ===================================================================
# Pengingat
# ===================================================================
def add_reminder(con, user_id, plant_id, rtype, prio, title, body, dedupe, today, valid_days=7):
    cur = con.execute("""INSERT OR IGNORE INTO reminders
        (id,user_id,plant_id,reminder_type,priority,title,body,dedupe_key,valid_until,created_on)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
                      (uid(), user_id, plant_id, rtype, prio, title, body, dedupe,
                       (today + timedelta(days=valid_days)).isoformat(), today.isoformat()))
    return cur.rowcount


def fmt(d):
    bulan = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split()
    return f"{d.day} {bulan[d.month - 1]} {d.year}"


def user_of(con, p):
    return con.execute("SELECT user_id FROM farms WHERE id = ?", (p["farm_id"],)).fetchone()[0]


# ===================================================================
# Langkah 1: akhiri otomatis
# ===================================================================
def complete_productive_period(con, today):
    n = 0
    for p in con.execute("SELECT * FROM plants WHERE ended_at IS NULL AND productive_until <= ?",
                         (today.isoformat(),)).fetchall():
        hc = con.execute("SELECT count(*) FROM harvest_records WHERE plant_id = ?", (p["id"],)).fetchone()[0]
        con.execute("""UPDATE plants SET ended_at=?, end_reason='productive_period_over', outcome=? WHERE id=?""",
                    (today.isoformat() + "T00:00:00Z", he.outcome("productive_period_over", hc), p["id"]))
        con.execute("""UPDATE disease_episodes SET status='resolved', resolved_at=?, close_reason='tracking_ended'
                       WHERE plant_id=? AND status='open'""", (today.isoformat(), p["id"]))
        con.execute("UPDATE reminders SET status='dismissed' WHERE plant_id=? AND status='unread'", (p["id"],))
        add_reminder(con, user_of(con, p), p["id"], "tracking_completed", "normal", "Tracking selesai",
                     f"Tracking {p['code']} selesai. Lihat ringkasannya di Riwayat.",
                     f"tracking_completed:{p['id']}", today)
        n += 1
    return n


# ===================================================================
# Langkah 2: perkiraan + notifikasi perubahan
# ===================================================================
def last_snapshot(con, plant_id, baseline=False):
    q = "SELECT * FROM harvest_estimates WHERE plant_id = ? " + ("AND is_baseline = 1 " if baseline else "") + \
        "ORDER BY id DESC LIMIT 1"
    return con.execute(q, (plant_id,)).fetchone()


def save_snapshot(con, p, est, today, baseline, trigger, notified):
    con.execute("""INSERT INTO harvest_estimates
      (plant_id,computed_on,cycle_start,cycle_kind,base_start,base_end,weather_used,weather_shift_start,
       weather_shift_end,rate,tolerance,delay_days,start_date,end_date,status,progress_pct,is_baseline,trigger,
       notified,model_version,window_method) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (p["id"], today.isoformat(), est.cycle_start.isoformat(), est.cycle_kind, est.base_start.isoformat(),
                 est.base_end.isoformat(), int(est.weather_used), est.weather_shift_start, est.weather_shift_end,
                 round(est.rate, 4), round(est.tolerance, 4), est.delay_days,
                 est.start.isoformat() if est.start else None, est.end.isoformat() if est.end else None,
                 est.status, est.progress_pct, int(baseline), trigger, int(notified), MODEL_VERSION, est.window_method))


def record_user_action(con, plant_id, today, profiles, settings, ctx=None):
    """Dipanggil backend setelah aksi pengguna (catat panen, konfirmasi penyakit, ubah tanggal):
    perkiraan baru langsung jadi baseline, tanpa notifikasi."""
    p = con.execute("SELECT * FROM plants WHERE id = ?", (plant_id,)).fetchone()
    est = compute(con, p, today, profiles, settings, ctx)[0]
    if est.start:
        save_snapshot(con, p, est, today, True, "user_action", False)


def estimate_and_notify(con, today, profiles, settings, verbose=True, ctx=None):
    rows, notif = [], 0
    plants = con.execute("SELECT * FROM plants WHERE ended_at IS NULL ORDER BY code").fetchall()
    for p in progress(plants, "estimate_and_notify"):
        est = compute(con, p, today, profiles, settings, ctx)[0]
        rows.append((p, est))
        if est.start is None:
            continue
        base = last_snapshot(con, p["id"], baseline=True)
        latest = last_snapshot(con, p["id"])
        b = (D(base["cycle_start"]), D(base["start_date"]), D(base["end_date"])) if base else None
        new = (est.cycle_start, est.start, est.end)
        make_base, notify = he.change_check(b, new, user_caused=False, threshold=settings["notify_shift_days"])
        changed_vs_latest = latest is None or (latest["start_date"], latest["end_date"], latest["status"]) != \
            (est.start.isoformat(), est.end.isoformat(), est.status)
        if make_base or changed_vs_latest:
            trig = "first" if base is None else ("new_cycle" if b[0] != new[0] else "daily_job")
            save_snapshot(con, p, est, today, make_base, trig, notify)
        if notify:
            days_a, days_b = (est.start - today).days, (est.end - today).days
            sebab = []
            if base and est.weather_shift_start != base["weather_shift_start"] or \
                    base and est.weather_shift_end != base["weather_shift_end"]:
                sebab.append("cuaca")
            if base and est.delay_days != base["delay_days"]:
                sebab.append("penyakit")
            if base and (est.base_start.isoformat(), est.base_end.isoformat()) != (base["base_start"], base["base_end"]):
                sebab.append("data panen baru")
            body = (f"Perkiraan panen {p['code']} berubah karena {' dan '.join(sebab) or 'data baru'}: "
                    f"sebelumnya {fmt(b[1])} - {fmt(b[2])}, sekarang {fmt(est.start)} - {fmt(est.end)} "
                    f"({max(days_a, 0)}-{max(days_b, 0)} hari lagi).")
            notif += add_reminder(con, user_of(con, p), p["id"], "harvest_estimate_changed", "normal",
                                  "Perkiraan panen berubah", body,
                                  f"harvest_estimate_changed:{p['id']}:{today.isoformat()}", today)
    return rows, notif


# ===================================================================
# Langkah 3: pengingat perawatan dan panen
# ===================================================================
def care_reminders(con, today, rows, settings):
    n = 0
    for p, est in rows:
        uid_ = user_of(con, p)
        # watering
        lw = D(con.execute("SELECT last_watered_on FROM v_last_watered WHERE plant_id=?", (p["id"],)).fetchone()[0])
        nxt = he.next_watering_on(p["irrigation_schedule"], lw)
        if nxt and nxt <= today:
            n += add_reminder(con, uid_, p["id"], "watering", "normal", "Waktunya menyiram",
                              f"Waktunya menyiram {p['code']} {p['label']}.",
                              f"watering:{p['id']}:{today}", today, 1)
        if est.start is None:
            continue
        cs = est.cycle_start.isoformat()
        if est.start <= today + timedelta(days=settings["harvest_due_days"]) and today <= est.end:
            n += add_reminder(con, uid_, p["id"], "harvest_due", "normal", "Panen sudah dekat",
                              f"Perkiraan panen {p['code']} mulai {fmt(est.start)}. Sudah panen? Catat di aplikasi.",
                              f"harvest_due:{p['id']}:{cs}", today)
        if est.is_overdue:
            n += add_reminder(con, uid_, p["id"], "harvest_check", "low", "Cek catatan panen",
                              f"Belum ada catatan panen untuk {p['code']}. Sudah panen atau belum berbuah?",
                              f"harvest_check:{p['id']}:{cs}", today)
        pu = D(p["productive_until"])
        if (pu - today).days <= settings["productive_ending_days"]:
            n += add_reminder(con, uid_, p["id"], "productive_ending", "low", "Masa produktif hampir habis",
                              f"Masa produktif {p['code']} berakhir {fmt(pu)}. Setelah itu tracking selesai otomatis.",
                              f"productive_ending:{p['id']}", today, 30)
        # scan_followup
        for e in con.execute("""SELECT e.*, d.name_id FROM disease_episodes e JOIN diseases d ON d.code=e.disease_code
                                WHERE e.plant_id=? AND e.status='open'""", (p["id"],)):
            last_scan = con.execute("SELECT max(captured_at) FROM scans WHERE plant_id=?", (p["id"],)).fetchone()[0]
            if last_scan is None or (today - D(last_scan)).days >= settings["scan_followup_days"]:
                n += add_reminder(con, uid_, p["id"], "scan_followup", "normal", "Cek lagi daunnya",
                                  f"{e['name_id']} pada {p['code']} belum dicek lagi. Yuk foto daunnya.",
                                  f"scan_followup:{p['id']}:{today}", today, 1)
    return n


def run(con, today, verbose=True):
    profiles, settings = load_profiles(con), load_settings(con)
    ended = complete_productive_period(con, today)
    ctx = fit_ml(con, profiles, settings)
    rows, notif = estimate_and_notify(con, today, profiles, settings, ctx=ctx)
    care = care_reminders(con, today, rows, settings)
    con.commit()
    if verbose:
        print(f"\n== Job {today} | diakhiri otomatis: {ended} | notifikasi perubahan: {notif} | pengingat lain: {care}")
        print(f"{'Kode':8} {'Status':16} {'Dasar (metode)':34} {'Cuaca(+hari)':12} {'Sakit':5} {'Akhir':25} {'Hari lagi':10} {'%':>3}")
        for p, e in rows:
            if e.start is None:
                print(f"{p['code']:8} {e.status:16} -")
                continue
            print(f"{p['code']:8} {e.status:16} {e.base_start}..{e.base_end} {e.window_method:8} "
                  f"{e.weather_shift_start:+d}/{e.weather_shift_end:+d}{'':5} +{e.delay_days:<4} {e.start}..{e.end}  "
                  f"{max(0, (e.start - today).days)}-{max(0, (e.end - today).days):<6} {e.progress_pct:>3}")


# ===================================================================
# Build: skema + seed + demo + cuaca sintetis
# ===================================================================
JKT, COOL = "31.71.03.1001", "DEMO-KEBUN-SEJUK"   # kode kedua = dummy demo


def synth_weather(con, adm4, today, tmax, tmin, days_back=60, seed=1, override=None):
    """Membuat slot 3-jam sintetis (mengikuti bentuk respons BMKG) lalu meringkas ke weather_daily (R17)."""
    rnd = random.Random(seed)
    slots = []
    shape = [-0.9, -1.0, -0.4, 0.6, 1.0, 0.8, 0.0, -0.6]   # pola harian 01,04,...,22 WIB
    for i in range(-days_back, 3):
        d = today + timedelta(days=i)
        tx, tn = override.get(i, (tmax, tmin)) if override else (tmax, tmin)
        jitter = rnd.uniform(-1.0, 1.0)
        mid, amp = (tx + tn) / 2 + jitter, (tx - tn) / 2
        for k, f in enumerate(shape):
            t = round(mid + amp * f)
            ldt = datetime(d.year, d.month, d.day, 1 + 3 * k)
            tp = round(max(0.0, rnd.gauss(0.3, 1.5)), 1) if k in (4, 5, 6) else 0.0
            slots.append({"local_date": d, "t": t, "hu": rnd.randint(65, 92), "tp": tp,
                          "ldt": ldt, "utc": ldt - timedelta(hours=7)})
    con.execute("DELETE FROM weather_snapshots WHERE adm4_code=?", (adm4,))
    con.executemany("""INSERT INTO weather_snapshots (adm4_code,utc_datetime,local_datetime,local_date,analysis_date,
                       t,hu,tp,weather_desc) VALUES (?,?,?,?,?,?,?,?,?)""",
                    [(adm4, s["utc"].isoformat() + "Z", s["ldt"].isoformat(), s["local_date"].isoformat(),
                      (s["local_date"] - timedelta(days=1)).isoformat() + "T12:00:00Z", s["t"], s["hu"], s["tp"],
                      "Hujan Ringan" if s["tp"] > 0 else "Berawan") for s in slots])
    agg = he.aggregate_daily(slots)
    con.execute("DELETE FROM weather_daily WHERE adm4_code=?", (adm4,))
    con.executemany("INSERT INTO weather_daily VALUES (?,?,?,?,?,?,?,?,?)",
                    [(adm4, d.isoformat(), a["tmax_c"], a["tmin_c"], a["tmean_c"], a["rain_mm"], a["hu_mean"],
                      a["slot_count"], int(a["valid"])) for d, a in sorted(agg.items())])


def build(db, today):
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    con.executescript(open(os.path.join(HERE, "tracking_schema.sql"), encoding="utf-8").read())
    con.executescript(open(os.path.join(HERE, "tracking_seed.sql"), encoding="utf-8").read())
    profiles = load_profiles(con)
    aliases = {r[0]: (r[1], r[2]) for r in con.execute("SELECT * FROM variety_aliases")}

    u = "u-memet"
    con.execute("INSERT INTO users (id,email,username,full_name) VALUES (?,?,?,?)",
                (u, "memet@example.com", "memet", "Memet"))
    con.execute("INSERT INTO farms (id,user_id,name,adm4_code) VALUES (?,?,?,?)",
                ("f-jkt", u, "Kebun Depan Rumah", JKT))
    con.execute("INSERT INTO farms (id,user_id,name,adm4_code) VALUES (?,?,?,?)",
                ("f-cool", u, "Kebun Sejuk (demo)", COOL))

    seq = {}

    def add_plant(pid, farm, label, variety, material, nursery, planted, qty, irr, registered=None):
        """Input persis design 10.5: label, variety, nursery_started_at, planted_at, planting_material,
        quantity, irrigation_schedule. Jenis diturunkan dari varietas (R2)."""
        commodity, _ = he.commodity_from_variety(variety, aliases)             # R2
        seq[commodity] = seq.get(commodity, 0) + 1
        prof = he.pick_profile(profiles, commodity, material)                   # R3
        pu = he.productive_until(D(planted), prof)                              # R4
        con.execute("""INSERT INTO plants (id,farm_id,code,commodity_code,label,variety,planting_material,
                       nursery_started_at,planted_at,quantity,irrigation_schedule,productive_until,created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (pid, farm, he.plant_code(commodity, seq[commodity]), commodity, label, variety, material,
                     nursery, planted, qty, irr, pu.isoformat(), (registered or planted) + "T00:00:00Z"))
        return commodity, prof

    def add_harvest(pid, d, kg, commodity, quality=None):
        """Input persis design 10.5: harvested_at, quantity_kg, quality (opsional)."""
        n = con.execute("SELECT count(*) FROM harvest_records WHERE plant_id=?", (pid,)).fetchone()[0] + 1
        sp = he.success_pct(kg, commodity)                                       # R14 (design 9.2)
        con.execute("""INSERT INTO harvest_records (id,plant_id,recorded_by,sequence,harvested_at,quantity_kg,quality,
                       success_pct) VALUES (?,?,?,?,?,?,?,?)""",
                    (uid(), pid, u, n, d, kg, quality or he.quality_from_pct(sp), sp))

    # 1. Mangga Jakarta, 2x panen, antraknosa dikonfirmasi
    c, _ = add_plant("p-mga1", "f-jkt", "Mangga Depan Rumah", "Harum Manis", "grafted", "2021-06-01", "2021-08-01",
                     1, "every_3_5_days")
    add_harvest("p-mga1", "2024-11-20", 35.0, c)
    add_harvest("p-mga1", "2025-12-10", 26.0, c)
    con.execute("""INSERT INTO disease_episodes VALUES ('e-1','p-mga1','mango_anthracnose','open','2026-11-08','s-1',
                   '2026-11-08',14,NULL,NULL)""")
    con.execute("INSERT INTO scans VALUES (?,?,?,?,?,?,?)",
                ("s-1", "p-mga1", "2026-11-08T01:22:00Z", "confident", "mango_anthracnose", 0.87, "e-1"))
    con.execute("INSERT INTO care_logs VALUES (?,?,?,?,?)", (uid(), "p-mga1", "watering", "2026-11-19T23:10:00Z", None))
    # 2. Jeruk Siam di kebun sejuk
    c, _ = add_plant("p-jrk1", "f-cool", "Jeruk Siam Blok A", "Siam Madu", "grafted", "2023-01-15", "2023-03-01",
                     12, "weekly")
    add_harvest("p-jrk1", "2025-08-10", 420.0, c)
    add_harvest("p-jrk1", "2026-07-15", 560.0, c)
    # 3. Tomat bedengan, belum panen
    add_plant("p-tmt1", "f-jkt", "Bedengan Tomat A", "Servo F1", "seed", "2026-08-01", "2026-08-20", 50, "daily")
    # 4. Tomat ceri, panen mingguan sejak 5 Okt (panen pertama = 102 hari setelah tanam)
    c, _ = add_plant("p-tmt2", "f-jkt", "Tomat Ceri Teras", "tomat cherry", "seed", "2026-06-01", "2026-06-25",
                     10, "never")
    for i, kg in enumerate([0.4, 0.7, 0.9, 1.1, 1.0, 1.2, 1.3]):
        add_harvest("p-tmt2", (date(2026, 10, 5) + timedelta(days=7 * i)).isoformat(), kg, c)
    # 5. Jeruk mati karena CVPD sebelum panen -> failed
    add_plant("p-jrk2", "f-cool", "Jeruk Keprok Pojok", "Keprok SoE", "grafted", "2024-05-01", "2024-06-01", 1, "weekly")
    con.execute("""UPDATE plants SET ended_at='2026-10-02T03:00:00Z', end_reason='disease',
                   end_disease_codes='["citrus_greening"]', end_cause_note='Daun belang kuning, buah kecil',
                   outcome=? WHERE id='p-jrk2'""", (he.outcome("disease", 0),))
    # 6. Tomat dibongkar setelah 3 panen -> ended_early (panen pertama 101 hari setelah tanam)
    c, _ = add_plant("p-tmt3", "f-jkt", "Tomat Polybag Lama", "Permata", "seed", "2026-02-05", "2026-03-01",
                     20, "daily")
    for i, kg in enumerate([0.8, 1.9, 2.4]):
        add_harvest("p-tmt3", (date(2026, 6, 10) + timedelta(days=7 * i)).isoformat(), kg, c)
    con.execute("""UPDATE plants SET ended_at='2026-07-05T03:00:00Z', end_reason='cut_down',
                   end_cause_note='Lahan dipakai untuk cabai', outcome=? WHERE id='p-tmt3'""",
                (he.outcome("cut_down", 3),))
    # 7-8. Pohon mangga lain yang sudah lama dicatat di aplikasi (panen tahunan dicatat langsung) -> data Tahap 2
    c, _ = add_plant("p-mga2", "f-jkt", "Mangga Samping", "Gedong Gincu", "grafted", "2016-01-01", "2016-03-01", 1, "weekly",
                     registered="2021-09-01")
    for d in ["2021-10-12", "2022-10-14", "2023-10-13", "2024-10-15", "2025-10-14"]:
        add_harvest("p-mga2", d, None, c)
    c, _ = add_plant("p-mga3", "f-jkt", "Mangga Kebun Belakang", "Arumanis", "grafted", "2017-01-01", "2017-02-01", 1, "weekly",
                     registered="2022-09-01")
    for d in ["2022-11-01", "2023-10-20", "2024-10-25", "2025-10-28"]:
        add_harvest("p-mga3", d, None, c)

    users_seq = {"mango": 3, "citrus": 2, "tomato": 3}
    con.execute("UPDATE users SET plant_code_seq=? WHERE id=?", (json.dumps(users_seq), u))

    synth_weather(con, JKT, today, 32.5, 24.5, seed=1)       # dataran rendah, sedikit lebih hangat dari acuan
    synth_weather(con, COOL, today, 26.0, 17.0, seed=2)      # kebun sejuk (demo)
    con.commit()
    print(f"DB dibuat: {db}")
    return con


def scenario(con, name, today):
    if name == "cold_week":   # 7 hari terakhir + 3 hari prakiraan: mendung dan sejuk di Jakarta
        ov = {i: (27.0, 22.5) for i in range(-7, 3)}
        synth_weather(con, JKT, today, 32.5, 24.5, seed=1, override=ov)
    elif name == "heat_wave":
        ov = {i: (35.0, 27.0) for i in range(-7, 3)}
        synth_weather(con, JKT, today, 32.5, 24.5, seed=1, override=ov)
    else:
        raise SystemExit(f"skenario tidak dikenal: {name}")
    con.commit()
    print(f"Skenario cuaca '{name}' diterapkan ke {JKT}")


def show(con, today):
    profiles, settings = load_profiles(con), load_settings(con)
    ctx = fit_ml(con, profiles, settings)
    for p in con.execute("SELECT * FROM plants WHERE ended_at IS NULL ORDER BY code").fetchall():
        est, prof, harvests, eps, farm = compute(con, p, today, profiles, settings, ctx)
        out = {"code": p["code"], "label": p["label"], "age_days": he.age_days(D(p["planted_at"]), today),
               "lifecycle_phase": he.lifecycle_phase(prof, D(p["planted_at"]), today, len(harvests)),
               "harvest_count": len(harvests), "productive_until": p["productive_until"],
               "next_harvest": est.to_api()}
        print(json.dumps(out, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "run", "scenario", "show"])
    ap.add_argument("--db", default=os.path.join(HERE, "tanami_tracking.db"))
    ap.add_argument("--today", default=DEFAULT_TODAY.isoformat())
    ap.add_argument("--name", default="cold_week")
    a = ap.parse_args()
    today = date.fromisoformat(a.today)
    if a.cmd == "build":
        build(a.db, today).close()
        return
    con = sqlite3.connect(a.db)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    if a.cmd == "run":
        run(con, today)
    elif a.cmd == "scenario":
        scenario(con, a.name, today)
    else:
        show(con, today)


if __name__ == "__main__":
    main()
