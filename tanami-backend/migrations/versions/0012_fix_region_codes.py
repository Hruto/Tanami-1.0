"""Perbaiki kode adm4 desa di data awal.

Revision ID: 0012
Revises: 0011

Ke-32 kode di seed lama milik desa lain atau tidak ada, jadi cuaca BMKG yang
tampil bukan cuaca desa kebun. Baris ``regions`` lama diperbaiki dan kebun yang
memakainya ikut dipindah. Baris hanya disentuh bila nama desanya masih nama dari
seed lama, supaya data resmi yang diimpor terpisah tidak berubah. Arsip
``weather_snapshots`` dibiarkan: isinya memang cuaca untuk kode lama.

Downgrade tidak mengembalikan kode yang salah.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# old code, old village, code, village, district, regency, province, lat, lon
FIXES: tuple[tuple[str, str, str, str, str, str, str, float, float], ...] = (
    (
        "31.71.03.1001",
        "Gambir",
        "31.71.01.1001",
        "Gambir",
        "Gambir",
        "Kota Adm. Jakarta Pusat",
        "DKI Jakarta",
        -6.1764,
        106.8267,
    ),
    (
        "31.71.03.1002",
        "Cideng",
        "31.71.01.1002",
        "Cideng",
        "Gambir",
        "Kota Adm. Jakarta Pusat",
        "DKI Jakarta",
        -6.173,
        106.8083,
    ),
    (
        "32.73.05.1001",
        "Citarum",
        "32.73.09.1003",
        "Citarum",
        "Bandung Wetan",
        "Kota Bandung",
        "Jawa Barat",
        -6.9044,
        107.6164,
    ),
    (
        "32.73.11.1001",
        "Cibadak",
        "32.73.10.1005",
        "Cibadak",
        "Astanaanyar",
        "Kota Bandung",
        "Jawa Barat",
        -6.9232,
        107.5959,
    ),
    (
        "32.04.06.2001",
        "Cikawao",
        "32.04.30.2007",
        "Cikawao",
        "Pacet",
        "Kab. Bandung",
        "Jawa Barat",
        -7.1258,
        107.7386,
    ),
    (
        "32.05.02.2001",
        "Cisompet",
        "32.05.28.2001",
        "Cisompet",
        "Cisompet",
        "Kab. Garut",
        "Jawa Barat",
        -7.5488,
        107.8146,
    ),
    (
        "32.05.17.2001",
        "Sukamantri",
        "32.05.22.2001",
        "Cikajang",
        "Cikajang",
        "Kab. Garut",
        "Jawa Barat",
        -7.3611,
        107.8066,
    ),
    (
        "32.16.07.2001",
        "Cibarusah",
        "32.16.22.2005",
        "Cibarusah Kota",
        "Cibarusah",
        "Kab. Bekasi",
        "Jawa Barat",
        -6.4343,
        107.081,
    ),
    (
        "33.74.05.1001",
        "Pendrikan Kidul",
        "33.74.01.1014",
        "Pindrikan Kidul",
        "Semarang Tengah",
        "Kota Semarang",
        "Jawa Tengah",
        -6.9808,
        110.4075,
    ),
    (
        "33.08.02.2001",
        "Grabag",
        "33.08.18.2001",
        "Grabag",
        "Grabag",
        "Kab. Magelang",
        "Jawa Tengah",
        -7.3681,
        110.3186,
    ),
    (
        "33.09.02.2001",
        "Cepogo",
        "33.09.03.2013",
        "Cepogo",
        "Cepogo",
        "Kab. Boyolali",
        "Jawa Tengah",
        -7.5,
        110.5163,
    ),
    (
        "34.71.02.1001",
        "Malioboro",
        "34.71.05.1001",
        "Sosromenduran",
        "Gedongtengen",
        "Kota Yogyakarta",
        "DI Yogyakarta",
        -7.7917,
        110.3637,
    ),
    (
        "34.04.02.2001",
        "Pakem",
        "34.04.16.2004",
        "Pakembinangun",
        "Pakem",
        "Kab. Sleman",
        "DI Yogyakarta",
        -7.659,
        110.4235,
    ),
    (
        "34.02.05.2001",
        "Srandakan",
        "34.02.01.2002",
        "Trimurti",
        "Srandakan",
        "Kab. Bantul",
        "DI Yogyakarta",
        -7.9389,
        110.254,
    ),
    (
        "35.73.01.1001",
        "Kiduldalem",
        "35.73.02.1004",
        "Kiduldalem",
        "Klojen",
        "Kota Malang",
        "Jawa Timur",
        -7.9805,
        112.6343,
    ),
    (
        "35.07.02.2001",
        "Dampit",
        "35.07.05.1007",
        "Dampit",
        "Dampit",
        "Kab. Malang",
        "Jawa Timur",
        -8.2092,
        112.7664,
    ),
    (
        "35.25.03.2001",
        "Bungah",
        "35.25.12.2012",
        "Bungah",
        "Bungah",
        "Kab. Gresik",
        "Jawa Timur",
        -7.0511,
        112.571,
    ),
    (
        "51.71.01.1001",
        "Dauh Puri",
        "51.71.03.1005",
        "Dauh Puri",
        "Denpasar Barat",
        "Kota Denpasar",
        "Bali",
        -8.6648,
        115.217,
    ),
    (
        "51.02.02.2001",
        "Canggu",
        "51.03.06.2005",
        "Canggu",
        "Kuta Utara",
        "Kab. Badung",
        "Bali",
        -8.6404,
        115.1421,
    ),
    (
        "51.03.01.2001",
        "Bedulu",
        "51.04.02.2007",
        "Bedulu",
        "Blahbatuh",
        "Kab. Gianyar",
        "Bali",
        -8.5286,
        115.2978,
    ),
    (
        "12.71.01.1001",
        "Kesawan",
        "12.71.05.1001",
        "Kesawan",
        "Medan Barat",
        "Kota Medan",
        "Sumatera Utara",
        3.5928,
        98.6762,
    ),
    (
        "12.05.07.2001",
        "Berastagi",
        "12.06.02.1008",
        "Gundaling I",
        "Berastagi",
        "Kab. Karo",
        "Sumatera Utara",
        3.1966,
        98.5065,
    ),
    (
        "13.71.01.1001",
        "Belakang Tangsi",
        "13.71.03.1008",
        "Belakang Tangsi",
        "Padang Barat",
        "Kota Padang",
        "Sumatera Barat",
        -0.9556,
        100.3557,
    ),
    (
        "13.05.02.2001",
        "Baso",
        "13.06.08.2002",
        "Tabek Panjang",
        "Baso",
        "Kab. Agam",
        "Sumatera Barat",
        -0.2699,
        100.467,
    ),
    (
        "16.71.01.1001",
        "Ilir Timur",
        "16.71.05.1001",
        "Delapan-belas Ilir",
        "Ilir Timur Satu",
        "Kota Palembang",
        "Sumatera Selatan",
        -2.9852,
        104.7591,
    ),
    (
        "16.07.02.2001",
        "Kayu Agung",
        "16.02.05.1002",
        "Kayuagung",
        "Kayu Agung",
        "Kab. Ogan Komering Ilir",
        "Sumatera Selatan",
        -3.375,
        104.8457,
    ),
    (
        "18.71.01.1001",
        "Tanjung Karang",
        "18.71.17.1003",
        "Tanjungkarang",
        "Enggal",
        "Kota Bandar Lampung",
        "Lampung",
        -5.4131,
        105.258,
    ),
    (
        "73.71.01.1001",
        "Bara-baraya",
        "73.71.03.1002",
        "Bara Baraya",
        "Makassar",
        "Kota Makassar",
        "Sulawesi Selatan",
        -5.144,
        119.4288,
    ),
    (
        "73.06.02.2001",
        "Cikoro",
        "73.06.03.1002",
        "Cikoro",
        "Tompobulu",
        "Kab. Gowa",
        "Sulawesi Selatan",
        -5.4047,
        119.8957,
    ),
    (
        "71.71.01.1001",
        "Tumumpa",
        "71.71.02.1003",
        "Tumumpa Satu",
        "Tuminting",
        "Kota Manado",
        "Sulawesi Utara",
        1.5213,
        124.8483,
    ),
    (
        "63.71.01.1001",
        "Kertak Baru",
        "63.71.05.1001",
        "Kertak Baru Ilir",
        "Banjarmasin Tengah",
        "Kota Banjarmasin",
        "Kalimantan Selatan",
        -3.326,
        114.5896,
    ),
    (
        "52.71.01.1001",
        "Mataram Barat",
        "52.71.05.1001",
        "Mataram Barat",
        "Selaparang",
        "Kota Mataram",
        "Nusa Tenggara Barat",
        -8.5838,
        116.1048,
    ),
)


def upgrade() -> None:
    bind = op.get_bind()
    for old, old_village, code, village, district, regency, province, lat, lon in FIXES:
        key = {"old": old, "old_village": old_village, "code": code}
        wrong = bind.execute(
            sa.text("SELECT 1 FROM regions WHERE adm4_code = :old AND village = :old_village"), key
        ).scalar()
        if wrong is None:
            continue
        bind.execute(sa.text("UPDATE farms SET adm4_code = :code WHERE adm4_code = :old"), key)
        exists = bind.execute(
            sa.text("SELECT 1 FROM regions WHERE adm4_code = :code"), key
        ).scalar()
        if exists is not None:
            bind.execute(sa.text("DELETE FROM regions WHERE adm4_code = :old"), key)
            continue
        bind.execute(
            sa.text(
                "UPDATE regions SET adm4_code = :code, village = :village, "
                "district = :district, regency = :regency, province = :province, "
                "lat = :lat, lon = :lon, updated_at = now() WHERE adm4_code = :old"
            ),
            {
                **key,
                "village": village,
                "district": district,
                "regency": regency,
                "province": province,
                "lat": lat,
                "lon": lon,
            },
        )


def downgrade() -> None:
    """Koreksi data; kode yang salah sengaja tidak dikembalikan."""
