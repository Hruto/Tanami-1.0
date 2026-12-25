-- =====================================================================
-- Tanami - tracking_schema.sql  (prototipe SQLite untuk fitur Tracking)
-- Input selaras design.md v2.5 (placement dihapus, migrasi 0010) + design-tracking.md v1.3.
-- Nama tabel/kolom = nama di backend (Postgres/SQLAlchemy). Padanan tipe:
--   TEXT uuid -> UUID, TEXT tanggal -> DATE, TEXT waktu -> TIMESTAMPTZ (UTC), JSON -> JSONB.
-- Nilai turunan (fase, next_harvest, harvest_count, age_days) TIDAK disimpan di plants;
-- dihitung saat dibaca oleh harvest_estimate.py (design 9.2).
-- =====================================================================
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------
-- A. REFERENSI (diisi seed, disunting ahli lewat tanami-admin)
-- ---------------------------------------------------------------
CREATE TABLE crop_profiles (
  commodity_code          TEXT NOT NULL CHECK (commodity_code IN ('mango','citrus','tomato')),
  planting_material       TEXT NOT NULL CHECK (planting_material IN ('grafted','seed')),
  first_harvest_min_days  INTEGER NOT NULL CHECK (first_harvest_min_days > 0),
  first_harvest_max_days  INTEGER NOT NULL,
  harvest_cycle_min_days  INTEGER NOT NULL CHECK (harvest_cycle_min_days > 0),
  harvest_cycle_max_days  INTEGER NOT NULL,
  productive_years        INTEGER NOT NULL CHECK (productive_years > 0),
  -- parameter suhu (faktor cuaca, design-tracking 9.6-9.8)
  tbase_c                 REAL NOT NULL,
  tupper_c                REAL,                      -- NULL = tanpa batas atas
  tmax_ref_c              REAL NOT NULL DEFAULT 32,  -- cuaca acuan profil (dataran rendah)
  tmin_ref_c              REAL NOT NULL DEFAULT 23,
  thermal_sensitivity     REAL NOT NULL DEFAULT 1 CHECK (thermal_sensitivity BETWEEN 0 AND 1),
  harvest_pattern_note    TEXT,
  source                  TEXT,                      -- wajib terisi sebelum rilis
  reviewed_by             TEXT,
  reviewed_at             TEXT,
  PRIMARY KEY (commodity_code, planting_material),
  CHECK (first_harvest_min_days <= first_harvest_max_days),
  CHECK (harvest_cycle_min_days <= harvest_cycle_max_days)
);

CREATE TABLE variety_aliases (                       -- katalog varietas: teks bebas -> komoditas
  alias           TEXT PRIMARY KEY,                  -- huruf kecil, ternormalisasi
  commodity_code  TEXT NOT NULL CHECK (commodity_code IN ('mango','citrus','tomato')),
  variety_name    TEXT NOT NULL                      -- nama kanonis untuk tampilan
);

