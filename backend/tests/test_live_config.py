import struct

from app.config import Settings
from app.live.gemini_session import (
    GeminiLiveBridge,
    _pcm16_rms,
    build_live_config,
    format_customer_context_update,
)
from app.security.auth import SessionClaims


def test_settings_ai_mode_resolution_and_origins():
    s_sandbox = Settings(
        gemini_api_key=None,
        use_vertexai=False,
        allowed_origins="http://localhost:5173, https://example.run.app/",
    )
    assert s_sandbox.resolved_ai_mode() == "sandbox_only"
    assert s_sandbox.allowed_origins == ["http://localhost:5173", "https://example.run.app"]

    s_aistudio = Settings(gemini_api_key="test-key-123", use_vertexai=False)
    assert s_aistudio.resolved_ai_mode() == "gemini_api"

    s_vertex = Settings(use_vertexai=True, google_cloud_project="my-gcp-proj", gemini_api_key="test-key")
    assert s_vertex.resolved_ai_mode() == "vertexai"


def test_live_connect_config_structure():
    s = Settings(gemini_api_key="dummy")
    cfg = build_live_config(s, speak_to_customer=False, include_affective=True, include_proactivity=True)
    assert cfg.enable_affective_dialog is True
    assert cfg.proactivity is not None
    assert cfg.proactivity.proactive_audio is True
    assert cfg.input_audio_transcription is not None
    assert cfg.output_audio_transcription is not None
    assert cfg.context_window_compression is not None
    assert cfg.tools and len(cfg.tools[0].function_declarations) == 5

    cfg_plain = build_live_config(s, include_affective=False, include_proactivity=False)
    assert cfg_plain.enable_affective_dialog is None
    assert cfg_plain.proactivity is None


def test_candidate_attempts_for_ai_studio_vs_vertexai():
    claims = SessionClaims(
        sub="RO-1", name="Priya", role="teller", branch_id="Nashik", iat=1, exp=9999999999, jti="1"
    )
    s_studio = Settings(ai_provider="gemini_api", gemini_api_key="dummy")
    bridge_studio = GeminiLiveBridge(
        settings=s_studio,
        claims=claims,
        store=None,  # type: ignore[arg-type]
        tool_router=None,  # type: ignore[arg-type]
        send_json=None,  # type: ignore[arg-type]
        send_audio=None,  # type: ignore[arg-type]
    )
    models_studio = [a[0] for a in bridge_studio._candidate_attempts()]
    assert models_studio[0] == "gemini-3.8-live"
    assert "gemini-2.5-flash-native-audio-preview-12-2025" in models_studio

    s_vtx = Settings(ai_provider="vertexai", use_vertexai=True, google_cloud_project="proj")
    bridge_vtx = GeminiLiveBridge(
        settings=s_vtx,
        claims=claims,
        store=None,  # type: ignore[arg-type]
        tool_router=None,  # type: ignore[arg-type]
        send_json=None,  # type: ignore[arg-type]
        send_audio=None,  # type: ignore[arg-type]
    )
    models_vtx = [a[0] for a in bridge_vtx._candidate_attempts()]
    assert "gemini-live-2.5-flash-native-audio" in models_vtx


def test_pcm16_rms_vad_energy():
    silence = b"\x00\x00" * 320
    loud = struct.pack("<320h", *([2000] * 320))
    assert _pcm16_rms(silence) == 0.0
    assert _pcm16_rms(loud) == 2000.0


def test_context_update_formatting():
    txt = format_customer_context_update({
        "token_no": "T-042",
        "customer_id": "CUST-4891",
        "full_name": "Ramesh Patil",
        "branch": "Nashik Main",
        "preferred_lang": "Marathi-EN",
        "account_masked": "****7821",
        "account_type": "Savings",
        "balance_inr": 4200,
        "kyc_status": "VERIFIED",
        "next_emi_amount": 12400,
        "next_emi_due": "Tomorrow 09:00 AM",
        "transactions": [
            {
                "utr_number": "UTR-433591",
                "channel": "UPI-P2M",
                "amount_inr": 18500,
                "merchant_or_payee": "Agro Traders",
                "status": "PENDING_REVERSAL",
                "tat_deadline": "T+1",
            }
        ],
    })
    assert "Ramesh Patil" in txt
    assert "UTR-433591" in txt
    assert "Silent Co-Listener" in txt


def test_vercel_env_defaults_and_entrypoint(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_URL", "sahayak-preview.vercel.app")
    monkeypatch.delenv("DB_PATH", raising=False)
    s = Settings()
    assert s.db_path == "/tmp/sahayak_cbs.db"
    assert "https://sahayak-preview.vercel.app" in s.allowed_origins

    from main import app as root_app
    assert root_app is not None
