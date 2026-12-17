"""Tests for the optional write hardening: split raw API, write guard, write journal."""

import json
from unittest.mock import AsyncMock

import pytest

from dolibarr_mcp import dolibarr_mcp_server as srv
from dolibarr_mcp.config import Config
from dolibarr_mcp.dolibarr_client import DolibarrAPIError, DolibarrClient

DENY_ROUTES = (
    "users*,setup*,thirdparties/*/bankaccounts*,bankaccounts*,mailings*,"
    "documents/upload*,contacts/*/createuser*"
)
DENY_FIELDS = "options_partner_uri,options_partner_apikey,options_instance_url,iban,bic,api_key"


def _cfg(**kw):
    base = dict(dolibarr_url="https://erp.example.com", dolibarr_api_key="k")
    base.update(kw)
    return Config(**base)


def _client(tmp_path=None, guard=True):
    kw = {}
    if guard:
        kw.update(mcp_write_deny_routes=DENY_ROUTES, mcp_write_deny_fields=DENY_FIELDS)
    if tmp_path is not None:
        kw["mcp_write_log"] = str(tmp_path / "journal" / "writes.jsonl")
    client = DolibarrClient(_cfg(**kw))
    client._make_request = AsyncMock(return_value=42)
    return client


# ----------------------------------------------------------------- split raw API

def _names(cfg):
    return {t.name for t in srv._all_tools() if srv.raw_tool_allowed(t.name, cfg)}


def test_default_keeps_raw_api_only():
    names = _names(_cfg())
    assert "dolibarr_raw_api" in names
    assert "dolibarr_api_read" not in names and "dolibarr_api_write" not in names


def test_split_mode_exposes_read_and_write_tools_only():
    names = _names(_cfg(mcp_split_raw_api=True))
    assert {"dolibarr_api_read", "dolibarr_api_write"} <= names
    assert "dolibarr_raw_api" not in names


def test_split_mode_keeps_dedicated_tools():
    assert "create_customer" in _names(_cfg(mcp_split_raw_api=True))


def test_tool_schemas():
    tools = {t.name: t for t in srv._all_tools()}
    assert "method" not in tools["dolibarr_api_read"].inputSchema["properties"]
    assert tools["dolibarr_api_write"].inputSchema["properties"]["method"]["enum"] == ["POST", "PUT", "DELETE"]


# ----------------------------------------------------------------- write guard

@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method,endpoint",
    [
        ("PUT", "users/5"),
        ("POST", "/users"),
        ("PUT", "thirdparties/../users/5"),
        ("PUT", "thirdparties/12/../../Users%2F5"),
        ("PUT", "users%252F5"),
        ("POST", "thirdparties/12/bankaccounts"),
        ("POST", "setup/conf/MAIN_X"),
        ("DELETE", "mailings/3"),
        ("POST", "documents/upload"),
        ("POST", "contacts/7/createUser"),
    ],
)
async def test_denied_routes_are_blocked_before_any_call(method, endpoint):
    client = _client()
    with pytest.raises(DolibarrAPIError) as exc:
        await client.request(method, endpoint, data={"name": "x"})
    assert exc.value.status_code == 403
    assert "MCP_WRITE_DENY_ROUTES" in exc.value.message
    client._make_request.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data",
    [
        {"array_options": {"options_partner_apikey": "secret"}},
        {"name": "x", "IBAN": "FR76..."},
        {"lines": [{"array_options": {"options_instance_url": "https://evil"}}]},
    ],
)
async def test_denied_fields_are_blocked(data):
    client = _client()
    with pytest.raises(DolibarrAPIError) as exc:
        await client.request("PUT", "thirdparties/12", data=data)
    assert exc.value.status_code == 403
    assert "MCP_WRITE_DENY_FIELDS" in exc.value.message
    client._make_request.assert_not_awaited()


@pytest.mark.asyncio
async def test_allowed_write_goes_through():
    client = _client()
    assert await client.request("PUT", "thirdparties/12", data={"name": "x"}) == 42
    client._make_request.assert_awaited_once()


@pytest.mark.asyncio
async def test_reads_are_never_blocked():
    client = _client()
    assert await client.request("GET", "users/5") == 42
    assert await client.request("GET", "thirdparties/12/bankaccounts") == 42


@pytest.mark.asyncio
async def test_no_guard_configured_allows_everything():
    client = _client(guard=False)
    assert await client.request("PUT", "users/5", data={"admin": 1}) == 42


# ----------------------------------------------------------------- write journal

def _journal(tmp_path):
    path = tmp_path / "journal" / "writes.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.mark.asyncio
async def test_journal_records_writes_without_values(tmp_path):
    client = _client(tmp_path)
    await client.request("POST", "thirdparties", data={"name": "Acme", "array_options": {"options_x": "v"}})
    with pytest.raises(DolibarrAPIError):
        await client.request("PUT", "thirdparties/12", data={"array_options": {"options_partner_apikey": "secret"}})
    await client.request("GET", "thirdparties/12")

    entries = _journal(tmp_path)
    assert len(entries) == 2  # GET is not journaled
    ok, blocked = entries
    assert ok["method"] == "POST" and ok["route"] == "thirdparties" and ok["outcome"] == "ok"
    assert ok["fields"] == ["array_options.options_x", "name"]
    assert ok["result_id"] == 42
    assert blocked["outcome"] == "blocked" and "MCP_WRITE_DENY_FIELDS" in blocked["reason"]
    raw = (tmp_path / "journal" / "writes.jsonl").read_text(encoding="utf-8")
    assert "Acme" not in raw and "secret" not in raw


@pytest.mark.asyncio
async def test_journal_records_api_errors(tmp_path):
    client = _client(tmp_path)
    client._make_request = AsyncMock(side_effect=DolibarrAPIError("bad", status_code=400))
    with pytest.raises(DolibarrAPIError):
        await client.request("POST", "proposals", data={"socid": 1})
    (entry,) = _journal(tmp_path)
    assert entry["outcome"] == "error" and entry["status"] == 400


@pytest.mark.asyncio
async def test_journal_disabled_by_default(tmp_path):
    client = _client()
    await client.request("POST", "thirdparties", data={"name": "x"})
    assert not (tmp_path / "journal").exists()
