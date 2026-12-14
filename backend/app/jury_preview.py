"""App factory for the isolated local simulator launcher."""

from fastapi import FastAPI

from app import main
from app.config import Settings


def create_app() -> FastAPI:
    return main.create_app(Settings(_env_file=None))
