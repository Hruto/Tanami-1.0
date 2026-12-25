#!/usr/bin/env python3
"""
Tanami - train_survival.py
Tahap 3: model survival (XGBoost AFT) untuk "berapa hari-standar sampai panen".

Kenapa survival, bukan regresi biasa:
  - tanaman yang BELUM panen tetap jadi data (sensor kanan: "durasinya > umur sekarang")
  - keluarannya distribusi -> rentang panen keluar langsung dari model

Pemakaian:
  python train_survival.py --db tanami_tracking.db --out models/survival            # data nyata
  python train_survival.py --synthetic 3000 --out models/survival_synthetic         # uji pipeline saja
  (opsi: --rounds 600 --min-events 300 --resume / --fresh)

Model dari data sintetis HANYA untuk menguji kode; status di registry otomatis 'test', tidak pernah 'active'.
Checkpoint tiap 50 ronde di <out>/checkpoints; dijalankan ulang = lanjut dari checkpoint terakhir.
"""
import argparse
import json
import math
import os
import random
import sqlite3
import sys
import zlib
from datetime import date, datetime, timedelta, timezone

import numpy as np
import xgboost as xgb

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harvest_estimate as he  # noqa: E402
import harvest_ml as ml  # noqa: E402

WIB = timezone(timedelta(hours=7))
MODEL_VERSION = "survival-aft-v1"


# ------------------------------------------------------------------ progress bar
def bar(i, n, desc, extra=""):
    k = int(30 * i / max(n, 1))
    print(f"\r{desc:<22} [{'#' * k:<30}] {i}/{n} {extra}", end="", flush=True)
    if i >= n:
        print()


class ProgressAndCheckpoint(xgb.callback.TrainingCallback):
    """Progress bar + simpan checkpoint tiap `every` ronde (bisa dilanjutkan setelah putus)."""

    def __init__(self, total, done, ckpt_dir, every=50):
        self.total, self.done, self.dir, self.every = total, done, ckpt_dir, every

    def after_iteration(self, model, epoch, evals_log):
        r = self.done + epoch + 1
        last = ""
        for data, metrics in evals_log.items():
            for name, vals in metrics.items():
                last = f"{data}-{name}={vals[-1]:.4f}"
        bar(r, self.total, "training", last)
        if r % self.every == 0 or r == self.total:
            os.makedirs(self.dir, exist_ok=True)
            tmp = os.path.join(self.dir, "ckpt.tmp.json")
            model.save_model(tmp)
            os.replace(tmp, os.path.join(self.dir, "ckpt.json"))
            with open(os.path.join(self.dir, "ckpt_state.json"), "w") as f:
                json.dump({"rounds_done": r}, f)
        return False


