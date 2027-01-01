"""Cloudflare Python Worker entry point."""

from workers import asgi

from d1_app import app

Default = asgi.entrypoint(app)
