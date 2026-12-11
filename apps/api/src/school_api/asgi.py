"""ASGI entrypoint: `uvicorn school_api.asgi:app`."""

from school_api.main import create_app

app = create_app()
