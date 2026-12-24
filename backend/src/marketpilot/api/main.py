"""Uvicorn entrypoint using a scoped SelectorEventLoop on Windows for psycopg async."""

import os

import uvicorn

from marketpilot.api.app import create_app
from marketpilot.orchestration import run_async_with_selector_loop


def main() -> None:
    host = os.getenv("MARKETPILOT_HOST", "127.0.0.1")
    port = int(os.getenv("MARKETPILOT_PORT", "8000"))
    app = create_app()
    config = uvicorn.Config(app, host=host, port=port, loop="asyncio")
    server = uvicorn.Server(config)
    run_async_with_selector_loop(server.serve())


if __name__ == "__main__":
    main()
