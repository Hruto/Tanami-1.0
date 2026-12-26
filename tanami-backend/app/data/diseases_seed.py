"""Reviewed disease knowledge base (``design.md`` 9.3, 11.5).

One row per class in the model's label set. The advice text is what
the app shows next to a scan result; the model never writes it (TQA 8.3).

Two editorial rules are enforced by the schema and repeated here so nobody adds
a row that breaks them:

* every active row needs ``reviewed_by`` and ``reviewed_at``,
* chemical treatments carry a safety note and **no dose**, because a dose would
  be a medical recommendation until an agronomist signs off on one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

COMMODITY = "mango"

# The review that signed off on this text. Bump both when the content changes.
REVIEWED_BY = "Tim Agronomi Tanami"
REVIEWED_AT = date(2026, 9, 1)

SAFETY_NOTE = (
    "Gunakan sarung tangan dan masker. Baca label kemasan dan ikuti dosis anjuran. "
    "Jangan mencampur beberapa bahan kimia tanpa panduan penyuluh."
)


@dataclass(frozen=True, slots=True)
class DiseaseSeed:
    code: str
    name_id: str
    cause_category: str
    symptoms: str
    causes_text: str
    prevention: str
    name_latin: str | None = None
    severity_note: str | None = None
    treatments: dict[str, Any] = field(default_factory=dict)
    harvest_delay_days: int = 0
    reviewed_by: str = REVIEWED_BY


def _treatments(
    *,
    first_aid: list[str],
    organic: list[dict[str, str]],
    chemical: list[dict[str, str]] | None = None,
    when_to_call_expert: str,
) -> dict[str, Any]:
    return {
        "first_aid": first_aid,
        "organic": organic,
        "chemical": chemical or [],
        "safety_note": SAFETY_NOTE,
        "when_to_call_expert": when_to_call_expert,
    }


DISEASES: tuple[DiseaseSeed, ...] = (
    DiseaseSeed(
        code="healthy",
        name_id="Sehat",
        cause_category="healthy",
        symptoms=(
            "Daun berwarna hijau merata, tidak ada bercak, tidak menggulung, dan "
            "pertumbuhan tunas baru terlihat normal."
        ),
        causes_text=(
            "Tidak ada penyakit yang terdeteksi. Kondisi ini menunjukkan perawatan "
            "dan pemupukan yang cukup."
        ),
        prevention=(
            "Lanjutkan penyiraman pagi hari, pemupukan berimbang, dan pemeriksaan "
            "daun bagian bawah setiap minggu."
        ),
        treatments=_treatments(
            first_aid=["Tidak ada tindakan darurat yang diperlukan."],
            organic=[
                {
                    "title": "Perawatan rutin",
                    "how": "Bersihkan gulma di sekitar tanaman dan pertahankan mulsa.",
                }
            ],
            when_to_call_expert=(
                "Hubungi penyuluh bila muncul bercak atau daun menggulung yang tidak biasa."
            ),
        ),
    ),
    DiseaseSeed(
        code="anthracnose",
        name_id="Antraknosa",
        cause_category="fungus",
        name_latin="Colletotrichum spp.",
        symptoms=(
            "Bercak cokelat kehitaman yang melebar pada daun, batang, dan buah. Pada "
            "buah muncul lekukan basah yang lama-lama menghitam dan mengerut."
        ),
        causes_text=(
            "Infeksi jamur Colletotrichum yang menyebar lewat percikan air hujan, "
            "benih terinfeksi, dan sisa tanaman sakit. Kelembapan tinggi mempercepat "
            "penyebaran."
        ),
        prevention=(
            "Gunakan benih bersertifikat, rotasi tanaman, jangan menyiram dari atas, "
            "dan buang buah serta daun yang terinfeksi jauh dari lahan."
        ),
        severity_note="Paling merugikan saat menyerang buah menjelang panen.",
        treatments=_treatments(
            first_aid=[
                "Petik dan buang buah serta daun yang bergejala ke luar lahan.",
                "Hentikan penyiraman dari atas dan kurangi kelembapan kanopi.",
            ],
            organic=[
                {
                    "title": "Fungisida nabati",
                    "how": "Aplikasikan ekstrak tanaman sesuai petunjuk produk, ulangi "
                    "sesuai label.",
                },
                {
                    "title": "Perbaikan sirkulasi",
                    "how": "Pangkas daun bagian bawah agar kanopi tidak lembap.",
                },
            ],
            chemical=[
                {
                    "title": "Fungisida berbahan aktif golongan azol atau strobilurin",
                    "how": "Pilih satu produk, baca label, dan jangan melebihi dosis anjuran.",
                }
            ],
            when_to_call_expert=(
                "Bila gejala meluas lebih dari sepertiga tanaman atau menyerang buah "
                "yang hampir panen."
            ),
        ),
    ),
    DiseaseSeed(
        code="cercospora_leaf_spot",
        name_id="Bercak Daun Cercospora",
        cause_category="fungus",
        name_latin="Cercospora capsici",
        symptoms=(
            "Bercak bulat kecil berwarna cokelat dengan tepi lebih gelap dan pusat "
            "kelabu. Bercak tua dapat berlubang dan daun menguning lalu gugur."
        ),
        causes_text=(
            "Jamur Cercospora yang bertahan pada sisa tanaman dan menyebar lewat "
            "percikan air serta angin pada kondisi lembap."
        ),
        prevention=(
            "Rotasi dengan tanaman non-solanaceae, sanitasi sisa tanaman, jarak tanam "
            "yang cukup, dan hindari daun tetap basah sepanjang malam."
        ),
        severity_note="Menurunkan hasil lewat kehilangan daun bila dibiarkan.",
        treatments=_treatments(
            first_aid=[
                "Buang daun bergejala paling parah, mulai dari bagian bawah.",
                "Kurangi kelembapan dengan memperbaiki drainase.",
            ],
            organic=[
                {
                    "title": "Perbaikan jarak tanam",
                    "how": "Renggangkan kanopi agar daun cepat kering setelah hujan.",
                }
            ],
            chemical=[
                {
                    "title": "Fungisida kontak berbahan aktif tembaga atau mankozeb",
                    "how": "Ikuti label kemasan; aplikasikan pagi atau sore hari.",
                }
            ],
            when_to_call_expert=(
                "Bila bercak menyebar ke lebih dari separuh daun dalam satu minggu."
            ),
        ),
    ),
    DiseaseSeed(
        code="bacterial_wilt",
        name_id="Layu Bakteri",
        cause_category="bacteria",
        name_latin="Ralstonia solanacearum",
        symptoms=(
            "Daun layu mendadak meski tanah lembap, dimulai dari daun muda. Batang "
            "yang dipotong menunjukkan berkas pembuluh kecokelatan."
        ),
        causes_text=(
            "Bakteri tular tanah yang masuk lewat luka akar dan menyebar melalui air "
            "irigasi serta alat pertanian yang tidak disterilkan."
        ),
        prevention=(
            "Gunakan lahan bebas penyakit, rotasi, sterilisasi alat, dan hindari penggenangan air."
        ),
        severity_note="Tidak dapat disembuhkan; tanaman harus dipisahkan.",
        treatments=_treatments(
            first_aid=[
                "Cabut dan musnahkan tanaman yang layu; jangan dikompos.",
                "Sterilkan alat yang dipakai dengan alkohol atau air pemutih.",
            ],
            organic=[
                {
                    "title": "Perbaikan drainase",
                    "how": "Buat bedengan lebih tinggi agar air tidak menggenang.",
                }
            ],
            chemical=[],
            when_to_call_expert=(
                "Segera hubungi penyuluh: penyakit ini menular cepat dan tidak punya "
                "perlakuan kuratif."
            ),
        ),
    ),
    DiseaseSeed(
        code="leaf_curl_virus",
        name_id="Keriting Daun (Virus)",
        cause_category="virus",
        symptoms=(
            "Daun menggulung ke atas atau ke bawah, mengerut, dan berwarna belang. "
            "Pertumbuhan tanaman terhambat dan bunga mudah rontok."
        ),
        causes_text=(
            "Virus yang ditularkan serangga pengisap seperti kutu kebul dan thrips. "
            "Tanaman terinfeksi menjadi sumber penularan bagi tanaman lain."
        ),
        prevention=(
            "Kendalikan serangga penular, gunakan mulsa reflektif, dan cabut tanaman "
            "bergejala sejak awal."
        ),
        severity_note="Tanaman terinfeksi tidak pulih; kendalikan penularnya.",
        treatments=_treatments(
            first_aid=[
                "Cabut tanaman yang gejalanya berat agar tidak menular.",
                "Pasang perangkap kuning atau lekat di sekitar bedengan.",
            ],
            organic=[
                {
                    "title": "Pengendalian serangga penular",
                    "how": "Gunakan sabun insektisida atau minyak nimba sesuai label.",
                }
            ],
            chemical=[],
            when_to_call_expert=("Bila lebih dari seperempat tanaman menunjukkan gejala keriting."),
        ),
    ),
    DiseaseSeed(
        code="pest_damage",
        name_id="Kerusakan Akibat Hama",
        cause_category="pest",
        symptoms=(
            "Daun berlubang, menguning, atau berkerut di bagian yang terserap; "
            "kadang terlihat kutu halus di bawah daun atau bekas luka gigitan."
        ),
        causes_text=(
            "Serangan kutu daun, thrips, atau tungau yang mengisap cairan tanaman; "
            "populasinya meledak pada cuaca kering dan penggunaan insektisida tidak "
            "tepat."
        ),
        prevention=(
            "Periksa daun bagian bawah setiap minggu, tanam tanaman penarik hama, dan "
            "gunakan musuh alami."
        ),
        severity_note="Serangan berat membuat daun rontok dan menurunkan hasil.",
        treatments=_treatments(
            first_aid=[
                "Semprot air bertekanan ke bawah daun untuk menurunkan populasi.",
                "Pasang perangkap kuning lekat.",
            ],
            organic=[
                {
                    "title": "Minyak nimba atau sabun insektisida",
                    "how": "Aplikasikan sore hari dan ulangi sesuai label produk.",
                }
            ],
            chemical=[
                {
                    "title": "Insektisida selektif untuk kutu atau thrips",
                    "how": "Baca label, rotasi bahan aktif, dan hindari penyemprotan saat "
                    "tanaman berbunga penuh.",
                }
            ],
            when_to_call_expert=(
                "Bila populasi tidak turun dalam satu minggu atau serangan mencapai "
                "sepertiga tajuk."
            ),
        ),
    ),
    DiseaseSeed(
        code="nutrient_deficiency",
        name_id="Kekurangan Hara",
        cause_category="nutrient_deficiency",
        symptoms=(
            "Daun menguning merata atau di antara tulang daun, pertumbuhan kerdil, "
            "dan buah kecil. Umumnya mulai dari daun tua."
        ),
        causes_text=(
            "Pasokan hara tidak seimbang, pH tanah tidak sesuai, atau akar terganggu "
            "sehingga penyerapan hara terhambat."
        ),
        prevention=(
            "Pemupukan berimbang sesuai umur tanaman, uji tanah secara berkala, dan "
            "jaga kelembapan tanah agar hara tersedia."
        ),
        severity_note="Bukan penyakit menular; perbaikan lewat nutrisi.",
        treatments=_treatments(
            first_aid=[
                "Periksa apakah tanah terlalu basah atau terlalu kering.",
                "Tambahkan pupuk sesuai hasil uji tanah atau anjuran penyuluh.",
            ],
            organic=[
                {
                    "title": "Pupuk organik matang",
                    "how": "Aplikasikan kompos matang di sekitar perakaran, bukan di batang.",
                }
            ],
            chemical=[],
            when_to_call_expert=(
                "Bila gejala tidak membaik setelah perbaikan pemupukan dalam dua minggu."
            ),
        ),
    ),
)


# Mango classes of the first real model (design 11.5). The text comes from the ML
# team's ``ML/code/disease_info.json``, which has not been through an agronomist
# yet, so it is signed as such and leaves out its pesticide suggestions: those
# wait for the expert who reviews the row in the staff dashboard (TQA 8.3).
UNREVIEWED_BY = "Tim ML Tanami (belum ditinjau ahli)"


def _mango(*, steps: list[str], **fields: Any) -> DiseaseSeed:
    return DiseaseSeed(
        **fields,
        prevention=" ".join(steps),
        treatments=_treatments(
            first_aid=steps,
            organic=[],
            when_to_call_expert=(
                "Hubungi penyuluh pertanian sebelum memakai bahan kimia, atau bila gejala meluas."
            ),
        ),
        reviewed_by=UNREVIEWED_BY,
    )


MANGO_DISEASES: tuple[DiseaseSeed, ...] = (
    _mango(
        code="mango_anthracnose",
        name_id="Antraknosa",
        name_latin="Colletotrichum gloeosporioides",
        cause_category="fungus",
        harvest_delay_days=14,
        symptoms="Bercak coklat-hitam tidak beraturan, bisa menyatu.",
        causes_text="Infeksi jamur Colletotrichum gloeosporioides.",
        steps=[
            "Buang dan musnahkan daun bergejala (jangan dijadikan kompos).",
            "Pangkas ranting sakit dan tajuk yang terlalu rimbun.",
            "Bersihkan daun gugur di bawah pohon.",
        ],
    ),
    _mango(
        code="mango_bacterial_canker",
        name_id="Kanker Bakteri",
        name_latin="Xanthomonas citri pv. mangiferaeindicae",
        cause_category="bacteria",
        harvest_delay_days=14,
        symptoms="Bercak hitam bersudut, timbul, halo kuning.",
        causes_text="Infeksi bakteri Xanthomonas yang masuk lewat luka, misalnya gesekan angin.",
        steps=[
            "Buang dan musnahkan daun bergejala (jangan dijadikan kompos).",
            "Bersihkan alat pangkas setelah dipakai pada tanaman sakit.",
            "Pasang penahan angin (luka dari gesekan jadi pintu masuk bakteri).",
        ],
    ),
    _mango(
        code="mango_die_back",
        name_id="Mati Pucuk",
        name_latin="Lasiodiplodia theobromae",
        cause_category="fungus",
        harvest_delay_days=21,
        symptoms="Daun mengering coklat dari ujung/tepi.",
        causes_text="Infeksi jamur Lasiodiplodia theobromae.",
        steps=[
            "Pangkas bagian sakit sampai ke jaringan sehat.",
            "Tutup luka pangkasan.",
            "Bersihkan alat pangkas setelah dipakai pada tanaman sakit.",
        ],
    ),
    _mango(
        code="mango_powdery_mildew",
        name_id="Embun Tepung",
        name_latin="Oidium mangiferae",
        cause_category="fungus",
        harvest_delay_days=14,
        symptoms="Lapisan bubuk putih di permukaan daun.",
        causes_text="Infeksi jamur Oidium mangiferae. Waspada saat malam dingin dan berembun.",
        steps=[
            "Buang dan musnahkan daun bergejala (jangan dijadikan kompos).",
            "Atur jarak tanam dan pangkas agar sirkulasi udara baik.",
            "Waspada saat malam dingin dan berembun.",
        ],
    ),
    _mango(
        code="mango_sooty_mould",
        name_id="Embun Jelaga",
        name_latin="Capnodium spp. dan jamur jelaga lain",
        cause_category="fungus",
        harvest_delay_days=7,
        symptoms="Lapisan hitam seperti jelaga, bisa dikerok.",
        causes_text="Jamur jelaga yang tumbuh di embun madu kutu putih, kutu sisik, atau wereng.",
        steps=[
            "Atasi hama penghasil embun madu (kutu putih, kutu sisik, wereng mangga).",
            "Lap atau semprot daun dengan air sabun.",
            "Jelaga biasanya hilang sendiri setelah hamanya terkendali.",
        ],
    ),
    _mango(
        code="mango_gall_midge",
        name_id="Puru Daun (Lalat Puru)",
        name_latin="Procontarinia spp.",
        cause_category="pest",
        harvest_delay_days=7,
        symptoms="Bintil kecil menonjol (puru) di daun.",
        causes_text="Serangan lalat puru (Procontarinia spp.) pada daun muda.",
        steps=[
            "Pangkas dan musnahkan daun berpuru.",
            "Gemburkan tanah di bawah tajuk (memutus kepompong di tanah).",
            "Pantau saat flush daun muda.",
        ],
    ),
    _mango(
        code="mango_cutting_weevil",
        name_id="Kumbang Pemotong Pucuk",
        name_latin="Deporaus marginatus",
        cause_category="pest",
        harvest_delay_days=7,
        symptoms="Daun muda terpotong rapi seperti digunting.",
        causes_text="Serangan kumbang Deporaus marginatus pada daun muda.",
        steps=[
            "Kumpulkan dan musnahkan potongan daun yang jatuh (berisi telur).",
            "Gemburkan tanah di bawah tajuk.",
            "Pantau saat muncul daun muda (flush).",
        ],
    ),
)


def disease_rows() -> list[dict[str, Any]]:
    """The rows ``seed_diseases`` upserts, in a form the ORM accepts directly."""
    return [
        {
            "code": seed.code,
            "commodity_code": COMMODITY,
            "name_id": seed.name_id,
            "name_latin": seed.name_latin,
            "cause_category": seed.cause_category,
            "symptoms": seed.symptoms,
            "causes_text": seed.causes_text,
            "prevention": seed.prevention,
            "severity_note": seed.severity_note,
            "treatments": seed.treatments,
            "harvest_delay_days": seed.harvest_delay_days,
            "reviewed_by": seed.reviewed_by,
            "reviewed_at": REVIEWED_AT,
            "is_active": True,
        }
        for seed in (*DISEASES, *MANGO_DISEASES)
    ]
