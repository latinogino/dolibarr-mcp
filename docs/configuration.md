# Configuration

The Dolibarr MCP server reads configuration from environment variables. Use a
`.env` file during development or configure the variables directly in the MCP
host application that will launch the server.

| Variable | Description |
| --- | --- |
| `DOLIBARR_URL` / `DOLIBARR_SHOP_URL` | Base API URL, e.g. `https://your-dolibarr.example.com/api/index.php` (legacy configs that still export `DOLIBARR_BASE_URL` are also honoured). |
| `DOLIBARR_API_KEY` | Personal Dolibarr API token assigned to your user. |
| `LOG_LEVEL` | Optional logging level (`INFO`, `DEBUG`, `WARNING`, …). |
| `ALLOW_REF_AUTOGEN` | When `true`, the wrapper auto-generates missing `ref` values for create operations. |
| `REF_AUTOGEN_PREFIX` | Prefix used for generated references (default `AUTO`). |
| `DEBUG_MODE` | When `true`, request/response bodies are logged without secrets. |
| `MAX_RETRIES` | Retries for transient HTTP errors (default `2`). |
| `RETRY_BACKOFF_SECONDS` | Base backoff for retries (default `0.5`). |
| `MCP_SPLIT_RAW_API` | When `true`, replaces `dolibarr_raw_api` by `dolibarr_api_read` (GET) and `dolibarr_api_write` (POST/PUT/DELETE). See [Securing writes](#securing-writes-optional). |
| `MCP_WRITE_DENY_ROUTES` | Comma-separated glob patterns of API routes refused for any write. |
| `MCP_WRITE_DENY_FIELDS` | Comma-separated field names refused anywhere in a write payload. |
| `MCP_WRITE_LOG` | Path of a JSON Lines journal of writes (field names only, never values). |

## Securing writes (optional)

These settings are opt-in: without them the server behaves exactly as before.
They complement, and do not replace, the rights of the Dolibarr user that owns
the API key, which remain the main safeguard: give that user only the
permissions the assistant needs.

- **Split raw API**: `MCP_SPLIT_RAW_API=true` replaces `dolibarr_raw_api` by
  `dolibarr_api_read` (GET only) and `dolibarr_api_write` (POST/PUT/DELETE).
  MCP hosts that support per-tool approval can then auto-approve reads and ask
  for confirmation on writes only.
- **Write guard**: `MCP_WRITE_DENY_ROUTES` and `MCP_WRITE_DENY_FIELDS` refuse,
  with HTTP 403 and before any request is sent, every write to a matching route
  or containing a matching field. It applies to all tools, dedicated or raw.
  Routes are percent-decoded and `..` segments are collapsed before matching, so
  `thirdparties/1/../../users/5` is checked as `users/5`. Field names are
  matched case-insensitively anywhere in the payload, including `array_options`.
- **Write journal**: `MCP_WRITE_LOG` appends one JSON line per write: UTC date,
  method, route, field names, outcome (`ok`, `blocked`, `error`), HTTP status or
  created id. Values are never written. The file is rotated at 5 MB.

```env
MCP_SPLIT_RAW_API=true
MCP_WRITE_DENY_ROUTES=users*,setup*,bankaccounts*,thirdparties/*/bankaccounts*,thirdparties/*/gateways*,mailings*,documents/upload*,contacts/*/createuser*
MCP_WRITE_DENY_FIELDS=iban,iban_prefix,bic,api_key,password,admin
MCP_WRITE_LOG=/var/log/dolibarr-mcp/writes.jsonl
```

On Windows, a virtual environment based on the Microsoft Store Python has its
writes under `%LOCALAPPDATA%` redirected to the package folder: prefer a
journal path outside `AppData`.

## Example `.env`

```env
DOLIBARR_URL=https://your-dolibarr.example.com/api/index.php
DOLIBARR_API_KEY=your_api_key
LOG_LEVEL=INFO
ALLOW_REF_AUTOGEN=true
REF_AUTOGEN_PREFIX=AUTO
DEBUG_MODE=false
```

The [`Config` class](../src/dolibarr_mcp/config.py) is built with
`pydantic-settings`. It validates the values on load, applies alias support for
legacy variable names and raises a descriptive error if placeholder credentials
are detected.

## Testing credentials

Use the standalone helper to verify that the credentials are accepted by
Dolibarr before wiring the server into your MCP host:

```bash
python -m dolibarr_mcp.test_connection --url https://your-dolibarr.example.com/api/index.php --api-key YOUR_KEY
```
