from __future__ import annotations

from starlette.testclient import TestClient

from app.main import app


def _concrete(path: str) -> str:
    return "/" + "/".join("zzz" if segment.startswith("{") else segment for segment in path.strip("/").split("/"))


def _matches(template: str, path: str) -> bool:
    template_segments = template.strip("/").split("/")
    path_segments = path.strip("/").split("/")
    if len(template_segments) != len(path_segments):
        return False
    return all(
        expected.startswith("{") or expected == actual
        for expected, actual in zip(template_segments, path_segments)
    )


def test_no_route_is_shadowed_or_duplicated():
    routes: list[tuple[str, str]] = []
    for route in app.routes:
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if not path or not methods:
            continue
        for method in methods:
            if method in {"GET", "POST", "PATCH", "PUT", "DELETE"}:
                routes.append((method, path))
    seen: set[tuple[str, str]] = set()
    problems: list[str] = []
    for index, (method, path) in enumerate(routes):
        if (method, path) in seen:
            problems.append(f"duplicate {method} {path}")
        seen.add((method, path))
        concrete = _concrete(path)
        for earlier_method, earlier_path in routes[:index]:
            if (
                earlier_method == method
                and earlier_path != path
                and _matches(earlier_path, concrete)
            ):
                problems.append(f"{method} {concrete} shadowed by {earlier_path}")
                break
    assert problems == []


def test_builtin_protocol_library_is_reachable():
    client = TestClient(app)
    response = client.get("/api/imagina/protocol-studio/protocols/builtin")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["protocols"]
    assert body["not_clinical"] is True


def test_engine_and_studio_protocol_lists_keep_distinct_paths():
    client = TestClient(app)
    engine = client.get("/api/imagina/protocols/contract-user")
    assert engine.status_code == 200, engine.text
    assert engine.json() == {"protocols": []}
    studio = client.get("/api/imagina/protocol-studio/protocols/user/contract-user")
    assert studio.status_code == 200, studio.text
    assert studio.json() == {"protocols": []}
