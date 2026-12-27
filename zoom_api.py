import time
import base64
from typing import Optional, Any

import httpx


ZOOM_OAUTH_URL = "https://zoom.us/oauth/token"
ZOOM_API_BASE = "https://api.zoom.us/v2"


class ZoomAPIError(Exception):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        super().__init__(f"Zoom API error {status_code}: {message}")


class ZoomAPI:
    """Async client for the Zoom REST API using Server-to-Server OAuth."""

    def __init__(self):
        self._account_id: Optional[str] = None
        self._client_id: Optional[str] = None
        self._client_secret: Optional[str] = None
        self._access_token: Optional[str] = None
        self._token_expires_at: float = 0
        self._http = httpx.AsyncClient(timeout=30)

    @property
    def is_configured(self) -> bool:
        return all([self._account_id, self._client_id, self._client_secret])

    async def set_credentials(
        self, account_id: str, client_id: str, client_secret: str
    ) -> dict[str, Any]:
        """Store credentials and validate them by fetching a token."""
        self._account_id = account_id
        self._client_id = client_id
        self._client_secret = client_secret
        self._access_token = None
        self._token_expires_at = 0

        await self._ensure_token()
        return {"status": "ok", "message": "Credentials validated successfully."}

    async def _ensure_token(self):
        if self._access_token and time.time() < self._token_expires_at:
            return

        if not self.is_configured:
            raise ZoomAPIError(0, "Zoom credentials not configured. Run onboarding first.")

        credentials = f"{self._client_id}:{self._client_secret}"
        b64 = base64.b64encode(credentials.encode()).decode()

        resp = await self._http.post(
            ZOOM_OAUTH_URL,
            headers={"Authorization": f"Basic {b64}"},
            data={
                "grant_type": "account_credentials",
                "account_id": self._account_id,
            },
        )

        if resp.status_code != 200:
            self._access_token = None
            raise ZoomAPIError(resp.status_code, resp.text)

        body = resp.json()
        self._access_token = body["access_token"]
        self._token_expires_at = time.time() + body.get("expires_in", 3600) - 60

    async def _request(self, method: str, path: str, **kwargs) -> Any:
        await self._ensure_token()
        url = f"{ZOOM_API_BASE}{path}"
        resp = await self._http.request(
            method,
            url,
            headers={"Authorization": f"Bearer {self._access_token}"},
            **kwargs,
        )
        if resp.status_code >= 400:
            raise ZoomAPIError(resp.status_code, resp.text)
        if resp.status_code == 204:
            return {"status": "ok"}
        return resp.json()

    # ── Rooms ────────────────────────────────────────────────────────────

    async def list_rooms(self, status: Optional[str] = None) -> list[dict]:
        """Return all Zoom Rooms, optionally filtered by status."""
        params: dict[str, Any] = {"page_size": 300}
        if status:
            params["status"] = status

        rooms: list[dict] = []
        next_token = ""

        while True:
            if next_token:
                params["next_page_token"] = next_token
            data = await self._request("GET", "/rooms", params=params)
            rooms.extend(data.get("rooms", []))
            next_token = data.get("next_page_token", "")
            if not next_token:
                break

        return rooms

    async def get_room_devices(self, room_id: str) -> list[dict]:
        """Return devices for a specific Zoom Room."""
        data = await self._request("GET", f"/rooms/{room_id}/devices")
        return data.get("devices", [])

    async def list_rooms_in_meeting(self) -> list[dict]:
        """Return only rooms currently in a meeting."""
        return await self.list_rooms(status="InMeeting")

    # ── Meeting Control ──────────────────────────────────────────────────

    async def start_meeting(self, topic: str = "Instant Meeting") -> dict:
        """Create an instant meeting. Returns meeting id and join_url."""
        body = {
            "topic": topic,
            "type": 1,  # instant meeting
        }
        data = await self._request("POST", "/users/me/meetings", json=body)
        return {
            "meeting_id": data.get("id"),
            "join_url": data.get("join_url"),
            "start_url": data.get("start_url"),
            "topic": data.get("topic"),
            "password": data.get("password", ""),
        }

    async def end_meeting(self, meeting_id: str) -> dict:
        """End an active meeting."""
        await self._request(
            "PUT",
            f"/meetings/{meeting_id}/status",
            json={"action": "end"},
        )
        return {"status": "ok", "message": f"Meeting {meeting_id} ended."}

    async def close(self):
        await self._http.aclose()
