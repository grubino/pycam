"""ASGI entrypoint: ``uvicorn cam.main:app``."""

from cam.api.app import create_app

app = create_app()
