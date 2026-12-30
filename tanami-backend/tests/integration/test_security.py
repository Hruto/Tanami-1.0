"""Access control over the whole API (tqa.md 9).

The route lists come from the OpenAPI schema, so a route added later is covered
without touching this file, and fails here if it forgets its access check.
"""

from __future__ import annotations

import base64
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest
from app.core.security import create_access_token
from app.core.state import AppState
from app.main import create_app
from app.models.reminder import Reminder
from app.models.user import User
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from tests.helpers import (
    auth_headers,
    create_farm,
    create_plant,
    image_bytes,
    register,
    upload_scan,
)

API = "/api/v1"

# Everything a visitor may reach without signing in. Adding to this list is a
# product decision, not a fix for a failing test.
PUBLIC = {
    "POST /auth/login",
    "POST /auth/logout",  # the refresh token in the body is the credential
    "POST /auth/refresh",
    "POST /auth/register",
    "GET /crop-profiles",
    "GET /forum/categories",
    "GET /forum/posts",
    "GET /forum/posts/{post_id}",
    "GET /forum/posts/{post_id}/comments",
    "GET /plant-types",
    "GET /regions/resolve",
    "GET /regions/search",
}

NEW_PLANT = {
    "label": "Sisipan",
    "variety": "Mangga Harum Manis",
    "nursery_started_at": "2026-08-01",
}
# A valid body per route, so a refusal is about access and not about validation.
BODIES: dict[str, dict[str, Any]] = {
    "PATCH /disease-episodes/{episode_id}": {"status": "resolved"},
    "PATCH /farms/{farm_id}": {"name": "Diambil alih"},
    "POST /farms/{farm_id}/plants": NEW_PLANT,
    "PATCH /plants/{plant_id}": {"label": "Diambil alih"},
    "POST /plants/{plant_id}/care-logs": {"action": "watering"},
    "POST /plants/{plant_id}/end": {"reason": "cut_down"},
    "POST /plants/{plant_id}/harvests": {"quality": "normal"},
    "PATCH /plants/{plant_id}/harvests/{harvest_id}": {"quality": "normal"},
    "PATCH /plants/{plant_id}/irrigation": {"schedule": "daily"},
    "PATCH /reminders/{reminder_id}": {"status": "done"},
    "PUT /scans/{scan_id}/feedback": {"value": "correct"},
}
UPLOADS = {
    "POST /farms/{farm_id}/plants/with-photo": "photo",
    "POST /plants/{plant_id}/photos": "image",
}


def operations(state: AppState) -> list[str]:
    paths = create_app(state=state).openapi()["paths"]
    return sorted(
        f"{method.upper()} {path.removeprefix(API)}"
        for path, item in paths.items()
        if path.startswith(API)
        for method in item
        if method in {"get", "post", "put", "patch", "delete"}
    )


async def call(
    client: AsyncClient, operation: str, ids: dict[str, str], headers: dict[str, str] | None = None
) -> Response:
    method, path = operation.split(" ")
    url = re.sub(r"\{(\w+)\}", lambda match: ids.get(match[1], str(uuid4())), path)
    body: dict[str, Any] = {}
    if operation in UPLOADS:
        body = {
            "files": {UPLOADS[operation]: ("a.jpg", image_bytes(), "image/jpeg")},
            "data": NEW_PLANT,
        }
    elif operation in BODIES:
        body = {"json": BODIES[operation]}
    return await client.request(method, f"{API}{url}", headers=headers, **body)


async def test_only_the_public_routes_answer_without_a_token(
    client: AsyncClient, state: AppState
) -> None:
    open_routes = {
        operation
        for operation in operations(state)
        if (await call(client, operation, {})).status_code != 401
    }
    assert open_routes == PUBLIC, open_routes ^ PUBLIC


async def test_staff_routes_refuse_other_roles(
    client: AsyncClient, state: AppState, session: AsyncSession
) -> None:
    tokens = await register(client)
    headers = auth_headers(tokens)
    staff = [op for op in operations(state) if re.search(r" /(admin|moderation|review)/", op)]
    assert len(staff) >= 13

    for operation in staff:
        response = await call(client, operation, {}, headers)
        assert response.status_code == 403, f"petani: {operation}"

    # The role lives in the database, so the same token works after a promotion.
    me = (await client.get(f"{API}/users/me", headers=headers)).json()["data"]
    user = await session.get(User, UUID(me["id"]))
    assert user is not None
    user.role = "moderator"
    await session.commit()
    allowed = {
        operation
        for operation in staff
        if (await call(client, operation, {}, headers)).status_code != 403
    }
    # Every staff role reads the totals (design.md 9); changing anything is admin only.
    assert {op for op in allowed if " /admin/" in op} == {"GET /admin/overview"}
    assert {operation for operation in staff if " /moderation/" in operation} <= allowed


