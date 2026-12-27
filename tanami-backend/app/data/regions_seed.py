"""A small, real slice of the Kemendagri village list (``design.md`` 9.2).

The production table is loaded from the official code list; this seed exists so
a fresh database can create a farm, resolve coordinates and search a village
without an offline import step. Codes follow Kepmendagri 300.2.2-2430/2025 and
each one was checked against the BMKG forecast API on 2026-12-27: name and
coordinates are the ones BMKG returns for that code. A wrong code is silent (the
farm simply shows another village's weather), so check new rows the same way.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RegionSeed:
    adm4_code: str
    village: str
    district: str
    regency: str
    province: str
    lat: float | None = None
    lon: float | None = None


# A spread across Java, Sumatra, Sulawesi and Bali so `/regions/resolve` has a
# plausible answer anywhere a demo farm is likely to be placed.
REGIONS: tuple[RegionSeed, ...] = (
    # DKI Jakarta
    RegionSeed(
        "31.71.01.1001",
        "Gambir",
        "Gambir",
        "Kota Adm. Jakarta Pusat",
        "DKI Jakarta",
        -6.1764,
        106.8267,
    ),
    RegionSeed(
        "31.71.01.1002",
        "Cideng",
        "Gambir",
        "Kota Adm. Jakarta Pusat",
        "DKI Jakarta",
        -6.173,
        106.8083,
    ),
    # Jawa Barat
    RegionSeed(
        "32.73.09.1003", "Citarum", "Bandung Wetan", "Kota Bandung", "Jawa Barat", -6.9044, 107.6164
    ),
    RegionSeed(
        "32.73.10.1005", "Cibadak", "Astanaanyar", "Kota Bandung", "Jawa Barat", -6.9232, 107.5959
    ),
    RegionSeed(
        "32.04.30.2007", "Cikawao", "Pacet", "Kab. Bandung", "Jawa Barat", -7.1258, 107.7386
    ),
    RegionSeed(
        "32.05.28.2001", "Cisompet", "Cisompet", "Kab. Garut", "Jawa Barat", -7.5488, 107.8146
    ),
    RegionSeed(
        "32.05.22.2001", "Cikajang", "Cikajang", "Kab. Garut", "Jawa Barat", -7.3611, 107.8066
    ),
    RegionSeed(
        "32.16.22.2005",
        "Cibarusah Kota",
        "Cibarusah",
        "Kab. Bekasi",
        "Jawa Barat",
        -6.4343,
        107.081,
    ),
    # Jawa Tengah
    RegionSeed(
        "33.74.01.1014",
        "Pindrikan Kidul",
        "Semarang Tengah",
        "Kota Semarang",
        "Jawa Tengah",
        -6.9808,
        110.4075,
    ),
    RegionSeed(
        "33.08.18.2001", "Grabag", "Grabag", "Kab. Magelang", "Jawa Tengah", -7.3681, 110.3186
    ),
    RegionSeed("33.09.03.2013", "Cepogo", "Cepogo", "Kab. Boyolali", "Jawa Tengah", -7.5, 110.5163),
    # DI Yogyakarta
    RegionSeed(
        "34.71.05.1001",
        "Sosromenduran",
        "Gedongtengen",
        "Kota Yogyakarta",
        "DI Yogyakarta",
        -7.7917,
        110.3637,
    ),
    RegionSeed(
        "34.04.16.2004", "Pakembinangun", "Pakem", "Kab. Sleman", "DI Yogyakarta", -7.659, 110.4235
    ),
    RegionSeed(
        "34.02.01.2002", "Trimurti", "Srandakan", "Kab. Bantul", "DI Yogyakarta", -7.9389, 110.254
    ),
    # Jawa Timur
    RegionSeed(
        "35.73.02.1004", "Kiduldalem", "Klojen", "Kota Malang", "Jawa Timur", -7.9805, 112.6343
    ),
    RegionSeed("35.07.05.1007", "Dampit", "Dampit", "Kab. Malang", "Jawa Timur", -8.2092, 112.7664),
    RegionSeed("35.25.12.2012", "Bungah", "Bungah", "Kab. Gresik", "Jawa Timur", -7.0511, 112.571),
    # Bali
    RegionSeed(
        "51.71.03.1005", "Dauh Puri", "Denpasar Barat", "Kota Denpasar", "Bali", -8.6648, 115.217
    ),
    RegionSeed("51.03.06.2005", "Canggu", "Kuta Utara", "Kab. Badung", "Bali", -8.6404, 115.1421),
    RegionSeed("51.04.02.2007", "Bedulu", "Blahbatuh", "Kab. Gianyar", "Bali", -8.5286, 115.2978),
    # Sumatera Utara
    RegionSeed(
        "12.71.05.1001", "Kesawan", "Medan Barat", "Kota Medan", "Sumatera Utara", 3.5928, 98.6762
    ),
    RegionSeed(
        "12.06.02.1008", "Gundaling I", "Berastagi", "Kab. Karo", "Sumatera Utara", 3.1966, 98.5065
    ),
    # Sumatera Barat
    RegionSeed(
        "13.71.03.1008",
        "Belakang Tangsi",
        "Padang Barat",
        "Kota Padang",
        "Sumatera Barat",
        -0.9556,
        100.3557,
    ),
    RegionSeed(
        "13.06.08.2002", "Tabek Panjang", "Baso", "Kab. Agam", "Sumatera Barat", -0.2699, 100.467
    ),
    # Sumatera Selatan
    RegionSeed(
        "16.71.05.1001",
        "Delapan-belas Ilir",
        "Ilir Timur Satu",
        "Kota Palembang",
        "Sumatera Selatan",
        -2.9852,
        104.7591,
    ),
    RegionSeed(
        "16.02.05.1002",
        "Kayuagung",
        "Kayu Agung",
        "Kab. Ogan Komering Ilir",
        "Sumatera Selatan",
        -3.375,
        104.8457,
    ),
    # Lampung
    RegionSeed(
        "18.71.17.1003",
        "Tanjungkarang",
        "Enggal",
        "Kota Bandar Lampung",
        "Lampung",
        -5.4131,
        105.258,
    ),
    # Sulawesi Selatan
    RegionSeed(
        "73.71.03.1002",
        "Bara Baraya",
        "Makassar",
        "Kota Makassar",
        "Sulawesi Selatan",
        -5.144,
        119.4288,
    ),
    RegionSeed(
        "73.06.03.1002", "Cikoro", "Tompobulu", "Kab. Gowa", "Sulawesi Selatan", -5.4047, 119.8957
    ),
    # Sulawesi Utara
    RegionSeed(
        "71.71.02.1003",
        "Tumumpa Satu",
        "Tuminting",
        "Kota Manado",
        "Sulawesi Utara",
        1.5213,
        124.8483,
    ),
    # Kalimantan Selatan
    RegionSeed(
        "63.71.05.1001",
        "Kertak Baru Ilir",
        "Banjarmasin Tengah",
        "Kota Banjarmasin",
        "Kalimantan Selatan",
        -3.326,
        114.5896,
    ),
    # Nusa Tenggara Barat
    RegionSeed(
        "52.71.05.1001",
        "Mataram Barat",
        "Selaparang",
        "Kota Mataram",
        "Nusa Tenggara Barat",
        -8.5838,
        116.1048,
    ),
)


def region_rows() -> list[dict[str, object]]:
    return [
        {
            "adm4_code": seed.adm4_code,
            "village": seed.village,
            "district": seed.district,
            "regency": seed.regency,
            "province": seed.province,
            "lat": seed.lat,
            "lon": seed.lon,
        }
        for seed in REGIONS
    ]
