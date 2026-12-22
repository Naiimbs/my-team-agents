"""Who is calling: a Supabase access token, checked against Supabase Auth on every request."""
from __future__ import annotations

import os

import httpx
from fastapi import Header, HTTPException


async def supabase_user(authorization: str = Header(default="")) -> str:
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "missing bearer token")
    url, anon = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_ANON_KEY")
    if not url or not anon:
        raise HTTPException(503, "auth not configured")
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{url.rstrip('/')}/auth/v1/user", headers={"Authorization": authorization, "apikey": anon})
    if r.status_code != 200:
        raise HTTPException(401, "invalid token")
    uid = r.json().get("id")
    if not isinstance(uid, str):
        raise HTTPException(401, "invalid token")
    return uid
