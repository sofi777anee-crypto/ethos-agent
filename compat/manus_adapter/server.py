from __future__ import annotations

import argparse

from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.websockets import WebSocket

from .config import AdapterConfig
from .observed_routes import MANUS_API_BASE_URL, OBSERVED_MANUS_ROUTES, OBSERVED_MANUS_SCHEMA_HINTS
from .proxy import _authorized, forward_http, forward_websocket, health_payload
from .session_adapter import delete_session, extract_session_id, fetch_session_json
from .terminal_adapter import TerminalAdapter
from .upload_adapter import UploadAdapter


def create_app(config: AdapterConfig | None = None) -> FastAPI:
    cfg = config or AdapterConfig.from_env()
    cfg.require_secure_network_defaults()
    app = FastAPI(title="Ethos Manus Adapter", version="0.1.0", docs_url=None, redoc_url=None)
    upload_adapter = UploadAdapter() if cfg.contract_adapters else None
    terminal_adapter = TerminalAdapter(cfg.terminal_upstream_ws) if cfg.contract_adapters else None

    @app.get("/__ethos/health")
    async def health() -> dict:
        return health_payload(cfg)

    @app.get("/__ethos/demo", response_class=HTMLResponse)
    async def demo() -> str:
        return """<!doctype html><html lang="ar" dir="rtl"><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ethos Demo</title><style>body{margin:0;background:#101114;color:#f5f6f7;font-family:sans-serif;padding:28px 20px}.card{max-width:620px;margin:30px auto;background:#1b1d22;border:1px solid #343841;border-radius:22px;padding:28px;box-shadow:0 8px 30px #0006}h1{margin:0 0 8px;font-size:32px}p{color:#bbc0c9;line-height:1.7}.ok{color:#69e39a;font-weight:700}button{background:#6d5dfc;color:white;border:0;border-radius:12px;padding:13px 20px;font-size:16px;margin-top:12px}pre{direction:ltr;text-align:left;white-space:pre-wrap;color:#cbd5e1;background:#111318;border-radius:12px;padding:14px;font-size:11px;max-height:260px;overflow:auto}</style></head><body><main class="card"><h1>Ethos</h1><p>وضع التجربة متصل بخادم Hermes الخاص عبر Proxy.</p><p id="status">جارٍ التحقق من الاتصال…</p><button onclick="check()">إعادة فحص الاتصال</button><pre id="details"></pre></main><script>async function check(){const s=document.getElementById('status'),d=document.getElementById('details');s.textContent='جارٍ التحقق…';try{const r=await fetch('/__ethos/health');const j=await r.json();s.innerHTML='<span class="ok">● Proxy متصل ويعمل</span>';d.textContent='الخدمة: '+j.service+'\\nالوضع: '+j.mode+'\\nالحالة: '+j.contract_status+'\\nHermes: '+j.upstream}catch(e){s.textContent='تعذر الاتصال بالـProxy';d.textContent=e}}check()</script></body></html>"""

    @app.post("/api/terminals/ticket")
    async def terminal_ticket(request: Request):
        if terminal_adapter is None or not terminal_adapter.upstream_ws:
            return JSONResponse({"error": {"type": "terminal_unavailable", "message": "terminal upstream is not configured"}}, status_code=503)
        if not _authorized(request.headers, cfg):
            return JSONResponse({"error": {"type": "authentication_error", "message": "invalid Ethos access token"}}, status_code=401)
        return terminal_adapter.mint()

    @app.websocket("/api/terminals/ws")
    async def terminal_ws(websocket: WebSocket):
        if terminal_adapter is None:
            await websocket.close(code=1008, reason="terminal adapter disabled")
            return
        ticket = websocket.query_params.get("ticket", "")
        await terminal_adapter.bridge(websocket, ticket)

    @app.get("/__ethos/capabilities")
    async def capabilities() -> dict:
        return {
            "service": "ethos-manus-adapter",
            "contract_status": "active-upload-session-adapters" if cfg.contract_adapters else "manus-routes-observed-hermes-schema-pending",
            "observed_manus_api": MANUS_API_BASE_URL,
            "observed_manus_routes": list(OBSERVED_MANUS_ROUTES),
            "observed_schema_hints": {key: list(value) for key, value in OBSERVED_MANUS_SCHEMA_HINTS.items()},
            "proxy": health_payload(cfg)["features"],
        }

    @app.post("/api/chat/getPresignedUploadUrl")
    async def presign_upload(request: Request):
        if upload_adapter is None:
            return JSONResponse({"detail": "contract adapters disabled"}, status_code=404)
        if not _authorized(request.headers, cfg):
            return JSONResponse({"error": {"type": "authentication_error", "message": "invalid Ethos access token"}}, status_code=401)
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"error": {"type": "invalid_json", "message": "invalid JSON body"}}, status_code=400)
        return upload_adapter.presign(payload, str(request.base_url).rstrip("/"))

    @app.put("/__ethos/uploads/{upload_id}")
    async def put_upload(request: Request, upload_id: str):
        if upload_adapter is None:
            return JSONResponse({"detail": "contract adapters disabled"}, status_code=404)
        if not _authorized(request.headers, cfg):
            return JSONResponse({"error": {"type": "authentication_error", "message": "invalid Ethos access token"}}, status_code=401)
        return upload_adapter.put(upload_id, await request.body())

    @app.post("/api/chat/uploadComplete")
    async def complete_upload(request: Request):
        if upload_adapter is None:
            return JSONResponse({"detail": "contract adapters disabled"}, status_code=404)
        if not _authorized(request.headers, cfg):
            return JSONResponse({"error": {"type": "authentication_error", "message": "invalid Ethos access token"}}, status_code=401)
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"error": {"type": "invalid_json", "message": "invalid JSON body"}}, status_code=400)
        return await upload_adapter.complete(payload, cfg)

    @app.api_route("/api/chat/getSessionV2", methods=["GET", "POST"])
    async def get_session_v2(request: Request):
        if upload_adapter is None:
            return JSONResponse({"detail": "contract adapters disabled"}, status_code=404)
        if not _authorized(request.headers, cfg):
            return JSONResponse({"error": {"type": "authentication_error", "message": "invalid Ethos access token"}}, status_code=401)
        payload = {}
        if request.method != "GET":
            try:
                payload = await request.json()
            except Exception:
                return JSONResponse({"error": {"type": "invalid_json", "message": "invalid JSON body"}}, status_code=400)
        try:
            session_id = extract_session_id(payload, request.query_params)
        except Exception as exc:
            return JSONResponse({"error": {"type": "invalid_session_id", "message": str(exc)}}, status_code=400)
        return await fetch_session_json(cfg, session_id, files=False, headers=request.headers)

    @app.api_route("/api/chat/getSessionFilesV2", methods=["GET", "POST"])
    async def get_session_files_v2(request: Request):
        if upload_adapter is None:
            return JSONResponse({"detail": "contract adapters disabled"}, status_code=404)
        if not _authorized(request.headers, cfg):
            return JSONResponse({"error": {"type": "authentication_error", "message": "invalid Ethos access token"}}, status_code=401)
        payload = {}
        if request.method != "GET":
            try:
                payload = await request.json()
            except Exception:
                return JSONResponse({"error": {"type": "invalid_json", "message": "invalid JSON body"}}, status_code=400)
        try:
            session_id = extract_session_id(payload, request.query_params)
        except Exception as exc:
            return JSONResponse({"error": {"type": "invalid_session_id", "message": str(exc)}}, status_code=400)
        return await fetch_session_json(cfg, session_id, files=True, headers=request.headers)

    @app.api_route("/api/chat/deleteSession", methods=["POST", "DELETE"])
    async def delete_session_route(request: Request):
        if upload_adapter is None:
            return JSONResponse({"detail": "contract adapters disabled"}, status_code=404)
        if not _authorized(request.headers, cfg):
            return JSONResponse({"error": {"type": "authentication_error", "message": "invalid Ethos access token"}}, status_code=401)
        payload = {}
        if request.method != "DELETE":
            try:
                payload = await request.json()
            except Exception:
                return JSONResponse({"error": {"type": "invalid_json", "message": "invalid JSON body"}}, status_code=400)
        try:
            session_id = extract_session_id(payload, request.query_params)
        except Exception as exc:
            return JSONResponse({"error": {"type": "invalid_session_id", "message": str(exc)}}, status_code=400)
        return await delete_session(cfg, session_id, headers=request.headers)

    @app.websocket("/{path:path}")
    async def websocket_proxy(websocket: WebSocket, path: str):
        if path.startswith("__ethos/"):
            await websocket.close(code=1008, reason="reserved path")
            return
        await forward_websocket(websocket, cfg, path)

    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"])
    async def proxy(request: Request, path: str):
        if path.startswith("__ethos/"):
            return JSONResponse({"detail": "not found"}, status_code=404)
        return await forward_http(request, cfg, path)

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Ethos transport proxy for the original Manus Android client")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()
    cfg = AdapterConfig.from_env()
    if args.host is not None or args.port is not None:
        cfg = AdapterConfig(cfg.upstream_url, args.host or cfg.listen_host, args.port or cfg.listen_port, cfg.access_token, cfg.upstream_token, cfg.upstream_timeout_seconds, cfg.allow_insecure_upstream, cfg.candidate_mappings, cfg.contract_adapters, cfg.terminal_upstream_ws)
    cfg.require_secure_network_defaults()
    import uvicorn
    uvicorn.run(create_app(cfg), host=cfg.listen_host, port=cfg.listen_port)


if __name__ == "__main__":
    main()
