"""Send one real push to one device, to prove the Firebase setup works.

    python scripts/send_test_push.py <fcm-token>

Needs ``TANAMI_FCM_CREDENTIALS_FILE`` (or ``_JSON``); the token is the one the
app registers with ``POST /devices``. No database, and nothing is stored. The
payload is data-only like the real reminders (design 15), so the phone shows a
notification only if the app builds one from it.
"""

from __future__ import annotations

import argparse
import asyncio

from app.core.config import Settings
from app.providers.push import FcmV1PushProvider, PushOutcome, load_fcm_credentials

PAYLOAD = {
    "type": "reminder",
    "reminder_id": "00000000-0000-0000-0000-000000000000",
    "reminder_type": "general",
    "priority": "high",
    "title": "Uji notifikasi Tanami",
    "body": "Kalau pesan ini muncul, notifikasi sudah tersambung.",
    "deeplink": "tanami://reminders",
}


async def send(token: str) -> PushOutcome:
    credentials = load_fcm_credentials(Settings())
    if credentials is None:
        raise SystemExit("Isi TANAMI_FCM_CREDENTIALS_FILE dulu; tanpa itu push hanya dicatat.")
    provider = FcmV1PushProvider(credentials)
    try:
        return await provider.send(token=token, data=PAYLOAD)
    finally:
        await provider.aclose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Kirim satu notifikasi uji ke satu HP.")
    parser.add_argument("token", help="token FCM dari aplikasi")
    outcome = asyncio.run(send(parser.parse_args().token))
    print(f"FCM: {outcome.value}")
    if outcome is not PushOutcome.SENT:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
