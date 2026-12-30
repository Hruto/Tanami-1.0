"""Database backup, restore and restore drill (tqa.md 11).

    python scripts/db_backup.py backup                    # dump, check, prune
    python scripts/db_backup.py verify                    # prove the newest dump restores
    python scripts/db_backup.py restore FILE --into NAME  # into a NEW database

The connection comes from ``TANAMI_DATABASE_URL``. ``restore`` refuses an
existing database, so it can never overwrite live data; switching the API to the
restored copy is a separate, deliberate step (docs/runbook.md).

Standard library plus the PostgreSQL client tools only, so the same file runs in
the slim ``backup`` container, from cron, and on a laptop (``--pg-bin``).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import uuid4

PATTERN = f"tanami-{'[0-9]' * 8}T{'[0-9]' * 6}Z.dump"
STAMP = "tanami-%Y%m%dT%H%M%SZ.dump"


class BackupError(Exception):
    pass


class Postgres:
    """The client tools, with credentials in the environment, never in argv."""

    def __init__(self, url: str, pg_bin: Path | None = None) -> None:
        parts = urlsplit(url)
        self.database = parts.path.lstrip("/")
        if not parts.hostname or not self.database:
            raise BackupError("TANAMI_DATABASE_URL kosong atau tidak valid")
        self.pg_bin = pg_bin
        self.env = {
            **os.environ,
            "PGHOST": parts.hostname,
            "PGPORT": str(parts.port or 5432),
            "PGUSER": unquote(parts.username or "postgres"),
            "PGPASSWORD": unquote(parts.password or ""),
        }

    def run(self, tool: str, *args: str) -> str:
        program = str(self.pg_bin / tool) if self.pg_bin else tool
        try:
            done = subprocess.run(  # noqa: S603 - fixed tool names, no shell
                [program, *args], env=self.env, capture_output=True, text=True, check=False
            )
        except FileNotFoundError as exc:
            raise BackupError(f"{tool} tidak ditemukan; pasang postgresql-client 16") from exc
        if done.returncode != 0:
            raise BackupError(f"{tool} gagal: {done.stderr.strip()[-800:]}")
        return done.stdout

    def query(self, database: str, sql: str) -> list[str]:
        out = self.run("psql", "-XAt", "-v", "ON_ERROR_STOP=1", "-d", database, "-c", sql)
        return out.splitlines()

    def row_counts(self, database: str) -> dict[str, int]:
        tables = self.query(
            database, "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"
        )
        union = " UNION ALL ".join(
            f"SELECT '{name}', count(*) FROM public.\"{name}\""  # noqa: S608 - names from pg_tables
            for name in tables
        )
        rows = self.query(database, union) if tables else []
        return {name: int(count) for name, count in (row.split("|") for row in rows)}


def newest(directory: Path) -> Path:
    dumps = sorted(directory.glob(PATTERN))
    if not dumps:
        raise BackupError(f"belum ada backup di {directory}")
    return dumps[-1]


def backup(pg: Postgres, directory: Path, keep_days: int, now: datetime | None = None) -> Path:
    moment = now or datetime.now(UTC)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / moment.strftime(STAMP)
    # A crash halfway must not leave something that looks like a backup.
    partial = target.with_suffix(".partial")
    try:
        pg.run(
            "pg_dump", "-Fc", "--no-owner", "--no-privileges", "-d", pg.database, "-f", str(partial)
        )
        if "TABLE DATA public users" not in pg.run("pg_restore", "--list", str(partial)):
            raise BackupError("dump tidak memuat tabel users")
        partial.chmod(0o600)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)

    cutoff = moment - timedelta(days=keep_days)
    for old in directory.glob(PATTERN):
        taken = datetime.strptime(old.name, STAMP).replace(tzinfo=UTC)
        if taken < cutoff:
            old.unlink()
    return target


def restore(pg: Postgres, dump: Path, database: str) -> None:
    if not dump.is_file():
        raise BackupError(f"berkas tidak ada: {dump}")
    pg.run("createdb", "--template=template0", database)
    pg.run(
        "pg_restore", "--exit-on-error", "--no-owner", "--no-privileges", "-d", database, str(dump)
    )


def verify(pg: Postgres, dump: Path) -> dict[str, tuple[int, int]]:
    """Restore into a scratch database and compare it with the live one.

    Returns ``{table: (live, restored)}``. Live rows may have been added since the
    dump, so a smaller count is fine; a missing table, an empty table that has
    live rows, or another schema version is not.
    """
    scratch = f"tanami_drill_{uuid4().hex[:12]}"
    try:
        restore(pg, dump, scratch)
        live, copy = pg.row_counts(pg.database), pg.row_counts(scratch)
        version = "SELECT version_num FROM alembic_version"
        if pg.query(pg.database, version) != pg.query(scratch, version):
            raise BackupError("versi migrasi backup berbeda dari database yang berjalan")
    finally:
        pg.run("dropdb", "--if-exists", scratch)
    lost = [name for name, count in live.items() if name not in copy or (count and not copy[name])]
    if lost:
        raise BackupError(f"tabel hilang atau kosong setelah dipulihkan: {', '.join(lost)}")
    return {name: (count, copy[name]) for name, count in live.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split(chr(10))[0])
    parser.add_argument("--dir", type=Path, default=Path("backups"))
    parser.add_argument("--pg-bin", type=Path, help="folder holding pg_dump, psql, ...")
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("backup")
    make.add_argument("--keep-days", type=int, default=7)
    check = commands.add_parser("verify")
    check.add_argument("file", type=Path, nargs="?")
    load = commands.add_parser("restore")
    load.add_argument("file", type=Path)
    load.add_argument("--into", required=True, help="name of the new database")
    args = parser.parse_args()

    started = time.perf_counter()
    try:
        pg = Postgres(os.environ.get("TANAMI_DATABASE_URL", ""), args.pg_bin)
        if args.command == "backup":
            made = backup(pg, args.dir, args.keep_days)
            print(f"Backup selesai: {made} ({made.stat().st_size / 1024:.0f} KB)")
        elif args.command == "verify":
            dump = args.file or newest(args.dir)
            for name, (live, copy) in verify(pg, dump).items():
                print(f"{name:<24}{live:>9}{copy:>9}{'' if live == copy else '  berbeda'}")
            print(f"Backup bisa dipulihkan: {dump}")
        else:
            restore(pg, args.file, args.into)
            print(f"Dipulihkan ke database baru: {args.into}")
    except BackupError as exc:
        print(f"GAGAL: {exc}", file=sys.stderr)
        return 1
    print(f"Lama: {time.perf_counter() - started:.1f} detik")
    return 0


if __name__ == "__main__":
    sys.exit(main())