# ------------------------------------------------------------------ data sintetis (uji pipeline)
def synthetic_rows(n_plants, seed=7):
    """Data buatan yang meniru bentuk data nyata. Efek di sini KARANGAN, hanya untuk menguji kode."""
    rnd = random.Random(seed)
    from test_harvest_estimate import P
    rows, groups = [], []
    combos = [("mango", "grafted"), ("mango", "seed"), ("citrus", "grafted"), ("tomato", "seed")]
    for pid in range(n_plants):
        if pid % max(1, n_plants // 20) == 0:
            bar(pid, n_plants, "sintetis")
        c, m = rnd.choice(combos)
        prof = P[(c, m)]
        normal = he.DayWeather(*rnd.choice([(32.5, 24.0), (31.0, 23.0), (29.0, 20.0), (27.0, 18.0)]))
        plant_eff = rnd.gauss(0, 0.05)
        irr = rnd.choice(list(ml.IRR_DAYS))
        kinds = ["first_harvest"] + (["cycle"] * rnd.randint(0, 4) if ml.LEARN_CYCLE[c] else [])
        start = date(2018, 1, 1) + timedelta(days=rnd.randint(0, 2500))
        for kind in kinds:
            A, B = ml.profile_window(prof, kind)
            fert = rnd.randint(0, 6)
            mu = (math.log(A) + math.log(B)) / 2 + plant_eff - 0.01 * fert \
                + (0.03 * math.cos(2 * math.pi * (start.month - 1) / 12) if c == "mango" else 0)
            t = math.exp(mu + rnd.gauss(0, 0.04))
            feats = ml.feature_row(c, m, kind, normal, rnd.choice([1, 1, 5, 20]), prof, irr, fert,
                                   rnd.randint(0, 3), rnd.choice([0, 0, 0, 7, 14]), start, int(t))
            if rnd.random() < 0.2:            # sensor kanan: belum panen
                lo, hi, ev = t * rnd.uniform(0.3, 0.95), math.inf, 0
            else:
                lo = hi = t
                ev = 1
            rows.append((feats, lo, hi, ev))
            groups.append(pid)
            start = start + timedelta(days=int(t))
            if lo != hi and hi == math.inf:
                break
    bar(n_plants, n_plants, "sintetis")
    return rows, groups


# ------------------------------------------------------------------ data nyata dari DB
def db_rows(db, today):
    from tracking_job import load_profiles, load_weather, D
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    profiles = load_profiles(con)
    plants = con.execute("SELECT p.*, f.adm4_code FROM plants p JOIN farms f ON f.id=p.farm_id").fetchall()
    rows, groups, wx_cache = [], [], {}
    for i, p in enumerate(plants, 1):
        bar(i, len(plants), "baca data")
        prof = he.pick_profile(profiles, p["commodity_code"], p["planting_material"])
        mat = he.effective_material(p["commodity_code"], p["planting_material"])
        if p["adm4_code"] not in wx_cache:
            w = load_weather(con, p["adm4_code"])
            wx_cache[p["adm4_code"]] = (w, he.climate_normal(w))
        wx, normal = wx_cache[p["adm4_code"]]
        hs = [D(r[0]) for r in con.execute("SELECT harvested_at FROM harvest_records WHERE plant_id=? ORDER BY harvested_at",
                                           (p["id"],))]
        hist = ml.PlantHistory(p["id"], p["commodity_code"], mat, D(p["planted_at"]), D(p["created_at"]), hs, wx, normal)

        def counts(a, b, action):
            return con.execute("SELECT count(*) FROM care_logs WHERE plant_id=? AND action=? AND performed_at>=? AND performed_at<?",
                               (p["id"], action, a.isoformat(), b.isoformat())).fetchone()[0]

        def dis(a, b):
            return con.execute("SELECT coalesce(sum(delay_days),0) FROM disease_episodes WHERE plant_id=? AND opened_at>=? AND opened_at<?",
                               (p["id"], a.isoformat(), b.isoformat())).fetchone()[0]

        planted = D(p["planted_at"])
        intervals = []                                         # (jenis, mulai, selesai atau None)
        if ml.first_harvest_known(hist, prof):
            intervals.append(("first_harvest", planted, hs[0]))
        if ml.LEARN_CYCLE[p["commodity_code"]]:
            intervals += [("cycle", a, b) for a, b in zip(hs, hs[1:])]
        end = D(p["ended_at"]) if p["ended_at"] else today
        if p["ended_at"] is None:                              # interval berjalan = sensor kanan
            if not hs and (D(p["created_at"]) - planted).days < prof.first_harvest_min_days:
                intervals.append(("first_harvest", planted, None))
            elif hs and ml.LEARN_CYCLE[p["commodity_code"]]:
                intervals.append(("cycle", hs[-1], None))
        for kind, a, b in intervals:
            b_date = b or end
            std = he.dev_between(prof, a, b_date, wx, normal)
            if std <= 0:
                continue
            feats = ml.feature_row(p["commodity_code"], mat, kind, normal, p["quantity"], prof, p["irrigation_schedule"],
                                   counts(a, b_date, "fertilizing"), counts(a, b_date, "pest_control"),
                                   dis(a, b_date), a, (b_date - a).days)
            rows.append((feats, std, math.inf, 0) if b is None else (feats, std, std, 1))
            groups.append(p["id"])
    return rows, groups


# ------------------------------------------------------------------ evaluasi
def c_index(t_lo, t_hi, event, pred):
    """Harrell's C dengan sensor kanan: pasangan (i event, t_i < t_j) -> benar bila pred_i < pred_j."""
    t = np.where(np.isfinite(t_hi), (t_lo + t_hi) / 2, t_lo)
    idx = np.where(event == 1)[0]
    conc = tot = 0.0
    for i in idx:
        mask = t > t[i]
        tot += mask.sum()
        conc += (pred[mask] > pred[i]).sum() + 0.5 * (pred[mask] == pred[i]).sum()
    return conc / tot if tot else float("nan")


def evaluate(model, X, lo, hi, ev, sigma, names):
    mu = model.predict(xgb.DMatrix(X, feature_names=names), output_margin=True)
    z = ml.ML_SETTINGS["z90"]
    q05, q95, med = np.exp(mu - z * sigma), np.exp(mu + z * sigma), np.exp(mu)
    e = ev == 1
    mid = np.where(np.isfinite(hi), (lo + hi) / 2, lo)
    cover = float(np.mean((q95[e] >= lo[e]) & (q05[e] <= hi[e]))) if e.any() else float("nan")
    mape = float(np.median(np.abs(med[e] - mid[e]) / mid[e])) if e.any() else float("nan")
    cens_ok = float(np.mean(q95[~e] >= lo[~e])) if (~e).any() else float("nan")
    return {"coverage90_event": round(cover, 3), "median_abs_pct_err": round(mape, 4),
            "censored_consistent": round(cens_ok, 3), "c_index": round(c_index(lo, hi, ev, mu), 3),
            "n_event": int(e.sum()), "n_censored": int((~e).sum())}


# ------------------------------------------------------------------ utama
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db")
    ap.add_argument("--synthetic", type=int, default=0)
    ap.add_argument("--out", default="models/survival")
    ap.add_argument("--rounds", type=int, default=600)
    ap.add_argument("--min-events", type=int, default=300)
    ap.add_argument("--today", default=date.today().isoformat())
    ap.add_argument("--fresh", action="store_true", help="abaikan checkpoint lama")
    a = ap.parse_args()

    if a.synthetic:
        rows, groups = synthetic_rows(a.synthetic)
        status = "test"
    else:
        rows, groups = db_rows(a.db, date.fromisoformat(a.today))
        status = "shadow"
    n_ev = sum(r[3] for r in rows)
    print(f"Data: {len(rows)} interval, {n_ev} panen teramati, {len(rows) - n_ev} belum panen (sensor)")
    if n_ev < a.min_events and not a.synthetic:
        print(f"Belum cukup data ({n_ev} < {a.min_events} panen). Tetap pakai Tahap 2 (bayes). Tidak ada model dibuat.")
        return 2

    names = ml.FEATURES
    X = np.array([[r[0][f] for f in names] for r in rows], dtype=np.float32)
    lo = np.array([r[1] for r in rows], dtype=np.float64)
    hi = np.array([r[2] for r in rows], dtype=np.float64)
    ev = np.array([r[3] for r in rows])
    g = np.array([zlib.crc32(str(x).encode()) % 10 for x in groups])   # split per TANAMAN, stabil antar-run
    tr, va, te = g < 7, (g >= 7) & (g < 8), g >= 8

    def dm(m):
        d = xgb.DMatrix(X[m], feature_names=names)
        d.set_float_info("label_lower_bound", lo[m])
        d.set_float_info("label_upper_bound", hi[m])
        return d

    dtr, dva = dm(tr), dm(va)
    # 1) pilih skala distribusi AFT di data validasi (cepat, tanpa checkpoint)
    best = None
    scales = [0.03, 0.05, 0.08, 0.12]
    for i, sc in enumerate(scales, 1):
        params = {"objective": "survival:aft", "eval_metric": "aft-nloglik", "aft_loss_distribution": "normal",
                  "aft_loss_distribution_scale": sc, "learning_rate": 0.05, "max_depth": 4,
                  "min_child_weight": 5, "subsample": 0.8, "colsample_bytree": 0.8, "seed": 7}
        res = {}
        xgb.train(params, dtr, 200, evals=[(dva, "val")], evals_result=res, verbose_eval=False)
        nll = res["val"]["aft-nloglik"][-1]
        bar(i, len(scales), "pilih skala", f"scale={sc} nll={nll:.4f}")
        if best is None or nll < best[1]:
            best = (sc, nll, params)
    params = best[2]

    # 2) latih final dengan checkpoint
    ckpt = os.path.join(a.out, "checkpoints")
    done, init = 0, None
    if not a.fresh and os.path.exists(os.path.join(ckpt, "ckpt.json")):
        done = json.load(open(os.path.join(ckpt, "ckpt_state.json")))["rounds_done"]
        init = os.path.join(ckpt, "ckpt.json")
        print(f"Lanjut dari checkpoint ronde {done}")
    remaining = max(0, a.rounds - done)
    model = xgb.train(params, dtr, remaining, evals=[(dva, "val")], xgb_model=init, verbose_eval=False,
                      callbacks=[ProgressAndCheckpoint(a.rounds, done, ckpt)]) if remaining else xgb.Booster(model_file=init)

    # 3) kalibrasi sigma untuk rentang: sebaran galat log di validasi (hanya data panen teramati)
    mu_va = model.predict(dva, output_margin=True)
    e = ev[va] == 1
    mid = np.where(np.isfinite(hi[va]), (lo[va] + hi[va]) / 2, lo[va])
    sigma = float(np.std(np.log(mid[e]) - mu_va[e])) if e.sum() > 10 else params["aft_loss_distribution_scale"]

    metrics = evaluate(model, X[te], lo[te], hi[te], ev[te], sigma, names)
    os.makedirs(a.out, exist_ok=True)
    model.save_model(os.path.join(a.out, "model.json"))
    meta = {"model_version": MODEL_VERSION, "status": status, "trained_at": datetime.now(WIB).isoformat(timespec="seconds"),
            "features": names, "sigma": round(sigma, 5), "aft_scale": params["aft_loss_distribution_scale"],
            "rounds": a.rounds, "n_rows": len(rows), "n_events": int(n_ev), "metrics_test": metrics,
            "data": "SINTETIS - hanya uji pipeline" if a.synthetic else "data panen pengguna",
            "xgboost_version": xgb.__version__}
    json.dump(meta, open(os.path.join(a.out, "meta.json"), "w"), indent=2, ensure_ascii=False)
    print("Metrik uji:", json.dumps(metrics))
    print(f"Model disimpan di {a.out} (status: {status})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
