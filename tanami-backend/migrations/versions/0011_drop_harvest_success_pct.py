"""Hapus persentase keberhasilan panen.

Revision ID: 0011
Revises: 0010

``harvest_records.success_pct`` dihitung dari target kg tetap per komoditas.
Kualitas panen sekarang dipilih pengguna lewat dropdown, jadi kolom ini dibuang.
Kategori (``quality``) dan jumlah (``quantity_kg``) tidak disentuh. Downgrade
menambahkan kembali kolom kosong; nilainya tidak dipulihkan.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("harvest_records", "success_pct")


def downgrade() -> None:
    op.add_column("harvest_records", sa.Column("success_pct", sa.Numeric(6, 2), nullable=True))
