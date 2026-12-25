from __future__ import annotations

import json
import urllib.error
import urllib.request

import pytest

from yearly_photo.server import LocalResourceServer, ResourceRegistry


@pytest.fixture()
def local_server(tmp_path):
    static = tmp_path / "dist"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<h1>Yearly Photo</h1>", encoding="utf-8")
    (static / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    resources = tmp_path / "resources"
    (resources / "fonts").mkdir(parents=True)
    (resources / "fonts" / "Demo.ttf").write_bytes(b"font-bytes")
    outside = tmp_path / "secret.txt"
    outside.write_text("do not serve", encoding="utf-8")
    photo = tmp_path / "thumb.jpg"
    photo.write_bytes(b"jpeg-bytes")
    registry = ResourceRegistry()
    registry.register("p_demo123", "thumb", photo)
    server = LocalResourceServer(static, resources, registry).start()
    yield server, registry
    server.stop()


def get(url: str):
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def test_static_and_health(local_server):
    server, _ = local_server
    assert server.port > 0
    status, headers, body = get(server.origin + "/")
    assert status == 200 and b"Yearly Photo" in body
    assert "text/html" in headers["Content-Type"]
    status, headers, _ = get(server.origin + "/assets/app.js")
    assert status == 200 and "javascript" in headers["Content-Type"]
    status, _, body = get(server.origin + "/fonts/Demo.ttf")
    assert status == 200 and body == b"font-bytes"
    status, _, body = get(server.origin + "/health")
    assert status == 200 and json.loads(body)["ok"] is True


def test_resource_requires_matching_session_and_token(local_server):
    server, _ = local_server
    good = f"{server.origin}/res/{server.session}/p_demo123/thumb?token={server.session}"
    status, headers, body = get(good)
    assert status == 200 and body == b"jpeg-bytes"
    assert "private" in headers["Cache-Control"]
    status, _, _ = get(f"{server.origin}/res/{server.session}/p_demo123/thumb?token=wrong")
    assert status == 403
    status, _, _ = get(f"{server.origin}/res/other/p_demo123/thumb?token=other")
    assert status == 403
    status, _, _ = get(f"{server.origin}/res/{server.session}/p_unknown/thumb?token={server.session}")
    assert status == 404


@pytest.mark.parametrize("suffix", ["../secret.txt", "%2e%2e/secret.txt", "..%2fsecret.txt", "assets/../../secret.txt"])
def test_path_traversal_never_serves_outside_file(local_server, suffix):
    server, _ = local_server
    status, _, body = get(server.origin + "/" + suffix)
    assert status in {403, 404}
    assert b"do not serve" not in body


def test_unknown_asset_is_404(local_server):
    server, _ = local_server
    status, _, _ = get(server.origin + "/missing.js")
    assert status == 404