CREATE TABLE diseases (                              -- subset kolom design 9.2 yang dipakai tracking
  code                TEXT PRIMARY KEY,
  commodity_code      TEXT CHECK (commodity_code IN ('mango','citrus','tomato')),  -- NULL untuk 'healthy'
  name_id             TEXT NOT NULL,
  cause_category      TEXT NOT NULL CHECK (cause_category IN
                        ('healthy','fungus','bacteria','virus','pest','nutrient_deficiency','unknown')),
  harvest_delay_days  INTEGER NOT NULL DEFAULT 0 CHECK (harvest_delay_days >= 0),
  is_active           INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE tracking_settings (                     -- semua ambang [USULAN] di satu tempat
  key    TEXT PRIMARY KEY,
  value  REAL NOT NULL,
  note   TEXT NOT NULL
);

-- ---------------------------------------------------------------
-- B. PENGGUNA, KEBUN, TANAMAN
-- ---------------------------------------------------------------
CREATE TABLE users (
  id                      TEXT PRIMARY KEY,
  email                   TEXT NOT NULL UNIQUE,
  username                TEXT NOT NULL UNIQUE,
  full_name               TEXT NOT NULL,
  notification_settings   TEXT NOT NULL DEFAULT '{"photo_reminder_days":7,"monitoring_reminder_days":7,"quiet_hours_start":"21:00","quiet_hours_end":"05:00"}',
  plant_code_seq          TEXT NOT NULL DEFAULT '{}',   -- {"mango": 3, "tomato": 1}
  created_at              TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);

CREATE TABLE farms (                                 -- design 9.2 (tanpa placement)
  id           TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL REFERENCES users(id),
  name         TEXT NOT NULL,
  adm4_code    TEXT NOT NULL,          -- kode kelurahan (BMKG)
  lat          REAL,
  lon          REAL,
  area_m2      REAL,
  archived_at  TEXT,                   -- warisan skema, tidak dipakai API
  created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);

CREATE TABLE plants (
  id                   TEXT PRIMARY KEY,
  farm_id              TEXT NOT NULL REFERENCES farms(id),
  code                 TEXT NOT NULL,                       -- MGA-001 (unik per pengguna)
  commodity_code       TEXT NOT NULL CHECK (commodity_code IN ('mango','citrus','tomato')),
  label                TEXT NOT NULL CHECK (length(label) BETWEEN 1 AND 60),
  variety              TEXT,                                -- teks bebas dari pengguna; jenis diturunkan darinya (design 10.5)
  planting_material    TEXT NOT NULL CHECK (planting_material IN ('grafted','seed','other')),
  nursery_started_at   TEXT NOT NULL,                       -- input design 10.5
  planted_at           TEXT NOT NULL,                       -- dasar umur & perkiraan (design 8.2, 8.4); default = nursery_started_at
  quantity             INTEGER NOT NULL DEFAULT 1 CHECK (quantity >= 1),
  irrigation_schedule  TEXT NOT NULL CHECK (irrigation_schedule IN ('daily','every_3_5_days','weekly','never')),
  productive_until     TEXT NOT NULL,                       -- disimpan saat dibuat/diubah
  health_status        TEXT NOT NULL DEFAULT 'unknown' CHECK (health_status IN ('healthy','at_risk','sick','recovering','unknown')),
  cover_photo_url      TEXT,
  ended_at             TEXT,
  end_reason           TEXT CHECK (end_reason IN ('productive_period_over','disease','cut_down','died_other','other')),
  end_note             TEXT,
  end_disease_codes    TEXT,                                -- JSON array (Postgres: text[])
  end_cause_note       TEXT,
  outcome              TEXT CHECK (outcome IN ('completed','ended_early','failed')),
  created_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  updated_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  CHECK (planted_at >= nursery_started_at),
  CHECK ((ended_at IS NULL AND end_reason IS NULL AND outcome IS NULL)
      OR (ended_at IS NOT NULL AND end_reason IS NOT NULL AND outcome IS NOT NULL)),
  CHECK (end_reason IS NOT 'disease'
      OR (end_disease_codes IS NOT NULL AND end_disease_codes <> '[]')
      OR (end_cause_note IS NOT NULL AND trim(end_cause_note) <> '')),
  CHECK (end_reason IS NOT 'other' OR (end_note IS NOT NULL AND trim(end_note) <> ''))
);
CREATE INDEX ix_plants_farm ON plants(farm_id);
CREATE INDEX ix_plants_active ON plants(ended_at);

CREATE TABLE harvest_records (                       -- design 9.2
  id            TEXT PRIMARY KEY,
  plant_id      TEXT NOT NULL REFERENCES plants(id),
  recorded_by   TEXT REFERENCES users(id),
  sequence      INTEGER NOT NULL,                    -- panen ke-n (diberikan backend)
  harvested_at  TEXT NOT NULL,
  quantity_kg   REAL CHECK (quantity_kg IS NULL OR quantity_kg >= 0),
  quality       TEXT CHECK (quality IN ('gagal','kurang_optimal','normal','panen_raya')),
  success_pct   REAL,                                -- quantity_kg / EXPECTED_YIELD_KG[commodity] x 100
  quality_note  TEXT,                                -- warisan; API baru memakai `note`
  note          TEXT,
  created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  UNIQUE (plant_id, sequence)
);
CREATE INDEX ix_harvest_plant_date ON harvest_records(plant_id, harvested_at);

CREATE TABLE care_logs (
  id            TEXT PRIMARY KEY,
  plant_id      TEXT NOT NULL REFERENCES plants(id),
  action        TEXT NOT NULL CHECK (action IN ('watering','fertilizing','pest_control','pruning','weeding','other')),
  performed_at  TEXT NOT NULL,
  note          TEXT
);
CREATE INDEX ix_care_plant_action ON care_logs(plant_id, action, performed_at);

CREATE TABLE irrigation_changes (                    -- design 9.2
  id             TEXT PRIMARY KEY,
  plant_id       TEXT NOT NULL REFERENCES plants(id),
  changed_by     TEXT REFERENCES users(id),
  changed_at     TEXT NOT NULL,
  from_schedule  TEXT,
  to_schedule    TEXT NOT NULL,
  reason         TEXT
);

CREATE TABLE plant_photos (
  id         TEXT PRIMARY KEY,
  plant_id   TEXT NOT NULL REFERENCES plants(id),
  image_key  TEXT NOT NULL,
  taken_at   TEXT NOT NULL,
  caption    TEXT
);

-- ---------------------------------------------------------------
-- C. SCAN DAN EPISODE PENYAKIT (antarmuka R3 -> tracking)
-- ---------------------------------------------------------------
CREATE TABLE scans (                                  -- kolom minimum yang dipakai tracking
  id                  TEXT PRIMARY KEY,
  plant_id            TEXT NOT NULL REFERENCES plants(id),
  captured_at         TEXT NOT NULL,
  status              TEXT NOT NULL CHECK (status IN ('confident','uncertain','unknown','invalid_image')),
  disease_code        TEXT REFERENCES diseases(code),
  confidence          REAL,
  disease_episode_id  TEXT REFERENCES disease_episodes(id)
);

CREATE TABLE disease_episodes (
  id                 TEXT PRIMARY KEY,
  plant_id           TEXT NOT NULL REFERENCES plants(id),
  disease_code       TEXT NOT NULL REFERENCES diseases(code),
  status             TEXT NOT NULL CHECK (status IN ('open','resolved')),
  opened_at          TEXT NOT NULL,
  opened_by_scan_id  TEXT,
  last_seen_at       TEXT NOT NULL,
  delay_days         INTEGER NOT NULL CHECK (delay_days >= 0),  -- salinan saat dibuka
  resolved_at        TEXT,
  close_reason       TEXT CHECK (close_reason IN ('user_marked_healed','healthy_scan','tracking_ended')),
  CHECK ((status = 'open' AND resolved_at IS NULL) OR (status = 'resolved' AND resolved_at IS NOT NULL))
);
CREATE UNIQUE INDEX ux_episode_open ON disease_episodes(plant_id, disease_code) WHERE status = 'open';

-- ---------------------------------------------------------------
-- D. CUACA (BMKG)
-- ---------------------------------------------------------------
CREATE TABLE weather_snapshots (                    -- arsip BMKG (design 12.2), satu baris per slot 3 jam
  adm4_code       TEXT NOT NULL,
  utc_datetime    TEXT NOT NULL,
  local_datetime  TEXT NOT NULL,
  local_date      TEXT NOT NULL,
  analysis_date   TEXT NOT NULL,                     -- prakiraan lebih baru menimpa yang lama
  t               REAL NOT NULL,                     -- suhu C (bilangan bulat di BMKG)
  hu              REAL,                              -- kelembapan %
  tp              REAL,                              -- hujan, mm per 3 jam [ASUMSI satuan]
  tcc             REAL,                              -- tutupan awan %
  ws              REAL,                              -- angin km/j
  weather_desc    TEXT,
  fetched_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  PRIMARY KEY (adm4_code, utc_datetime)
);

CREATE TABLE weather_daily (                         -- ringkasan per tanggal lokal (R17), turunan weather_snapshots
  adm4_code   TEXT NOT NULL,
  local_date  TEXT NOT NULL,
  tmax_c      REAL NOT NULL,
  tmin_c      REAL NOT NULL,
  tmean_c     REAL NOT NULL,
  rain_mm     REAL,
  hu_mean     REAL,
  slot_count  INTEGER NOT NULL,
  is_valid    INTEGER NOT NULL,                      -- slot_count >= min_slots_per_day
  PRIMARY KEY (adm4_code, local_date),
  CHECK (tmin_c <= tmax_c)
);

-- ---------------------------------------------------------------
-- E. PERKIRAAN DAN PENGINGAT
-- ---------------------------------------------------------------
CREATE TABLE harvest_estimates (                     -- riwayat perkiraan (snapshot saat berubah)
  id                   INTEGER PRIMARY KEY AUTOINCREMENT,
  plant_id             TEXT NOT NULL REFERENCES plants(id),
  computed_on          TEXT NOT NULL,                -- tanggal lokal hitung
  cycle_start          TEXT NOT NULL,
  cycle_kind           TEXT NOT NULL CHECK (cycle_kind IN ('first_harvest','next_harvest')),
  base_start           TEXT NOT NULL,
  base_end             TEXT NOT NULL,
  weather_used         INTEGER NOT NULL,
  weather_shift_start  INTEGER NOT NULL,
  weather_shift_end    INTEGER NOT NULL,
  rate                 REAL NOT NULL,
  tolerance            REAL NOT NULL,
  delay_days           INTEGER NOT NULL,
  start_date           TEXT,
  end_date             TEXT,
  status               TEXT NOT NULL,
  progress_pct         INTEGER NOT NULL,
  window_method        TEXT NOT NULL DEFAULT 'profile' CHECK (window_method IN ('profile','bayes','survival')),
  is_baseline          INTEGER NOT NULL DEFAULT 0,
  trigger              TEXT NOT NULL CHECK (trigger IN ('daily_job','user_action','new_cycle','first')),
  notified             INTEGER NOT NULL DEFAULT 0,
  model_version        TEXT NOT NULL
);
CREATE INDEX ix_est_plant ON harvest_estimates(plant_id, id);

CREATE TABLE reminders (
  id            TEXT PRIMARY KEY,
  user_id       TEXT NOT NULL REFERENCES users(id),
  plant_id      TEXT REFERENCES plants(id),
  reminder_type TEXT NOT NULL CHECK (reminder_type IN (
                  'watering','photo','monitoring','scan_followup','harvest_due','harvest_check',
                  'productive_ending','tracking_completed','harvest_estimate_changed',
                  'fungal_risk','heavy_rain_harvest','heat_stress','general')),
  priority      TEXT NOT NULL CHECK (priority IN ('low','normal','high')),
  title         TEXT NOT NULL,
  body          TEXT NOT NULL,
  status        TEXT NOT NULL DEFAULT 'unread' CHECK (status IN ('unread','read','done','dismissed')),
  dedupe_key    TEXT NOT NULL UNIQUE,
  valid_until   TEXT,
  created_on    TEXT NOT NULL
);

CREATE TABLE ml_models (                             -- registry model Tahap 3 (design-tracking 20.6)
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  kind          TEXT NOT NULL CHECK (kind IN ('survival')),
  version       TEXT NOT NULL,
  status        TEXT NOT NULL CHECK (status IN ('test','shadow','active','retired')),
  path          TEXT NOT NULL,                       -- folder berisi model.json + meta.json
  n_events      INTEGER NOT NULL,
  metrics       TEXT NOT NULL,                       -- JSON metrik uji
  trained_at    TEXT NOT NULL,
  activated_at  TEXT
);
CREATE UNIQUE INDEX ux_ml_active ON ml_models(kind) WHERE status = 'active';

-- ---------------------------------------------------------------
-- F. VIEW BANTU
-- ---------------------------------------------------------------
CREATE VIEW v_plant_history AS                       -- Riwayat Tanaman (design 5.7)
SELECT p.id, p.code, p.label, p.commodity_code, p.outcome, p.end_reason, p.ended_at,
       (SELECT count(*) FROM harvest_records h WHERE h.plant_id = p.id) AS harvest_count,
       (SELECT round(sum(quantity_kg), 2) FROM harvest_records h WHERE h.plant_id = p.id) AS total_kg
FROM plants p WHERE p.ended_at IS NOT NULL;

CREATE VIEW v_latest_estimate AS
SELECT e.* FROM harvest_estimates e
WHERE e.id = (SELECT max(id) FROM harvest_estimates x WHERE x.plant_id = e.plant_id);

CREATE VIEW v_last_watered AS
SELECT p.id AS plant_id,
       COALESCE((SELECT max(substr(performed_at,1,10)) FROM care_logs c
                 WHERE c.plant_id = p.id AND c.action = 'watering'),
                substr(p.created_at,1,10)) AS last_watered_on
FROM plants p;
