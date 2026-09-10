import asyncio
import json
import websockets

async def main():
    async with websockets.connect("ws://127.0.0.1:8765/ws") as client:
        await client.send(json.dumps({"type": "dashboard.hello"}))
        ready = json.loads(await client.recv())
        assert ready["type"] == "bridge.ready"
        assert ready["role"] == "dashboard"
        print("bridge-ready", ready["role"])

asyncio.run(main())
