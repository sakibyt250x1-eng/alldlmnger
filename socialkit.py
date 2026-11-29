from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx


class SocialKitError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        code: str | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.retryable = retryable


class SocialKitClient:
    def __init__(self, access_key: str, base_url: str = "https://api.socialkit.dev") -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={
                "x-access-key": access_key,
                "accept": "application/json",
                "user-agent": "socialkit-telegram-bot/1.0",
            },
            timeout=httpx.Timeout(30.0, connect=15.0, read=120.0, write=30.0),
            follow_redirects=True,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = await self._client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise SocialKitError(
                "Could not reach SocialKit. Try again in a moment.",
                retryable=True,
            ) from exc

        try:
            payload = response.json()
        except ValueError:
            payload = {}

        if not isinstance(payload, dict):
            payload = {}

        if response.status_code >= 400 or payload.get("success") is False:
            message = (
                payload.get("message")
                or payload.get("error")
                or f"SocialKit returned HTTP {response.status_code}."
            )
            raise SocialKitError(
                str(message),
                status=response.status_code,
                code=payload.get("errorCode") or payload.get("code"),
                retryable=(
                    bool(payload.get("retryable"))
                    or response.status_code >= 500
                    or response.status_code == 429
                ),
            )

        data = payload.get("data", payload)
        return data if isinstance(data, dict) else {"value": data}

    async def start_download(
        self,
        platform: str,
        url: str,
        *,
        quality: str | None,
        fmt: str,
        min_quality: str | None = None,
        max_duration: int | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"url": url, "format": fmt}
        if quality:
            body["quality"] = quality
        if min_quality:
            body["min_quality"] = min_quality
        if max_duration:
            body["max_duration"] = int(max_duration)
        return await self._request("POST", f"/v2/{platform}/download", json=body)

    async def get_job(self, job_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/v2/downloads/{quote(job_id, safe='')}")

    async def credits(self) -> dict[str, Any]:
        return await self._request("GET", "/credits")

    def stream(self, url: str):
        return self._client.stream("GET", url, follow_redirects=True)

    async def get_bytes(self, url: str, limit: int = 200_000) -> bytes | None:
        async with self.stream(url) as response:
            response.raise_for_status()
            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes(32 * 1024):
                total += len(chunk)
                if total > limit:
                    return None
                chunks.append(chunk)
        return b"".join(chunks)
