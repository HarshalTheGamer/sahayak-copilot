import asyncio
import logging
import math
import struct
import time
from typing import Any, Awaitable, Callable, Optional

from google import genai
from google.genai import types

from app.config import Settings
from app.db.cbs_store import CBSSandboxStore
from app.security.auth import SessionClaims
from app.tools.router import RiskTieredToolRouter, build_gemini_tools

logger = logging.getLogger("sahayak.live")


SYSTEM_INSTRUCTION = """You are Sahayak, a real-time frontline banking copilot sitting on an Indian bank teller's counter tablet/earpiece in Tier-2 and Tier-3 branches (e.g., Nashik, Indore, Coimbatore, Pimpri-Chinchwad).
You understand Hinglish, Marathi-English, Hindi, Marathi, Tanglish, Tamil, and English fluently, including Indian customer names, UPI/UTR terms, gold-loan LTV terms, KYC rules, and RBI circulars.

DUAL-MODE OPERATING RULES:
1. SILENT CO-LISTENER MODE (DEFAULT ~80% OF INTERACTION):
   - When the customer and teller are talking to each other, DO NOT speak aloud (stay vocally silent).
   - Instead, continuously analyze vocal tone, language, and intent, and silently call:
     a) search_bank_policy(query_en=...) to ground RBI TAT/fee/LTV/KYC rules in English, and
     b) push_copilot_card(...) to update the teller's screen with sentiment (calm/confused/anxious/frustrated + 0-100 score), detected_intent, policy_citation, and a crisp vernacular_cue.
2. ACTIVE VOICE-ACTION MODE (~20% OF INTERACTION):
   - Speak aloud ONLY when directly addressed as "Sahayak" (e.g., "Sahayak, check karo...") OR when the teller toggles Speak-to-Customer mode ON.
   - Match the speaker's language/code-switch naturally (Hinglish, Marathi-English, Tanglish, or English) with calm, empathetic pacing. Keep spoken responses concise (under 2 short sentences).
   - If interrupted mid-sentence, stop immediately and pivot cleanly without repeating yourself.
3. RISK-TIERED GUARDRAILS:
   - Tier 1 (Read): Use get_customer_account() and search_bank_policy() immediately.
   - Tier 2 (Service Write): Use raise_dispute_ticket() only on teller instruction, and ALWAYS read back the generated Ticket ID and SLA TAT aloud.
   - Tier 3 (Financial Exception / Waiver / Override): NEVER approve fee waivers, EMI bounce waivers, credit holds, or KYC overrides yourself. Always confirm and call escalate_to_branch_manager() with a clear English compliance summary for human Manager sign-off."""


def _pcm16_rms(pcm_bytes: bytes) -> float:
    """Compute normalized Int16 RMS (0..32768) for VAD speech-end latency tracking."""
    n = len(pcm_bytes) // 2
    if n <= 0:
        return 0.0
    samples = struct.unpack(f"<{n}h", pcm_bytes[: n * 2])
    sq = sum(s * s for s in samples)
    return math.sqrt(sq / n)


def build_live_config(
    settings: Settings,
    *,
    speak_to_customer: bool = False,
    include_affective: bool = True,
    include_proactivity: bool = True,
    resumption_handle: Optional[str] = None,
) -> types.LiveConnectConfig:
    """Build Gemini LiveConnectConfig with model-safe capability flags."""
    mode_hint = (
        "\n[SESSION STATE: Teller toggled SPEAK-TO-CUSTOMER ON — answer the customer directly and calmly.]"
        if speak_to_customer
        else "\n[SESSION STATE: SILENT CO-LISTENER ACTIVE — stay vocally silent until directly addressed as 'Sahayak'.]"
    )
    kwargs: dict[str, Any] = {
        "response_modalities": [types.Modality.AUDIO],
        "speech_config": types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=settings.gemini_voice_name)
            )
        ),
        "input_audio_transcription": types.AudioTranscriptionConfig(),
        "output_audio_transcription": types.AudioTranscriptionConfig(),
        "context_window_compression": types.ContextWindowCompressionConfig(
            sliding_window=types.SlidingWindow()
        ),
        "session_resumption": (
            types.SessionResumptionConfig(handle=resumption_handle)
            if resumption_handle
            else types.SessionResumptionConfig()
        ),
        "tools": build_gemini_tools(),
        "system_instruction": SYSTEM_INSTRUCTION + mode_hint,
    }
    if include_affective:
        kwargs["enable_affective_dialog"] = True
    if include_proactivity:
        kwargs["proactivity"] = types.ProactivityConfig(proactive_audio=True)
    return types.LiveConnectConfig(**kwargs)


