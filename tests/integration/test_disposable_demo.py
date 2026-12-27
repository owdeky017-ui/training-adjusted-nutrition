"""Exercise the demo startup and teardown without listening on a real port."""
import sys
from collections import OrderedDict

from fastapi.testclient import TestClient

import auth
import database
from main import app
from scripts import run_demo


def test_demo_uses_new_files_and_a_temporary_login(seeded_db, db_paths, monkeypatch, capsys):
    monkeypatch.setattr(run_demo.library, "CACHE", seeded_db.with_suffix(".json"))
    monkeypatch.setattr(auth, "_attempts", OrderedDict())
    monkeypatch.setattr(sys, "argv", ["scripts.run_demo"])
    db_paths["demo"].write_bytes(b"existing demo")
    previous = {path: path.read_bytes() for path in db_paths.values()}
    temporary = []

    def serve(name, host, port):
        assert (name, host, port) == ("main:app", "127.0.0.1", 8010)
        temporary.append(database.database_path())
        assert temporary[0].is_file() and temporary[0] not in previous
        secret = capsys.readouterr().out.strip().split()[-1]
        with TestClient(app, base_url="https://testserver",
                        headers={"X-Requested-With": "XMLHttpRequest"}) as client:
            response = client.post("/api/auth/login", json={
                "email": "demo@example.org", "password": secret,
            })
            assert response.status_code == 200
            assert client.get("/api/context").json()["demo"]
            assert len(client.get("/api/summary").json()["series"]) == 28

    monkeypatch.setattr(run_demo.uvicorn, "run", serve)
    run_demo.main()
    assert database.database_path() == seeded_db
    assert not temporary[0].exists()
    assert {path: path.read_bytes() for path in db_paths.values()} == previous
