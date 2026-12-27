# Zoom Rooms MCP Server (POC)

Manage Zoom Rooms in plain English. This proof of concept wraps the Zoom REST API in a custom [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server and connects it to Claude through a terminal chat, so you can check rooms, inspect devices, and start or end meetings by asking.

![Terminal demo: listing Zoom Rooms, viewing their devices, and starting a meeting](docs/demo.gif)

*Room IDs, network details, and meeting credentials are redacted in the recording.*

## What you can ask

```
> Can you list all the Zoom Rooms in my tenant?
> Tell me what devices are in each room
> Which rooms are in a meeting right now?
> Let's start a call in @Huddle Space 1
> End meeting <meeting ID>
```

## How it works

```
Terminal chat  <-->  Claude (Anthropic API)
      |
      |  MCP over stdio
      v
zoom_mcp_server.py  -->  zoom_api.py  -->  Zoom REST API
```

1. The chat app starts the MCP server as a subprocess and discovers its tools.
2. Claude reads your request and chooses which tools to call.
3. The app runs those calls through the MCP server, which calls Zoom using Server-to-Server OAuth.
4. The results go back to Claude, which calls more tools or answers you.

### Tools

| Tool | What it does |
| --- | --- |
| `set_zoom_credentials` | Sets Zoom OAuth credentials and validates them by requesting a token |
| `list_rooms` | Lists all Zoom Rooms with their ID, name, and status |
| `list_room_devices` | Lists the devices in a room |
| `get_rooms_in_meeting` | Lists only the rooms currently in a meeting |
| `start_meeting_in_room` | Creates an instant meeting and returns its join details |
| `end_meeting` | Ends an active meeting by ID |

### Resources and prompts

| Name | Type | What it provides |
| --- | --- | --- |
| `zoom://credentials/status` | Resource | Whether Zoom credentials are configured |
| `zoom://rooms` | Resource | Room names and IDs, used for `@` autocomplete |
| `onboard` | Prompt | Guided credential setup, run with `/onboard` |

## Setup

### Prerequisites

- Python 3.10+
- An [Anthropic API key](https://console.anthropic.com/)
- A Zoom account with Zoom Rooms, and a [Server-to-Server OAuth app](https://developers.zoom.us/docs/internal-apps/s2s-oauth/) with scopes to read rooms and their devices and to create and end meetings

### 1. Clone the repository

```bash
git clone https://github.com/npaul007/zoom-mcp-server.git
cd zoom-mcp-server
```

### 2. Configure the environment

Create a `.env` file in the project root. It is ignored by Git.

```bash
ANTHROPIC_API_KEY="your-anthropic-api-key"
CLAUDE_MODEL="your-claude-model-id"

# 1 starts the MCP server with uv, 0 uses python3
USE_UV=1

# Optional: you can also provide these in the chat with /onboard
ZOOM_ACCOUNT_ID="your-account-id"
ZOOM_CLIENT_ID="your-client-id"
ZOOM_CLIENT_SECRET="your-client-secret"
```

### 3. Install and run

With [uv](https://docs.astral.sh/uv/):

```bash
uv sync
uv run main.py
```

With pip (set `USE_UV=0`):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
python3 main.py
```

## Usage

- **Ask a question:** type a request and press Enter.
- **Connect Zoom:** run `/onboard` if your Zoom credentials are not in `.env`.
- **Mention a room:** type `@` to autocomplete room names.
- **Add more MCP servers:** pass their scripts as arguments. This requires uv. A sample document server is included:

  ```bash
  uv run main.py mcp_server.py
  ```

## Project structure

```
main.py               Entry point: starts the MCP server(s) and the chat
zoom_mcp_server.py    Zoom MCP server: tools, resources, and prompt
zoom_api.py           Async Zoom REST client with OAuth token handling
mcp_client.py         MCP client wrapper (stdio)
mcp_server.py         Sample document MCP server
core/
  chat.py             Tool-calling loop
  claude.py           Anthropic API wrapper
  cli.py              Terminal UI and autocomplete
  cli_chat.py         Zoom-specific prompts and commands
  tools.py            Finds and runs MCP tools
```

## Current limitations

- `start_meeting_in_room` does not make a specific room join. It creates an instant meeting and returns details that the room or a person can use to join.
- Credentials entered through `/onboard` pass through the model conversation. `/onboard` also does this with credentials already in `.env`. Valid credentials in `.env` load at startup, so you can skip `/onboard`.
- There are no automated tests yet.