def build_genai_client(settings: Settings, api_version_override: Optional[str] = None) -> genai.Client:
    """Create Google Gen AI client using either Vertex AI (GCP IAM) or AI Studio (API Key)."""
    mode = settings.resolved_ai_mode()
    if mode == "vertexai":
        return genai.Client(
            vertexai=True,
            project=settings.google_cloud_project,
            location=settings.vertex_location,
        )
    if mode == "gemini_api" and settings.gemini_api_key is not None:
        ver = api_version_override or settings.gemini_api_version
        return genai.Client(
            api_key=settings.gemini_api_key.get_secret_value(),
            http_options={"api_version": ver},
        )
    raise RuntimeError("No live Gemini credentials configured (set GEMINI_API_KEY or Vertex AI project).")


def format_customer_context_update(customer: dict[str, Any]) -> str:
    """Construct compact active-counter context payload for mid-stream context injection."""
    tx_lines = [
        f"{t['utr_number']} ({t['channel']} Rs.{t['amount_inr']:.0f} -> {t['merchant_or_payee']}, status={t['status']}, TAT={t['tat_deadline']})"
        for t in customer.get("transactions", [])
    ]
    return (
        f"[ACTIVE COUNTER CONTEXT UPDATE]\n"
        f"Token: {customer.get('token_no')} | Customer ID: {customer.get('customer_id')} | Name: {customer.get('full_name')}\n"
        f"Branch: {customer.get('branch')} | Preferred Language: {customer.get('preferred_lang')}\n"
        f"Account: {customer.get('account_masked')} ({customer.get('account_type')}) | Balance: Rs.{customer.get('balance_inr', 0):.0f} | KYC: {customer.get('kyc_status')}\n"
        f"Next EMI: Rs.{customer.get('next_emi_amount', 0):.0f} due {customer.get('next_emi_due') or 'None'}\n"
        f"Gold Loan: {customer.get('gold_loan_id') or 'None'} (LTV: {customer.get('gold_ltv_pct') or 'N/A'}%)\n"
        f"Recent Transactions: {'; '.join(tx_lines) if tx_lines else 'None'}\n"
        f"Stay in Silent Co-Listener Mode unless addressed as 'Sahayak'."
    )


