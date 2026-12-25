-- =====================================================================
-- Tanami - tracking_seed.sql  (data referensi fitur Tracking)
-- Semua angka bertanda [USULAN]/[PERLU SUMBER] mengikuti design.md 8.3 & 11.5.
-- =====================================================================
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------
-- 1. Profil tanaman (design 8.3) + parameter suhu + hasil harapan
-- ---------------------------------------------------------------
INSERT INTO crop_profiles VALUES
('mango','grafted', 1095,1460, 330,400, 40, 13,32,32,23,0.3,
 'Musiman, sekali setahun',
 'Hari: design.md 8.3 [PERLU SUMBER resmi]. Tbase 13 C & batas atas 32 C: Rev. Bras. Frutic. 2013 (mangga di Para, Brasil, iklim tropis; bunga->panen 110-112 hari). Pembanding: Amaral dkk. 2023 Horticulturae 9:489 (Australia) memakai 12/32 C. k = 111/365 = 0,3. ',
 NULL,NULL),
('mango','seed', 1825,2920, 330,400, 40, 13,32,32,23,0.3,
 'Musiman, sekali setahun',
 'Mulai berbuah sekitar 5 tahun setelah tanam (Kementan, pedoman pasca panen mangga). Parameter suhu & hasil sama dengan okulasi.',
 NULL,NULL),
('citrus','grafted', 730,1095, 150,210, 20, 13,NULL,32,23,1.0,
 '1-2 kali setahun (musim raya + selingan)',
 'Siam mulai berproduksi umur sekitar 3 tahun (Agrimeta Unmas). Tbase 13 C: Goldschmidt (UF/IFAS), pertumbuhan jeruk sangat kecil di bawah 13 C. k = 1: tunas->panen jeruk di Brasil tropis 200-226 hari (Embrapa/Rev. Caatinga), lebih panjang dari jeda panen.',
 NULL,NULL),
('citrus','seed', 1825,2555, 150,210, 20, 13,NULL,32,23,1.0,
 '1-2 kali setahun',
 '[PERLU SUMBER] Keprok asal biji sekitar 5 tahun (sumber berita). Parameter lain sama dengan okulasi.',
 NULL,NULL),
('tomato','seed', 90,120, 7,10, 1, 10,30,32,23,1.0,
 'Terus-menerus selama berbuah; catat per minggu',
 '[PERLU SUMBER] Hari dari design.md 8.3, dihitung dari planted_at (design 8.4). Pembanding jurnal: panen mulai 70-90 HST, bertahap sekitar 7 kali (Bul. Agrohorti IPB). Tbase 10 C, perkembangan melambat di atas 30 C (Hartz dkk., ISHS Acta Hort. 487).',
 NULL,NULL),
('tomato','grafted', 80,110, 7,10, 1, 10,30,32,23,1.0,
 'Terus-menerus',
 '[PERLU SUMBER] Hari dari design.md 8.3. Parameter lain sama dengan biji.',
 NULL,NULL);

-- ---------------------------------------------------------------
-- 2. Katalog varietas (alias -> komoditas). Teks bebas pengguna dicocokkan ke sini.
-- ---------------------------------------------------------------
INSERT INTO variety_aliases VALUES
('arumanis','mango','Arumanis'),('harum manis','mango','Arumanis'),('gadung','mango','Arumanis'),
('gedong gincu','mango','Gedong Gincu'),('gedong','mango','Gedong'),('manalagi','mango','Manalagi'),
('golek','mango','Golek'),('cengkir','mango','Cengkir'),('indramayu','mango','Cengkir'),
('lalijiwo','mango','Lalijiwo'),('kweni','mango','Kweni'),
('siam','citrus','Siam (umum)'),('siam pontianak','citrus','Siam Pontianak'),('siam madu','citrus','Siam Madu'),
('siam banjar','citrus','Siam Banjar'),('siam medan','citrus','Siam Medan'),('siam sambas','citrus','Siam Sambas'),
('keprok','citrus','Keprok (umum)'),('batu 55','citrus','Keprok Batu 55'),('keprok soe','citrus','Keprok SoE'),
('soe','citrus','Keprok SoE'),('jop','citrus','Keprok JOP'),('nipis','citrus','Jeruk Nipis'),
('lemon','citrus','Lemon'),('jeruk bali','citrus','Jeruk Bali'),('pamelo','citrus','Jeruk Bali'),
('servo','tomato','Servo F1'),('servo f1','tomato','Servo F1'),('permata','tomato','Permata F1'),
('permata f1','tomato','Permata F1'),('cherry','tomato','Tomat Ceri'),('ceri','tomato','Tomat Ceri'),
('ratna','tomato','Ratna'),('tymoti','tomato','Tymoti F1');

