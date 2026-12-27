"""Vercel Python serverless entrypoint for the Decision Layer backend.

Vercel's Python runtime wraps the exported ASGI `app` in a serverless function.
The application lives in app.main; this file only exposes it.
"""

from app.main import app

__all__ = ["app"]
