import asyncio
import json
import logging
from typing import Optional

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from app.config import get_settings
from app.live.gemini_session import GeminiLiveBridge
from app.live.sandbox_replay import SandboxReplaySession
from app.security.auth import verify_session_token, verify_ws_origin
from app.security.rate_limit import SlidingWindowRateLimiter
from app.tools.router import RiskTieredToolRouter

logger = logging.getLogger("sahayak.ws")

router = APIRouter()


@router.websocket("/ws/counter/{session_id}")
async def counter_ws(
    websocket: WebSocket,
    session_id: str,
    token: Optional[str] = Query(default=None),
    mode: str = Query(default="auto"),
    customer_id: Optional[str] = Query(default="CUST-4891"),
):
    settings = get_settings()

    # 1. CSWSH Origin Defense
    origin = websocket.headers.get("origin")
    host = websocket.headers.get("host")
    if not verify_ws_origin(origin, host, settings):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Origin not allowed")
        return

    # 2. Authenticate signed session token (supports first-frame auth to avoid URL token logging)
    if token:
        try:
            claims = verify_session_token(token, settings)
        except Exception:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid or expired token")
            return
        await websocket.accept()
    else:
        await websocket.accept()
        try:
            raw_auth = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
            auth_msg = json.loads(raw_auth)
            if auth_msg.get("type") != "auth" or not auth_msg.get("token"):
                raise ValueError("Missing auth frame")
            claims = verify_session_token(str(auth_msg["token"]), settings)
        except Exception:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Authentication failed")
            return

    store = websocket.app.state.store
    policy_index = websocket.app.state.policy_index
    tool_router = RiskTieredToolRouter(store=store, policy_index=policy_index)
    ws_counts: dict[str, int] = websocket.app.state.ws_active_counts
    conn_key = f"{claims.sub}:{websocket.client.host if websocket.client else 'unknown'}"
    current_conns = ws_counts.get(conn_key, 0)
    if current_conns >= settings.max_ws_connections_per_user:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Too many concurrent sessions")
        return
    ws_counts[conn_key] = current_conns + 1

    ws_rate_limiter: SlidingWindowRateLimiter = websocket.app.state.ws_limiter

    send_lock = asyncio.Lock()

    async def safe_send_json(payload: dict) -> None:
        async with send_lock:
            await websocket.send_text(json.dumps(payload))

    async def safe_send_audio(pcm_bytes: bytes) -> None:
        async with send_lock:
            await websocket.send_bytes(pcm_bytes)

    use_live = (
        mode != "sandbox"
        and settings.resolved_ai_mode() in ("gemini_api", "vertexai")
    )

    initial_cust = store.get_customer_account(customer_id) if customer_id else None
    if initial_cust and not initial_cust.get("found"):
        initial_cust = None

    live_bridge: Optional[GeminiLiveBridge] = None
    sandbox_runner: Optional[SandboxReplaySession] = None
    live_task: Optional[asyncio.Task] = None

    if use_live:
        live_bridge = GeminiLiveBridge(
            settings=settings,
            claims=claims,
            store=store,
            tool_router=tool_router,
            send_json=safe_send_json,
            send_audio=safe_send_audio,
        )

        async def _run_live():
            nonlocal sandbox_runner, live_bridge
            try:
                await live_bridge.run(initial_customer=initial_cust)
            except Exception as exc:
                logger.warning("Live bridge fallback triggered (%s)", exc)
                if settings.enable_sandbox_replay:
                    live_bridge = None
                    sandbox_runner = SandboxReplaySession(
                        claims=claims, store=store, tool_router=tool_router, send_json=safe_send_json
                    )
                    await safe_send_json({
                        "type": "warning",
                        "message": f"Live Gemini API connection failed ({exc}). Switched to Branch Sandbox Replay mode.",
                    })
                    await sandbox_runner.start()
                else:
                    await safe_send_json({"type": "error", "message": "Live AI session failed."})

        live_task = asyncio.create_task(_run_live())
    else:
        if not settings.enable_sandbox_replay:
            await websocket.close(code=status.WS_1011_INTERNAL_ERROR, reason="AI key missing and sandbox disabled")
            return
        sandbox_runner = SandboxReplaySession(
            claims=claims, store=store, tool_router=tool_router, send_json=safe_send_json
        )
        await sandbox_runner.start()
        if initial_cust:
            await sandbox_runner.switch_customer(initial_cust)

    try:
        while True:
            msg = await websocket.receive()
            if msg["type"] == "websocket.disconnect":
                break

            if not ws_rate_limiter.allow(f"{claims.sub}:{session_id}"):
                await safe_send_json({"type": "warning", "message": "WebSocket frame rate limit exceeded"})
                continue

            if "bytes" in msg and msg["bytes"] is not None:
                data = msg["bytes"]
                if len(data) > settings.max_ws_binary_bytes:
                    await safe_send_json({"type": "error", "message": "Audio frame exceeds max size"})
                    continue
                if live_bridge is not None:
                    await live_bridge.send_pcm_audio(data)

            elif "text" in msg and msg["text"] is not None:
                raw_text = msg["text"]
                if len(raw_text.encode("utf-8")) > settings.max_ws_text_bytes:
                    await safe_send_json({"type": "error", "message": "Control message exceeds max size"})
                    continue
                try:
                    ctrl = json.loads(raw_text)
                except json.JSONDecodeError:
                    await safe_send_json({"type": "error", "message": "Malformed JSON frame"})
                    continue

                ctype = ctrl.get("type")
                if ctype == "ping":
                    await safe_send_json({"type": "pong"})
                elif ctype == "switch_customer":
                    cid = str(ctrl.get("customer_id", "")).strip()
                    cust = store.get_customer_account(cid)
                    if cust.get("found"):
                        if live_bridge is not None:
                            await live_bridge.switch_customer_context(cust)
                        elif sandbox_runner is not None:
                            await sandbox_runner.switch_customer(cust)
                elif ctype == "set_mode":
                    enabled = bool(ctrl.get("speak_to_customer", False))
                    if live_bridge is not None:
                        await live_bridge.set_speak_mode(enabled)
                    elif sandbox_runner is not None:
                        sandbox_runner.speak_to_customer = enabled
                        await sandbox_runner._emit_telemetry()
                elif ctype == "user_text":
                    utext = str(ctrl.get("text", "")).strip()
                    if utext:
                        if live_bridge is not None:
                            await live_bridge.send_text_prompt(utext)
                        elif sandbox_runner is not None:
                            await sandbox_runner.handle_text_query(utext)
                elif ctype == "run_sandbox_step":
                    step_id = str(ctrl.get("step_id", "")).strip()
                    if sandbox_runner is not None:
                        await sandbox_runner.run_step(step_id)
                    elif live_bridge is not None:
                        # Allow running deterministic tool rehearsal if explicitly requested
                        temp = SandboxReplaySession(
                            claims=claims, store=store, tool_router=tool_router, send_json=safe_send_json
                        )
                        await temp.run_step(step_id)

    except WebSocketDisconnect:
        pass
    finally:
        ws_counts[conn_key] = max(0, ws_counts.get(conn_key, 1) - 1)
        if ws_counts.get(conn_key, 0) == 0:
            ws_counts.pop(conn_key, None)
        if live_bridge is not None:
            await live_bridge.stop()
        if live_task is not None and not live_task.done():
            live_task.cancel()
            try:
                await live_task
            except BaseException:
                pass
