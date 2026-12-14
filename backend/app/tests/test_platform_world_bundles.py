"""World bundle export/import: portable recipes, not session or participant data."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.api import platform as platform_api
from app.core.platform.errors import (
    PlatformError,
    PlatformForbidden,
    PlatformInvalid,
    PlatformNotFound,
)
from app.core.platform.service import PlatformService
from app.core.platform.store import PlatformStore


@pytest.fixture
async def platform():
    root = (
        Path(__file__).resolve().parents[3]
        / ".pytest_tmp2"
        / "world_bundles"
        / uuid.uuid4().hex
    )
    root.mkdir(parents=True, exist_ok=True)
    service = PlatformService(PlatformStore(str(root / "platform.db")))
    await service.store.initialize()
    return service


async def _save(service: PlatformService, user_id: str = "maker") -> dict:
    return await service.save_world(
        user_id=user_id,
        name="Boardroom rehearsal",
        template_id="presentation_hall",
        seed=12345,
        time_of_day="evening",
        weather="storm",
    )


async def test_saved_world_rejects_blank_name_and_pseudonym(platform):
    with pytest.raises(PlatformInvalid, match="name"):
        await platform.save_world(
            user_id="maker",
            name="   ",
            template_id="gallery",
            seed=1,
            time_of_day="dawn",
            weather="mist",
        )
    with pytest.raises(PlatformInvalid, match="user_id"):
        await platform.save_world(
            user_id="  ",
            name="Valid",
            template_id="gallery",
            seed=1,
            time_of_day="dawn",
            weather="mist",
        )
    world = await _save(platform)
    with pytest.raises(PlatformInvalid, match="name"):
        await platform.rename_world(world["world_id"], "maker", "   ")
    stored = await platform.store.get_world(world["world_id"])
    assert stored["name"] == "Boardroom rehearsal"


async def test_export_contains_recipe_without_pseudonym(platform):
    world = await _save(platform)
    bundle = await platform.export_saved_world(world["world_id"], "maker")

    assert bundle["schema_version"] == "imagina-world-bundle-v1"
    assert bundle["world"] == {
        "name": "Boardroom rehearsal",
        "template_id": "presentation_hall",
        "seed": 12345,
        "time_of_day": "evening",
        "weather": "storm",
        "authored_props": [],
    }
    encoded = json.dumps(bundle)
    assert "maker" not in encoded
    assert world["world_id"] not in encoded
    assert "objects" not in encoded


async def test_import_regenerates_same_recipe_under_new_owner(platform):
    source = await _save(platform)
    bundle = await platform.export_saved_world(source["world_id"], "maker")

    imported = await platform.import_saved_world("rehearser", bundle)

    assert imported["world_id"] != source["world_id"]
    assert imported["user_id"] == "rehearser"
    assert imported["name"] == source["name"]
    assert imported["template_id"] == source["template_id"]
    assert imported["seed"] == source["seed"]
    assert imported["weather"] == "storm"
    assert imported["world"]["objects"] == source["world"]["objects"]


async def test_export_refuses_other_pseudonym_and_missing_world(platform):
    world = await _save(platform, "maker")
    with pytest.raises(PlatformForbidden):
        await platform.export_saved_world(world["world_id"], "intruder")
    with pytest.raises(PlatformNotFound):
        await platform.export_saved_world("missing-world", "maker")


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda b: b.update(schema_version="imagina-world-bundle-v0"), "schema_version"),
        (lambda b: b["world"].update(name="   "), "name"),
        (lambda b: b["world"].update(template_id="nowhere"), "template"),
        (lambda b: b["world"].update(seed=2**31), "seed"),
        (lambda b: b["world"].update(seed=True), "seed"),
        (lambda b: b["world"].update(time_of_day=""), "time_of_day"),
        (lambda b: b["world"].update(weather=""), "weather"),
        (lambda b: b["world"].update(authored_props=[42]), "authored prop"),
        (lambda b: b.update(world=None), "world"),
    ],
)
async def test_import_rejects_invalid_bundles(platform, mutate, message):
    source = await _save(platform)
    bundle = await platform.export_saved_world(source["world_id"], "maker")
    mutate(bundle)
    with pytest.raises(PlatformInvalid, match=message):
        await platform.import_saved_world("rehearser", bundle)


@pytest.fixture
def api_client(platform, monkeypatch):
    app = FastAPI()
    app.include_router(platform_api.router)

    @app.exception_handler(PlatformError)
    async def handler(request, exc):
        return JSONResponse(
            status_code=exc.status_code, content={"detail": {"code": exc.code}}
        )

    monkeypatch.setattr(platform_api, "platform_service", platform)
    with TestClient(app) as client:
        yield client


def test_world_bundle_api_round_trip(api_client):
    saved = api_client.post(
        "/api/platform/worlds/saved",
        json={
            "user_id": "bundle-api",
            "name": "API world",
            "template_id": "gallery",
            "seed": 7,
            "time_of_day": "dawn",
            "weather": "mist",
        },
    )
    assert saved.status_code == 201, saved.text
    world_id = saved.json()["world_id"]

    exported = api_client.get(
        f"/api/platform/worlds/saved/{world_id}/export",
        params={"user_id": "bundle-api"},
    )
    assert exported.status_code == 200, exported.text
    bundle = exported.json()
    assert bundle["world"]["name"] == "API world"

    imported = api_client.post(
        "/api/platform/worlds/import",
        json={"user_id": "bundle-import", "bundle": bundle},
    )
    assert imported.status_code == 201, imported.text
    assert imported.json()["world_id"] != world_id
    assert imported.json()["user_id"] == "bundle-import"

    foreign = api_client.get(
        f"/api/platform/worlds/saved/{world_id}/export",
        params={"user_id": "bundle-import"},
    )
    assert foreign.status_code == 403

    bad = api_client.post(
        "/api/platform/worlds/import",
        json={
            "user_id": "bundle-import",
            "bundle": {**bundle, "schema_version": "imagina-world-bundle-v0"},
        },
    )
    assert bad.status_code == 422