async def test_nobody_reaches_another_farmers_data(
    client: AsyncClient, state: AppState, session: AsyncSession
) -> None:
    owner = auth_headers(await register(client))
    intruder = auth_headers(await register(client))

    async def make(url: str, **body: Any) -> str:
        response = await client.post(f"{API}{url}", headers=owner, **body)
        assert response.status_code in {200, 201}, response.text
        return str(response.json()["data"]["id"])

    me = (await client.get(f"{API}/users/me", headers=owner)).json()["data"]
    farm = await create_farm(client, owner)
    plant = await create_plant(client, owner, farm["id"])
    plant_url = f"/plants/{plant['id']}"
    scan = (await upload_scan(client, owner, plant_id=plant["id"])).json()["data"]
    await client.post(f"{API}/scans/{scan['id']}/confirm-disease", headers=owner)
    episodes = await client.get(f"{API}{plant_url}/disease-episodes", headers=owner)
    reminder = Reminder(
        user_id=UUID(me["id"]),
        type="general",
        title="Punya pemilik",
        body="Isi",
        dedupe_key=uuid4().hex,
    )
    session.add(reminder)
    await session.commit()

    photo = {"image": ("a.jpg", image_bytes(), "image/jpeg")}
    ids = {
        "farm_id": farm["id"],
        "plant_id": plant["id"],
        "scan_id": scan["id"],
        "episode_id": episodes.json()["data"][0]["id"],
        "log_id": await make(f"{plant_url}/care-logs", json={"action": "watering"}),
        "photo_id": await make(f"{plant_url}/photos", files=photo),
        "device_id": await make("/devices", json={"fcm_token": "t" * 40, "platform": "android"}),
        "reminder_id": str(reminder.id),
    }
    owned = [
        operation
        for operation in operations(state)
        if re.search(r"\{(farm|plant|scan|episode|device|reminder)_id\}", operation)
    ]
    assert len(owned) >= 34

    async def snapshot() -> list[str]:
        """What the owner sees; it must survive every attempt below."""
        bodies = []
        for operation in owned:
            if operation.startswith("GET "):
                response = await call(client, operation, ids, owner)
                assert response.status_code == 200, f"{operation}: {response.text}"
                bodies.append(json.dumps(response.json()["data"], sort_keys=True))
        return bodies

    before = await snapshot()
    for operation in owned:
        response = await call(client, operation, ids, intruder)
        assert response.status_code == 404, f"{operation}: {response.status_code} {response.text}"

    # Own parent, foreign child: the child must belong to the parent in the URL.
    own_farm = await create_farm(client, intruder)
    own_plant = await create_plant(client, intruder, own_farm["id"])
    mixed = {**ids, "plant_id": own_plant["id"]}
    for operation in (
        "DELETE /plants/{plant_id}/care-logs/{log_id}",
        "DELETE /plants/{plant_id}/photos/{photo_id}",
    ):
        assert (await call(client, operation, mixed, intruder)).status_code == 404, operation
    assert (await upload_scan(client, intruder, plant_id=plant["id"])).status_code == 404
    assert await snapshot() == before


@pytest.mark.parametrize("forgery", ["none", "other_key", "expired", "issuer", "no_session"])
async def test_forged_tokens_are_refused(
    client: AsyncClient, state: AppState, forgery: str
) -> None:
    tokens = await register(client)
    genuine = tokens["access_token"]
    secret, issuer = state.settings.jwt_secret, state.settings.jwt_issuer
    claims = jwt.decode(genuine, secret, algorithms=["HS256"], issuer=issuer)

    if forgery == "none":
        header = base64.urlsafe_b64encode(json.dumps({"alg": "none"}).encode()).rstrip(b"=")
        token = f"{header.decode()}.{genuine.split('.')[1]}."
    elif forgery == "other_key":
        token = jwt.encode({**claims, "role": "admin"}, "x" * 40, algorithm="HS256")
    elif forgery == "issuer":
        token = jwt.encode({**claims, "iss": "orang-lain"}, secret, algorithm="HS256")
    else:
        token, _ = create_access_token(
            user_id=UUID(claims["sub"]),
            role="farmer",
            session_id=claims["sid"] if forgery == "expired" else uuid4().hex,
            secret=secret,
            algorithm="HS256",
            issuer=issuer,
            ttl_seconds=900,
            now=datetime.now(UTC) - timedelta(hours=1) if forgery == "expired" else None,
        )

    me = f"{API}/users/me"
    assert (await client.get(me, headers=auth_headers(tokens))).status_code == 200
    response = await client.get(me, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
