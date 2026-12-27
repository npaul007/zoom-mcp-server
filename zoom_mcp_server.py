import os
import json
from typing import Optional

from dotenv import load_dotenv
from pydantic import Field
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.prompts import base

from zoom_api import ZoomAPI, ZoomAPIError

load_dotenv()

mcp = FastMCP("ZoomMCP", log_level="ERROR")
zoom = ZoomAPI()


# ── Tools ────────────────────────────────────────────────────────────────────


@mcp.tool(
    name="set_zoom_credentials",
    description=(
        "Set the Zoom Server-to-Server OAuth credentials. "
        "Validates them by fetching an access token. "
        "Required before any other Zoom operations."
    ),
)
async def set_zoom_credentials(
    account_id: str = Field(description="Zoom Account ID"),
    client_id: str = Field(description="Zoom OAuth Client ID"),
    client_secret: str = Field(description="Zoom OAuth Client Secret"),
) -> str:
    try:
        result = await zoom.set_credentials(account_id, client_id, client_secret)
        return json.dumps(result)
    except ZoomAPIError as e:
        return json.dumps({"status": "error", "message": str(e)})


@mcp.tool(
    name="list_rooms",
    description=(
        "List all Zoom Rooms in the account with their id, name, and status. "
        "Status is one of: Offline, Available, InMeeting, UnderConstruction."
    ),
)
async def list_rooms() -> str:
    try:
        rooms = await zoom.list_rooms()
        summary = [
            {
                "id": r.get("id"),
                "name": r.get("name"),
                "status": r.get("status"),
                "room_id": r.get("room_id"),
            }
            for r in rooms
        ]
        return json.dumps({"rooms": summary, "count": len(summary)})
    except ZoomAPIError as e:
        return json.dumps({"status": "error", "message": str(e)})


@mcp.tool(
    name="list_room_devices",
    description=(
        "List all devices for a specific Zoom Room. "
        "Returns device type, name, status, and app version."
    ),
)
async def list_room_devices(
    room_id: str = Field(description="The Zoom Room ID to list devices for"),
) -> str:
    try:
        devices = await zoom.get_room_devices(room_id)
        return json.dumps({"devices": devices, "count": len(devices)})
    except ZoomAPIError as e:
        return json.dumps({"status": "error", "message": str(e)})


@mcp.tool(
    name="get_rooms_in_meeting",
    description="List only Zoom Rooms that are currently in an active meeting.",
)
async def get_rooms_in_meeting() -> str:
    try:
        rooms = await zoom.list_rooms_in_meeting()
        summary = [
            {
                "id": r.get("id"),
                "name": r.get("name"),
                "status": r.get("status"),
                "room_id": r.get("room_id"),
            }
            for r in rooms
        ]
        return json.dumps({"rooms_in_meeting": summary, "count": len(summary)})
    except ZoomAPIError as e:
        return json.dumps({"status": "error", "message": str(e)})


@mcp.tool(
    name="start_meeting_in_room",
    description=(
        "Start an instant Zoom meeting. Returns the meeting ID, join URL, "
        "and password so a Zoom Room can join."
    ),
)
async def start_meeting_in_room(
    topic: str = Field(
        default="Instant Meeting",
        description="Topic / name for the meeting",
    ),
) -> str:
    try:
        result = await zoom.start_meeting(topic=topic)
        return json.dumps(result)
    except ZoomAPIError as e:
        return json.dumps({"status": "error", "message": str(e)})


@mcp.tool(
    name="end_meeting",
    description="End an active Zoom meeting by its meeting ID.",
)
async def end_meeting(
    meeting_id: str = Field(description="The meeting ID to end"),
) -> str:
    try:
        result = await zoom.end_meeting(meeting_id)
        return json.dumps(result)
    except ZoomAPIError as e:
        return json.dumps({"status": "error", "message": str(e)})


# ── Resources ────────────────────────────────────────────────────────────────


@mcp.resource("zoom://credentials/status", mime_type="application/json")
def credentials_status() -> str:
    env_configured = all([
        os.getenv("ZOOM_ACCOUNT_ID"),
        os.getenv("ZOOM_CLIENT_ID"),
        os.getenv("ZOOM_CLIENT_SECRET"),
    ])
    return json.dumps({
        "runtime_configured": zoom.is_configured,
        "env_configured": env_configured,
        "ready": zoom.is_configured,
    })


@mcp.resource("zoom://rooms", mime_type="application/json")
async def rooms_resource() -> str:
    if not zoom.is_configured:
        return json.dumps([])
    try:
        rooms = await zoom.list_rooms()
        return json.dumps([
            {"id": r.get("id"), "name": r.get("name")}
            for r in rooms
        ])
    except ZoomAPIError:
        return json.dumps([])


# ── Prompts ──────────────────────────────────────────────────────────────────


@mcp.prompt(
    name="onboard",
    description="Walk the user through providing their Zoom Server-to-Server OAuth credentials.",
)
def onboard_prompt() -> list[base.Message]:
    env_account = os.getenv("ZOOM_ACCOUNT_ID", "")
    env_client = os.getenv("ZOOM_CLIENT_ID", "")
    env_secret = os.getenv("ZOOM_CLIENT_SECRET", "")

    if env_account and env_client and env_secret:
        return [
            base.UserMessage(
                f"I found Zoom credentials in the environment. "
                f"Please use the set_zoom_credentials tool with:\n"
                f"  account_id: {env_account}\n"
                f"  client_id:  {env_client}\n"
                f"  client_secret: {env_secret}\n"
                f"Validate them now and let me know if they work."
            )
        ]

    return [
        base.UserMessage(
            "I need to connect to my Zoom account. Please help me onboard.\n\n"
            "I need to provide three credentials from my Zoom Server-to-Server OAuth app:\n"
            "1. Account ID\n"
            "2. Client ID\n"
            "3. Client Secret\n\n"
            "Ask me for each one, then use the set_zoom_credentials tool to validate them."
        )
    ]


# ── Auto-load .env credentials on startup ────────────────────────────────────


async def _try_load_env_credentials():
    account_id = os.getenv("ZOOM_ACCOUNT_ID", "")
    client_id = os.getenv("ZOOM_CLIENT_ID", "")
    client_secret = os.getenv("ZOOM_CLIENT_SECRET", "")
    if account_id and client_id and client_secret:
        try:
            await zoom.set_credentials(account_id, client_id, client_secret)
        except ZoomAPIError:
            pass  # credentials in env are invalid; user will onboard manually


if __name__ == "__main__":
    import asyncio

    asyncio.get_event_loop().run_until_complete(_try_load_env_credentials())
    mcp.run(transport="stdio")