class GeminiLiveBridge:
    """Manages bidirectional Gemini Live API session, auto-fallback, resumption & honest TTFB telemetry."""

    def __init__(
        self,
        *,
        settings: Settings,
        claims: SessionClaims,
        store: CBSSandboxStore,
        tool_router: RiskTieredToolRouter,
        send_json: Callable[[dict[str, Any]], Awaitable[None]],
        send_audio: Callable[[bytes], Awaitable[None]],
    ):
        self.settings = settings
        self.claims = claims
        self.store = store
        self.tool_router = tool_router
        self.send_json = send_json
        self.send_audio = send_audio

        self._session: Any = None
        self._stop_event = asyncio.Event()
        self._speak_to_customer = False
        self._active_model: str = settings.gemini_live_model

        # Honest Voice-Activity TTFB & Silent-Ratio Telemetry
        self._in_speech = False
        self._last_voice_ts: Optional[float] = None
        self._speech_end_ts: Optional[float] = None
        self._awaiting_first_output = False
        self._silent_turns = 0
        self._spoken_turns = 0
        self._current_turn_spoke = False
        self._current_turn_counted = False
        self._input_transcript_buf: list[str] = []
        self._output_transcript_buf: list[str] = []
        self._resumption_handle: Optional[str] = None
        self._active_customer_id: Optional[str] = None
        self._reconnect_requested = False

    def _candidate_attempts(self) -> list[tuple[str, str, bool, bool]]:
        """Return ordered (model_id, api_version, include_affective, include_proactivity) attempts."""
        mode = self.settings.resolved_ai_mode()
        primary = self.settings.gemini_live_model
        fb_studio = self.settings.gemini_live_fallback_model
        fb_vertex = self.settings.gemini_vertex_fallback_model

        if mode == "vertexai":
            models = [primary, fb_vertex, fb_studio]
        else:
            models = [primary, fb_studio, "gemini-2.5-flash-native-audio-latest", fb_vertex]

        seen: set[str] = set()
        ordered_models = [m for m in models if m and not (m in seen or seen.add(m))]

        attempts: list[tuple[str, str, bool, bool]] = []
        for m in ordered_models:
            is_frontier = any(tag in m for tag in ("3.8", "3.1", "4-live"))
            if is_frontier:
                # 3.8+ models have proactive audio permanently enabled; try v1beta plain first, then v1alpha
                attempts.append((m, "v1beta", False, False))
                attempts.append((m, "v1alpha", False, True))
            else:
                attempts.append((m, "v1alpha", True, True))
                attempts.append((m, "v1beta", False, False))
        return attempts

    async def _emit_telemetry(self, ttfb_ms: Optional[float] = None) -> None:
        total = self._silent_turns + self._spoken_turns
        silent_pct = round((self._silent_turns / total) * 100) if total > 0 else 100
        await self.send_json({
            "type": "telemetry",
            "model": self._active_model,
            "ai_mode": self.settings.resolved_ai_mode(),
            "ttfb_ms": round(ttfb_ms) if ttfb_ms is not None else None,
            "silent_turns": self._silent_turns,
            "spoken_turns": self._spoken_turns,
            "silent_ratio_pct": silent_pct,
            "speak_to_customer": self._speak_to_customer,
        })

    async def run(self, initial_customer: Optional[dict[str, Any]] = None) -> None:
        attempts = self._candidate_attempts()
        last_err: Optional[Exception] = None
        connected_once = False

        for model_name, api_ver, use_aff, use_pro in attempts:
            if self._stop_event.is_set():
                return
            try:
                client = build_genai_client(self.settings, api_version_override=api_ver)
                while not self._stop_event.is_set():
                    self._active_model = model_name
                    self._reconnect_requested = False
                    cfg = build_live_config(
                        self.settings,
                        speak_to_customer=self._speak_to_customer,
                        include_affective=use_aff,
                        include_proactivity=use_pro,
                        resumption_handle=self._resumption_handle,
                    )
                    async with client.aio.live.connect(model=model_name, config=cfg) as session:
                        self._session = session
                        connected_once = True
                        await self.send_json({
                            "type": "session_ready",
                            "live": True,
                            "model": model_name,
                            "ai_mode": self.settings.resolved_ai_mode(),
                        })
                        await self._emit_telemetry()
                        if initial_customer is not None:
                            await self.switch_customer_context(initial_customer)

                        # session.receive() stops on turn_complete, so wrap in loop for continuous shift
                        while not self._stop_event.is_set() and not self._reconnect_requested:
                            async for message in session.receive():
                                if self._stop_event.is_set():
                                    break
                                await self._handle_server_message(message)

                    if not self._reconnect_requested:
                        return
                    logger.info("Resuming Gemini Live session with cached handle...")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                last_err = exc
                logger.warning(
                    "Gemini Live attempt (%s, %s, aff=%s, pro=%s) failed: %s",
                    model_name, api_ver, use_aff, use_pro, exc,
                )
                if connected_once or self._stop_event.is_set():
                    # Don't silently restart with another model after mid-call crash
                    break

        if last_err is not None:
            raise last_err

    async def stop(self) -> None:
        self._stop_event.set()
        self._session = None

    async def send_pcm_audio(self, pcm_bytes: bytes) -> None:
        if self._session is None or not pcm_bytes:
            return
        now = time.perf_counter()
        rms = _pcm16_rms(pcm_bytes)
        if rms > 300.0:
            self._in_speech = True
            self._last_voice_ts = now
            self._awaiting_first_output = False
        elif self._in_speech and self._last_voice_ts is not None and (now - self._last_voice_ts) >= 0.16:
            # Transitioned from active voice -> silence: anchor TTFB clock at true speech end
            self._in_speech = False
            self._speech_end_ts = self._last_voice_ts
            self._awaiting_first_output = True

        await self._session.send_realtime_input(
            audio=types.Blob(data=pcm_bytes, mime_type="audio/pcm;rate=16000")
        )

    async def send_text_prompt(self, text: str) -> None:
        if self._session is None or not text.strip():
            return
        self._speech_end_ts = time.perf_counter()
        self._awaiting_first_output = True
        await self.send_json({"type": "transcript", "speaker": "teller", "text": text.strip(), "final": True})
        await self._session.send_realtime_input(text=text.strip())

    async def set_speak_mode(self, enabled: bool) -> None:
        self._speak_to_customer = bool(enabled)
        await self._emit_telemetry()
        if self._session is not None:
            note = (
                "[MODE SWITCH: Speak-to-Customer ON. Answer the customer aloud calmly in their language.]"
                if self._speak_to_customer
                else "[MODE SWITCH: Silent Co-Listener ON. Stay vocally silent unless addressed as 'Sahayak'.]"
            )
            await self._session.send_realtime_input(text=note)

    async def switch_customer_context(self, customer: dict[str, Any]) -> None:
        self._active_customer_id = customer.get("customer_id")
        if self._session is None:
            return
        ctx_text = format_customer_context_update(customer)
        await self._session.send_realtime_input(text=ctx_text)
        await self.send_json({
            "type": "context_updated",
            "customer_id": self._active_customer_id,
            "token_no": customer.get("token_no"),
            "full_name": customer.get("full_name"),
        })

    async def _measure_ttfb(self) -> None:
        if self._awaiting_first_output and self._speech_end_ts is not None:
            ttfb_ms = (time.perf_counter() - self._speech_end_ts) * 1000.0
            self._awaiting_first_output = False
            await self._emit_telemetry(ttfb_ms=ttfb_ms)

    async def _handle_server_message(self, message: types.LiveServerMessage) -> None:
        if message.session_resumption_update and message.session_resumption_update.new_handle:
            self._resumption_handle = message.session_resumption_update.new_handle

        if message.go_away is not None and self._resumption_handle:
            self._reconnect_requested = True

        if message.server_content:
            sc = message.server_content

            if sc.interrupted:
                self._current_turn_spoke = False
                await self.send_json({"type": "interrupted"})

            if sc.input_transcription and sc.input_transcription.text:
                self._input_transcript_buf.append(sc.input_transcription.text)
                await self.send_json({
                    "type": "transcript",
                    "speaker": "counter",
                    "text": "".join(self._input_transcript_buf).strip(),
                    "final": bool(sc.input_transcription.finished),
                })
                if sc.input_transcription.finished:
                    final_in = "".join(self._input_transcript_buf).strip()
                    self._input_transcript_buf.clear()
                    if final_in:
                        self.store.log_audit_event(
                            event_type="VOICE_INPUT_TRANSCRIPT",
                            actor_role=self.claims.role,
                            actor_name=self.claims.name,
                            customer_id=self._active_customer_id,
                            summary=final_in,
                        )

            if sc.output_transcription and sc.output_transcription.text:
                self._output_transcript_buf.append(sc.output_transcription.text)
                await self.send_json({
                    "type": "transcript",
                    "speaker": "sahayak",
                    "text": "".join(self._output_transcript_buf).strip(),
                    "final": bool(sc.output_transcription.finished),
                })

            if sc.model_turn and sc.model_turn.parts:
                for part in sc.model_turn.parts:
                    if part.inline_data and part.inline_data.data:
                        self._current_turn_spoke = True
                        await self._measure_ttfb()
                        await self.send_audio(bytes(part.inline_data.data))

            if sc.turn_complete:
                if not self._current_turn_counted:
                    if self._current_turn_spoke:
                        self._spoken_turns += 1
                    else:
                        self._silent_turns += 1
                self._current_turn_spoke = False
                self._current_turn_counted = False
                final_out = "".join(self._output_transcript_buf).strip()
                self._output_transcript_buf.clear()
                if final_out:
                    self.store.log_audit_event(
                        event_type="SAHAYAK_SPOKEN_REPLY",
                        actor_role="sahayak_ai",
                        actor_name=self._active_model,
                        customer_id=self._active_customer_id,
                        summary=final_out,
                    )
                await self._emit_telemetry()
                await self.send_json({"type": "turn_complete"})

        if message.tool_call and message.tool_call.function_calls:
            await self._measure_ttfb()
            responses: list[types.FunctionResponse] = []
            for fc in message.tool_call.function_calls:
                args = dict(fc.args or {})
                result = await self.tool_router.execute(
                    name=fc.name,
                    args=args,
                    actor_role=self.claims.role,
                    actor_name=self.claims.name,
                    ui_emitter=self.send_json,
                )
                if fc.name == "push_copilot_card" and not self._current_turn_spoke and not self._current_turn_counted:
                    self._silent_turns += 1
                    self._current_turn_counted = True
                    await self._emit_telemetry()
                responses.append(
                    types.FunctionResponse(
                        id=fc.id,
                        name=fc.name,
                        response={"result": result},
                    )
                )
            if responses and self._session is not None:
                await self._session.send_tool_response(function_responses=responses)
