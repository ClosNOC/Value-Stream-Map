# MCP server: using the platform from Claude or another AI assistant

The platform includes a Model Context Protocol (MCP) server. An assistant connected to it can read your value stream maps, quote the platform's metrics and issues, and, if you allow it, build and edit drafts.

It is optional. Nothing else in the platform depends on it, and the platform works the same without it.

## What an assistant can do

| Tool | What it does | Needs editing enabled |
|---|---|---|
| `get_company_overview` | One company (`organization`; without it, the names when there are several): where to start, every stream, the links between them, and every shared dependency with the activities relying on it | No |
| `get_improvement_targets` | Where to start and where to look, for one map (`version_id`, with what would help most) or one company (`organization`), each with its evidence | No |
| `list_maps` | Lists maps with their latest version | No |
| `get_map` | Reads one version: value stream, scope, activities, flows, summary metrics | No |
| `get_metrics` | All metrics the engine calculates, with kind, origin and citation | No |
| `explain_metric` | Formula, inputs and assumptions behind one metric | No |
| `list_issues` | Rules that fire on a version, with citations | No |
| `list_rules` | The rule catalogue | No |
| `export_map` | The full model in the JSON file format | No |
| `create_map` | Creates a new draft map | Yes |
| `add_activity` | Adds an activity, or a step inside one | Yes |
| `add_flow` | Connects two nodes | Yes |
| `apply_operations` | Low-level edits: update, remove, scope, calendar | Yes |
| `import_map` | Creates a map from a JSON document | Yes |
| `new_draft` | Starts a draft from a locked version | Yes |

## What an assistant cannot do

These limits are enforced by the server, not left to the assistant.

- **Lock a version or acknowledge a warning.** There is no tool for either. Those stay with a person, in the workspace.
- **Change a locked version.** It can only start a new draft from one.
- **Edit anything when editing is off**, which is the default for a new connection. After an update of the platform, reconnect the assistant: a running connection keeps the old version and can fail on newer maps.
- **Replace a whole model in one step.** Changes must be individual operations that can be reviewed.
- **Calculate metrics.** Every number comes from the platform's engine and is labelled as calculated, with its origin.

Also built in:

- Every edit is written to the audit log under the assistant's name (`VSM_MCP_ACTOR`).
- A value an assistant enters is recorded as an **assumption** unless it states another source. The server's instructions tell it not to mark a value as observed unless you said so.

## Privacy

Whatever an assistant reads through this server is sent to that assistant's provider (Anthropic, OpenAI, or whoever runs it). Connecting an assistant is how you enable that. Do not connect one to maps you are not allowed to share.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `VSM_DATABASE_URL` | the file of this user | Where the maps are kept |
| `VSM_MCP_ALLOW_EDITS` | off | Set to `1` to offer the editing tools |
| `VSM_MCP_ACTOR` | `ai:assistant` | Name recorded in the audit log |

The program itself does not need to be running.

## Connecting an assistant: the easy way

In the product, open **Connect an AI assistant** (in the menu at the top).

1. Choose whether the assistant may edit drafts. Leave it off for read-only.
2. Click **Connect** beside Claude Desktop or Claude Code.
3. Do what the page says next: restart Claude Desktop, or start a new Claude Code session.

What the button does:

| Assistant | What is changed | Undo |
|---|---|---|
| Claude Desktop | One entry, `value-stream-maps`, is added to `claude_desktop_config.json`. Every other setting is kept. A copy of the file as it was is saved beside it the first time. A file that cannot be read is left untouched. | **Disconnect** removes the entry. |
| Claude Code | `claude mcp add value-stream-maps --scope user …` is run, so it works from any folder. | **Disconnect** runs `claude mcp remove`. |

The entry starts the server with this installation's own Python and points it at the same maps, so nothing else needs to be on the PATH.

Connecting and disconnecting are written to the audit log.

## Doing it by hand

The page's "Another assistant, or doing it by hand" section shows the settings to paste into any assistant that can start a local MCP server.

## Assistants that connect over the network

Not supported, on purpose. The server speaks only to a program on the same computer and never listens on the network. For an assistant that cannot start local programs, save a map as a file and attach it, if you may share that map.

## Things to try

- "Give me an overview of the company's supply chain. What does everything depend on?"
- "Where should we look first to improve, and how solid is the evidence for each?"
- "List my value stream maps and tell me which activity takes the largest share of lead time for my company."
- "Why is the activity ratio incomplete? What would I need to record to fix it?"
- "Create a draft map for our invoice approval process: receive invoice, match to purchase order, approve, pay. I don't have times yet."

## Tests

`backend/tests/test_mcp_server.py`, including a real client session over stdio.
