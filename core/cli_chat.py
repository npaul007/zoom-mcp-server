import json
from typing import List

from mcp.types import Prompt, PromptMessage
from anthropic.types import MessageParam

from core.chat import Chat
from core.claude import Claude
from mcp_client import MCPClient


SYSTEM_CONTEXT = (
    "You are a Zoom Rooms assistant. You help users manage their Zoom Rooms "
    "infrastructure: onboarding credentials, listing rooms, viewing devices "
    "and their status/firmware, checking which rooms are in meetings, and "
    "starting or ending calls. Use the available tools to fulfill requests. "
    "If the user has not yet provided Zoom credentials, guide them through "
    "onboarding first."
)


class CliChat(Chat):
    def __init__(
        self,
        zoom_client: MCPClient,
        clients: dict[str, MCPClient],
        claude_service: Claude,
    ):
        super().__init__(clients=clients, claude_service=claude_service)
        self.zoom_client: MCPClient = zoom_client

    async def list_prompts(self) -> list[Prompt]:
        return await self.zoom_client.list_prompts()

    async def list_room_names(self) -> list[str]:
        """Fetch room id/name pairs for autocomplete."""
        try:
            data = await self.zoom_client.read_resource("zoom://rooms")
            if isinstance(data, list):
                return [r.get("name", r.get("id", "")) for r in data]
            return []
        except Exception:
            return []

    async def get_credentials_status(self) -> dict:
        try:
            return await self.zoom_client.read_resource("zoom://credentials/status")
        except Exception:
            return {"ready": False}

    async def get_prompt(
        self, command: str, args: dict[str, str] | None = None
    ) -> list[PromptMessage]:
        return await self.zoom_client.get_prompt(command, args or {})

    async def _process_command(self, query: str) -> bool:
        if not query.startswith("/"):
            return False

        command = query.strip().lstrip("/").split()[0]

        messages = await self.zoom_client.get_prompt(command, {})
        self.messages += convert_prompt_messages_to_message_params(messages)
        return True

    async def _process_query(self, query: str):
        if await self._process_command(query):
            return

        cred_status = await self.get_credentials_status()
        cred_note = ""
        if not cred_status.get("ready"):
            cred_note = (
                "\n\nNote: Zoom credentials are NOT yet configured. "
                "Guide the user to provide them using the set_zoom_credentials tool, "
                "or suggest they run /onboard."
            )

        prompt = f"""{SYSTEM_CONTEXT}{cred_note}

The user says:
<query>
{query}
</query>

Answer directly and concisely. Use the available Zoom tools to fulfill the request."""

        self.messages.append({"role": "user", "content": prompt})


def convert_prompt_message_to_message_param(
    prompt_message: "PromptMessage",
) -> MessageParam:
    role = "user" if prompt_message.role == "user" else "assistant"
    content = prompt_message.content

    if isinstance(content, dict) or hasattr(content, "__dict__"):
        content_type = (
            content.get("type", None)
            if isinstance(content, dict)
            else getattr(content, "type", None)
        )
        if content_type == "text":
            content_text = (
                content.get("text", "")
                if isinstance(content, dict)
                else getattr(content, "text", "")
            )
            return {"role": role, "content": content_text}

    if isinstance(content, list):
        text_blocks = []
        for item in content:
            if isinstance(item, dict) or hasattr(item, "__dict__"):
                item_type = (
                    item.get("type", None)
                    if isinstance(item, dict)
                    else getattr(item, "type", None)
                )
                if item_type == "text":
                    item_text = (
                        item.get("text", "")
                        if isinstance(item, dict)
                        else getattr(item, "text", "")
                    )
                    text_blocks.append({"type": "text", "text": item_text})

        if text_blocks:
            return {"role": role, "content": text_blocks}

    return {"role": role, "content": ""}


def convert_prompt_messages_to_message_params(
    prompt_messages: List[PromptMessage],
) -> List[MessageParam]:
    return [
        convert_prompt_message_to_message_param(msg) for msg in prompt_messages
    ]