-- ---------------------------------------------------------------
-- 3. Penyakit (design 11.5) - hari mundur [USULAN][PERLU SUMBER]
-- ---------------------------------------------------------------
INSERT INTO diseases (code,commodity_code,name_id,cause_category,harvest_delay_days) VALUES
('healthy',NULL,'Sehat','healthy',0),
('mango_anthracnose','mango','Antraknosa','fungus',14),
('mango_bacterial_canker','mango','Kanker bakteri','bacteria',14),
('mango_die_back','mango','Mati pucuk','fungus',21),
('mango_powdery_mildew','mango','Embun tepung','fungus',14),
('mango_sooty_mould','mango','Embun jelaga','fungus',7),
('mango_gall_midge','mango','Puru daun (lalat puru)','pest',7),
('mango_cutting_weevil','mango','Kumbang pemotong pucuk','pest',7),
('citrus_canker','citrus','Kanker jeruk','bacteria',14),
('citrus_greening','citrus','CVPD (Greening/HLB)','bacteria',30),
('citrus_black_spot','citrus','Bercak hitam','fungus',7),
('citrus_melanose','citrus','Melanosa','fungus',7),
('tomato_bacterial_spot','tomato','Bercak bakteri','bacteria',7),
('tomato_early_blight','tomato','Bercak daun awal','fungus',7),
('tomato_late_blight','tomato','Busuk daun','fungus',7),
('tomato_septoria_leaf_spot','tomato','Bercak daun septoria','fungus',7);

-- ---------------------------------------------------------------
-- 5. Pengaturan (semua [USULAN])
-- ---------------------------------------------------------------
INSERT INTO tracking_settings VALUES
('max_delay_days_per_cycle',60,'Batas total keterlambatan penyakit per siklus (design 8.4)'),
('rate_window_days',28,'Jendela laju rata-rata (hari)'),
('rate_recent_days',7,'Jendela laju terbaru untuk toleransi'),
('min_weather_days',7,'Minimal hari cuaca valid di jendela agar faktor suhu dipakai'),
('rate_clamp_low',0.75,'Batas bawah laju rata-rata'),
('rate_clamp_high',1.25,'Batas atas laju rata-rata'),
('tolerance_min',0.0,'Toleransi saat cuaca stabil'),
('tolerance_max',0.30,'Toleransi maksimum'),
('forecast_days',3,'Hari prakiraan BMKG yang dipakai langsung'),
('min_slots_per_day',6,'Slot 3-jam minimum agar satu hari valid'),
('notify_shift_days',2,'Ambang notifikasi perubahan perkiraan (hari)'),
('harvest_due_days',3,'harvest_due dikirim bila start <= hari ini + nilai ini'),
('productive_ending_days',30,'Pengingat sebelum productive_until'),
('scan_followup_days',7,'Episode open tanpa scan selama ini -> scan_followup'),
('rain_skip_mm',5.0,'Saran irigasi: tunda siram bila hujan 24 jam >= nilai ini'),
('heat_tmax_c',33.0,'Saran irigasi: tambah frekuensi bila Tmax >= nilai ini dan kering'),
('normal_min_days',14,'Normal iklim kelurahan dibuat bila hari BMKG valid tersimpan >= nilai ini'),
('survival_min_events',300,'Tahap 3 baru dilatih bila panen teramati >= nilai ini');
