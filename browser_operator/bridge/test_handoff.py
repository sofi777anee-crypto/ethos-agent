import asyncio
import json
import websockets

async def recv_json(ws):
    return json.loads(await ws.recv())

async def main():
    extension = await websockets.connect("ws://127.0.0.1:8765/ws")
    dashboard = await websockets.connect("ws://127.0.0.1:8765/ws")
    await extension.send(json.dumps({"type": "extension.hello", "extension": "test"}))
    ext_ready = await recv_json(extension)
    await dashboard.send(json.dumps({"type": "dashboard.hello"}))
    dash_ready = await recv_json(dashboard)
    assert ext_ready["type"] == "bridge.ready" and ext_ready["extension_connected"] is True
    assert dash_ready["type"] == "bridge.ready" and dash_ready["extension_connected"] is True
    await dashboard.send(json.dumps({"type": "task.takeover"}))
    takeover = await recv_json(extension)
    await dashboard.send(json.dumps({"type": "task.return_control"}))
    returned = await recv_json(extension)
    assert takeover["type"] == "task.takeover"
    assert returned["type"] == "task.return_control"
    print("handoff-ok", takeover["type"], returned["type"])
    await dashboard.close()
    await extension.close()

asyncio.run(main())
