"""Light load test (tqa.md 7 and 10).

Twenty farmers use the app at the same time: sign in, browse, write, and upload
leaf photos. Passes when the ordinary API answers within 500 ms and a scan
within 3 s, both at the 95th percentile, without a single failed request.

    python scripts/load_test.py                         # http://127.0.0.1:8000
    python scripts/load_test.py --photo daun.jpg        # a real leaf, real model

The defaults stay inside the production rate limits (design 10.3), so the test
runs against an unmodified configuration. It creates throwaway accounts and
deletes them afterwards; use a local or staging backend, never production.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import math
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from random import random
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from PIL import Image

API_P95_MS = 500.0
SCAN_P95_MS = 3000.0

VILLAGE = "31.71.01.1001"
PASSWORD = "uji-beban-tanami-1"  # noqa: S105 - throwaway accounts
# Password hashing is deliberately expensive and login is limited to 5 per
# minute per IP, so sign-ins arrive in small groups rather than all at once.
AUTH_CONCURRENCY = 5


@dataclass
class User:
    username: str
    headers: dict[str, str] = field(default_factory=dict)
    farm_id: str = ""
    plant_id: str = ""


@dataclass
class Recorder:
    client: httpx.AsyncClient
    samples: dict[tuple[str, str], list[float]] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)

    async def send(
        self, group: str, name: str, method: str, url: str, *, expect: int = 200, **kwargs: Any
    ) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            response = await self.client.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            self.failures.append(f"{name}: {type(exc).__name__}")
            return {}
        elapsed = (time.perf_counter() - started) * 1000
        self.samples.setdefault((group, name), []).append(elapsed)
        if response.status_code != expect:
            self.failures.append(f"{name}: HTTP {response.status_code} {response.text[:160]}")
            return {}
        body: dict[str, Any] = response.json()
        return body

    def group(self, name: str) -> list[float]:
        return [ms for (group, _), values in self.samples.items() if group == name for ms in values]


def percentile(values: list[float], share: float) -> float:
    """Nearest-rank percentile: an observed value, never an interpolated one."""
    ordered = sorted(values)
    return ordered[max(math.ceil(share * len(ordered)) - 1, 0)]


def sample_photo() -> bytes:
    """1280 x 960 with sensor-like noise, so JPEG size and decode cost are realistic."""
    noise = Image.effect_noise((1280, 960), 28)
    photo = Image.merge(
        "RGB", (noise.point(lambda v: v // 3), noise, noise.point(lambda v: v // 4))
    )
    buffer = io.BytesIO()
    photo.save(buffer, format="JPEG", quality=80)
    return buffer.getvalue()


async def sign_up(rec: Recorder, user: User, gate: asyncio.Semaphore) -> None:
    async with gate:
        account = await rec.send(
            "auth",
            "POST /auth/register",
            "POST",
            "/api/v1/auth/register",
            expect=201,
            json={
                "email": f"{user.username}@example.com",
                "username": user.username,
                "full_name": "Uji Beban",
                "password": PASSWORD,
                "consent_training_data": False,
            },
        )
    if not account:
        return
    user.headers = {"Authorization": f"Bearer {account['data']['access_token']}"}
    farm = await rec.send(
        "api",
        "POST /farms",
        "POST",
        "/api/v1/farms",
        expect=201,
        headers=user.headers,
        json={"name": "Kebun Uji", "adm4_code": VILLAGE},
    )
    if not farm:
        return
    user.farm_id = farm["data"]["id"]
    planted = datetime.now(UTC).date() - timedelta(days=200)
    plant = await rec.send(
        "api",
        "POST /farms/{id}/plants",
        "POST",
        f"/api/v1/farms/{user.farm_id}/plants",
        expect=201,
        headers=user.headers,
        json={
            "label": "Mangga Uji",
            "variety": "Mangga Arumanis",
            "nursery_started_at": planted.isoformat(),
        },
    )
    if plant:
        user.plant_id = plant["data"]["id"]


async def log_in(rec: Recorder, user: User) -> None:
    await rec.send(
        "auth",
        "POST /auth/login",
        "POST",
        "/api/v1/auth/login",
        json={"username": user.username, "password": PASSWORD},
    )


def screens(user: User) -> list[tuple[str, str]]:
    """What the app requests while a farmer browses."""
    plant = f"/api/v1/plants/{user.plant_id}"
    return [
        ("GET /home", "/api/v1/home"),
        ("GET /farms", "/api/v1/farms"),
        ("GET /farms/{id}/plants", f"/api/v1/farms/{user.farm_id}/plants"),
        ("GET /farms/{id}/weather", f"/api/v1/farms/{user.farm_id}/weather"),
        ("GET /plants/{id}", plant),
        ("GET /plants/{id}/progress", f"{plant}/progress"),
        ("GET /plants/{id}/timeline", f"{plant}/timeline"),
        ("GET /plants/{id}/stats", f"{plant}/stats"),
        ("GET /scans", "/api/v1/scans"),
        ("GET /reminders", "/api/v1/reminders"),
        ("GET /diseases", "/api/v1/diseases?commodity_code=mango"),
        ("GET /forum/posts", "/api/v1/forum/posts"),
    ]


async def browse(rec: Recorder, user: User, rounds: int, pause: float, group: str = "api") -> None:
    await asyncio.sleep(random() * pause)  # noqa: S311 - spreads the users, not a secret
    for _ in range(rounds):
        for name, url in screens(user):
            await rec.send(group, name, "GET", url, headers=user.headers)
            await asyncio.sleep(pause)


async def write(rec: Recorder, user: User) -> None:
    await rec.send(
        "api",
        "POST /plants/{id}/care-logs",
        "POST",
        f"/api/v1/plants/{user.plant_id}/care-logs",
        expect=201,
        headers=user.headers,
        json={"action": "watering", "performed_at": datetime.now(UTC).isoformat()},
    )
    post = await rec.send(
        "api",
        "POST /forum/posts",
        "POST",
        "/api/v1/forum/posts",
        expect=201,
        headers=user.headers,
        json={"title": "Uji beban forum", "body": "Posting sementara.", "commodity_code": "mango"},
    )
    if post:
        await rec.send(
            "api",
            "POST /forum/posts/{id}/comments",
            "POST",
            f"/api/v1/forum/posts/{post['data']['id']}/comments",
            expect=201,
            headers=user.headers,
            json={"body": "Komentar sementara."},
        )


async def scan(rec: Recorder, user: User, photo: bytes, count: int, pause: float) -> None:
    for _ in range(count):
        key = str(uuid4())
        await rec.send(
            "scan",
            "POST /scans",
            "POST",
            "/api/v1/scans",
            expect=201,
            headers={**user.headers, "Idempotency-Key": key},
            data={"type": "disease", "client_uuid": key, "plant_id": user.plant_id},
            files={"image": ("daun.jpg", photo, "image/jpeg")},
        )
        await asyncio.sleep(pause)


async def everyone(users: list[User], action: Callable[[User], Awaitable[None]]) -> None:
    await asyncio.gather(*(action(user) for user in users))


async def run(args: argparse.Namespace) -> int:
    photo = args.photo.read_bytes() if args.photo else sample_photo()
    users = [User(f"beban_{uuid4().hex[:12]}") for _ in range(args.users)]
    limits = httpx.Limits(max_connections=args.users * 2, max_keepalive_connections=args.users * 2)
    async with httpx.AsyncClient(
        base_url=args.base_url, timeout=60, limits=limits, trust_env=False
    ) as client:
        ready = (await client.get("/readyz")).json()
        print(f"{args.base_url}: {ready['status']} {ready['checks']}")
        print(f"{args.users} pengguna, jeda {args.pause:g} detik, foto {len(photo) // 1024} KB\n")
        rec = Recorder(client)
        gate = asyncio.Semaphore(AUTH_CONCURRENCY)
        try:
            await everyone(users, lambda user: sign_up(rec, user, gate))
            if any(not user.plant_id for user in users):
                print("Persiapan akun gagal:", *rec.failures[:5], sep="\n  ")
                return 1
            await everyone(users[:AUTH_CONCURRENCY], lambda user: log_in(rec, user))
            # The forecast is fetched once per village; 20 cold calls at the same
            # instant would only measure (and annoy) BMKG.
            await client.get(f"/api/v1/farms/{users[0].farm_id}/weather", headers=users[0].headers)
            await everyone(users, lambda user: browse(rec, user, args.rounds, args.pause))
            await everyone(users, lambda user: write(rec, user))
            await asyncio.gather(
                everyone(users, lambda user: scan(rec, user, photo, args.scans, args.pause)),
                everyone(users, lambda user: browse(rec, user, 1, args.pause, "api saat scan")),
            )
        finally:
            for user in users:
                if user.headers:
                    await client.delete("/api/v1/users/me", headers=user.headers)
    return report(rec)


def report(rec: Recorder) -> int:
    print(f"{'Permintaan':<36}{'n':>6}{'p50':>9}{'p95':>9}{'maks':>9}  (ms)")
    for (group, name), values in sorted(rec.samples.items()):
        label = f"{name} *" if group == "api saat scan" else name
        print(
            f"{label:<36}{len(values):>6}{percentile(values, 0.5):>9.0f}"
            f"{percentile(values, 0.95):>9.0f}{max(values):>9.0f}"
        )
    print("* dikirim bersamaan dengan scan\n")

    passed = not rec.failures
    targets = (
        ("API biasa", "api", API_P95_MS),
        ("API saat scan berjalan", "api saat scan", API_P95_MS),
        ("Daftar dan masuk", "auth", API_P95_MS),
        ("Scan", "scan", SCAN_P95_MS),
    )
    for label, group, target in targets:
        p95 = percentile(rec.group(group), 0.95)
        passed = passed and p95 <= target
        verdict = "LULUS" if p95 <= target else "GAGAL"
        print(f"{verdict}  {label}: p95 {p95:.0f} ms (target {target:.0f} ms)")
    print(f"{'GAGAL' if rec.failures else 'LULUS'}  Permintaan gagal: {len(rec.failures)}")
    for failure in rec.failures[:10]:
        print(f"  {failure}")
    return 0 if passed else 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split(chr(10))[0])
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--users", type=int, default=20)
    parser.add_argument("--rounds", type=int, default=5, help="browsing rounds per user")
    parser.add_argument("--scans", type=int, default=5, help="scans per user")
    parser.add_argument(
        "--pause", type=float, default=0, help="seconds a user reads between requests (0 = stress)"
    )
    parser.add_argument("--photo", type=Path, help="a real leaf photo instead of noise")
    parser.add_argument("--allow-remote", action="store_true", help="permit a staging host")
    args = parser.parse_args()
    if urlsplit(args.base_url).hostname not in {"127.0.0.1", "localhost"} and not args.allow_remote:
        parser.error("host bukan lokal: tambahkan --allow-remote bila ini staging, bukan produksi")
    sys.exit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
