"""Vercel entry point for the `backend` service: the FastAPI app (API + MCP).

vercel.json routes /api/* and /mcp to this service with the original path, and the app's routes
already live under /api and /mcp, so nothing is rewritten here.

Vercel's filesystem is read-only except /tmp, and /tmp lasts only as long as one function instance.
So each cold start copies the prebuilt Relate Directory store from data/snapshot into /tmp.
Safety checks, the graph and MCP work fully; household profiles, ratings and saved dishes work too,
but reset when the instance is recycled. For a store that persists, run the Docker image on a host
with a disk (see README, "Setup and run").
"""
import os
import shutil
import sys
from contextlib import AsyncExitStack
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
STORE = Path(os.getenv("FOODFORGE_DB", "/tmp/foodforge"))
if not STORE.exists():
    shutil.copytree(BACKEND / "data" / "snapshot" / "foodforge", STORE)
os.environ["FOODFORGE_DB"] = str(STORE)
os.environ.setdefault("FOODFORGE_CACHE_DIR", "/tmp/foodforge-cache")
os.environ.setdefault("FOODFORGE_EPHEMERAL", "1")
sys.path.insert(0, str(BACKEND))

from app.api import STATE, app as fastapi_app, lifespan  # noqa: E402

_stack = AsyncExitStack()


async def app(scope, receive, send):
    """Run the app's lifespan on the first request if the platform didn't run it."""
    if scope["type"] == "lifespan":
        return await fastapi_app(scope, receive, send)
    if "engine" not in STATE:
        await _stack.enter_async_context(lifespan(fastapi_app))
    await fastapi_app(scope, receive, send)
