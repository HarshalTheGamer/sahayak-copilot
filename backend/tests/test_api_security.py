import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app


def _make_client(tmp_path: Path, monkeypatch, require_pin: bool = False):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "api_test.db"))
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("USE_VERTEXAI", "false")
    monkeypatch.setenv("SESSION_SECRET", "test-secret-key-at-least-32-chars-long-123456")
    monkeypatch.setenv("REQUIRE_MANAGER_PIN", "true" if require_pin else "false")
    monkeypatch.setenv("MANAGER_PIN", "9876")
    get_settings.cache_clear()
    return TestClient(create_app())


def test_security_headers_and_zero_secret_leak(tmp_path: Path, monkeypatch):
    with _make_client(tmp_path, monkeypatch) as client:
        r = client.get("/healthz")
        assert r.status_code == 200
        assert r.headers["x-content-options" if False else "x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert "content-security-policy" in r.headers

        cfg = client.get("/api/config")
        assert cfg.status_code == 200
        body = cfg.text
        assert "test-secret-key" not in body
        assert "9876" not in body


def test_auth_required_and_manager_rbac_enforced(tmp_path: Path, monkeypatch):
    with _make_client(tmp_path, monkeypatch, require_pin=True) as client:
        # Unauthenticated rejected
        assert client.get("/api/customers").status_code == 401
        # Tampered token rejected
        assert client.get("/api/customers", headers={"Authorization": "Bearer abc.def"}).status_code == 401

        # Teller session issued cleanly
        t_res = client.post("/api/auth/session", json={"role": "teller"})
        assert t_res.status_code == 200
        teller_token = t_res.json()["access_token"]

        # Wrong manager PIN rejected
        bad_mgr = client.post("/api/auth/session", json={"role": "branch_manager", "pin": "0000"})
        assert bad_mgr.status_code == 403

        # Valid manager PIN accepted
        m_res = client.post("/api/auth/session", json={"role": "branch_manager", "pin": "9876"})
        assert m_res.status_code == 200
        mgr_token = m_res.json()["access_token"]

        # Run WebSocket sandbox step to queue a real Tier-3 approval
        with client.websocket_connect(
            f"/ws/counter/s1?token={teller_token}&mode=sandbox&customer_id=CUST-4891",
            headers={"origin": "http://localhost:5173"},
        ) as ws:
            ready = json.loads(ws.receive_text())
            assert ready["type"] == "session_ready"
            _ = ws.receive_text()  # telemetry
            _ = ws.receive_text()  # context_updated

            ws.send_text(json.dumps({"type": "run_sandbox_step", "step_id": "barge_in_ticket_and_waiver"}))
            seen_types = set()
            for _ in range(10):
                msg = json.loads(ws.receive_text())
                seen_types.add(msg["type"])
                if msg["type"] == "turn_complete":
                    break
            assert "ticket_created" in seen_types
            assert "approval_queued" in seen_types

        approvals = client.get("/api/approvals", headers={"Authorization": f"Bearer {teller_token}"}).json()["approvals"]
        assert len(approvals) >= 1
        apr_id = approvals[0]["approval_id"]

        # Teller MUST be forbidden (403) from approving Tier-3 waiver!
        forbidden = client.post(
            f"/api/approvals/{apr_id}/decide",
            headers={"Authorization": f"Bearer {teller_token}"},
            json={"decision": "APPROVED"},
        )
        assert forbidden.status_code == 403

        # Branch Manager succeeds (200)
        approved = client.post(
            f"/api/approvals/{apr_id}/decide",
            headers={"Authorization": f"Bearer {mgr_token}"},
            json={"decision": "APPROVED", "decision_note": "Verified pending UTR-433591"},
        )
        assert approved.status_code == 200
        assert approved.json()["approval"]["status"] == "APPROVED"

        # Audit scope differs by role (teller cannot see branch_manager audit entries)
        teller_aud = client.get("/api/audit", headers={"Authorization": f"Bearer {teller_token}"}).json()
        mgr_aud = client.get("/api/audit", headers={"Authorization": f"Bearer {mgr_token}"}).json()
        assert teller_aud["scope"] == "counter_scoped"
        assert mgr_aud["scope"] == "full_branch"
        assert all(l["actor_role"] != "branch_manager" for l in teller_aud["logs"])
        assert any(l["actor_role"] == "branch_manager" for l in mgr_aud["logs"])


def test_websocket_rejects_bad_origin_and_bad_token(tmp_path: Path, monkeypatch):
    with _make_client(tmp_path, monkeypatch) as client:
        t_res = client.post("/api/auth/session", json={"role": "teller"})
        tok = t_res.json()["access_token"]

        # Disallowed origin rejected
        try:
            with client.websocket_connect(
                f"/ws/counter/s2?token={tok}",
                headers={"origin": "https://evil-phishing-site.example"},
            ):
                assert False, "Should have closed disallowed WS origin"
        except Exception:
            pass

        # Bad first-frame auth rejected
        try:
            with client.websocket_connect(
                "/ws/counter/s4?mode=sandbox",
                headers={"origin": "http://localhost:5173"},
            ) as ws_bad:
                ws_bad.send_text(json.dumps({"type": "auth", "token": "bad.token"}))
                ws_bad.receive_text()
                assert False, "Should have closed invalid first-frame WS token"
        except Exception:
            pass

        # Valid first-frame auth succeeds without putting token in URL
        with client.websocket_connect(
            "/ws/counter/s5?mode=sandbox",
            headers={"origin": "http://localhost:5173"},
        ) as ws_ok:
            ws_ok.send_text(json.dumps({"type": "auth", "token": tok}))
            ready = json.loads(ws_ok.receive_text())
            assert ready["type"] == "session_ready"


def test_spa_serving_worklets_and_production_hardening(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "prod_test.db"))
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SESSION_SECRET", "prod-secret-key-at-least-32-chars-long-999999")
    get_settings.cache_clear()

    with TestClient(create_app()) as client:
        # Swagger/OpenAPI disabled in production + HSTS header enabled
        docs = client.get("/docs")
        assert "SwaggerUIBundle" not in docs.text
        assert "strict-transport-security" in docs.headers
        openapi = client.get("/openapi.json")
        assert '"paths"' not in openapi.text

        # Built React SPA and AudioWorklets served
        idx = client.get("/")
        assert idx.status_code == 200
        assert "Sahayak Copilot" in idx.text

        cap = client.get("/worklets/capture.worklet.js")
        assert cap.status_code == 200
        assert "sahayak-capture-processor" in cap.text

        play = client.get("/worklets/playback.worklet.js")
        assert play.status_code == 200
        assert "sahayak-playback-processor" in play.text

        # Path traversal attempt must not return backend files
        trav = client.get("/..%2Fbackend%2Fapp%2Fconfig.py")
        assert "gemini_api_key" not in trav.text

