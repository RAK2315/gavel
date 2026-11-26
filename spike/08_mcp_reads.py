"""Call the MCP read tools GAVEL needs, over streamable HTTP, with the Organisation API key."""
import asyncio
import json
import time

import httpx2
from fs import load
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

s = load()
HEADERS = {"Authorization": f"Api-Key {s['org_api_key']}"}
ENV = "CuxBU4ouE8gaj47kiuGXrS"  # repro environment: x running, y completed, z running


async def main():
    async with httpx2.AsyncClient(headers=HEADERS, timeout=30) as hc, streamable_http_client("http://127.0.0.1:8002/mcp", http_client=hc) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            names = sorted(t.name for t in tools)
            print(len(names), "tools; experiment ones:", [n for n in names if "experiment" in n or "metric" in n])
            for t in tools:
                if t.name in ("list_experiments", "get_experiment_results"):
                    print(f"\n{t.name} input schema:", json.dumps(t.input_schema)[:700])

            async def call(name, args):
                t0 = time.time()
                res = await session.call_tool(name, args)
                text = res.content[0].text if res.content else ""
                print(f"\n{name}({args}) -> isError={res.is_error} {round((time.time() - t0) * 1000)}ms\n  {text[:600]}")
                return text

            await call("list_experiments", {"environment_api_key": ENV})
            for eid in (4, 6):
                await call("get_experiment", {"environment_api_key": ENV, "experiment_id": eid})
                await call("get_experiment_results", {"environment_api_key": ENV, "experiment_id": eid})
                await call("get_experiment_exposures", {"environment_api_key": ENV, "experiment_id": eid})


asyncio.run(main())
