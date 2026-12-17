"""create_customer lets Dolibarr generate the third-party codes."""

from unittest.mock import AsyncMock

import pytest

from dolibarr_mcp.config import Config
from dolibarr_mcp.dolibarr_client import DolibarrClient


def _client():
    client = DolibarrClient(Config(dolibarr_url="https://erp.example.com", dolibarr_api_key="k"))
    client.request = AsyncMock(return_value=7)
    return client


def _payload(client):
    return client.request.await_args.kwargs["data"]


@pytest.mark.asyncio
async def test_customer_gets_auto_customer_code():
    client = _client()
    await client.create_customer(name="Acme")
    payload = _payload(client)
    assert payload["code_client"] == "auto"
    assert "code_fournisseur" not in payload


@pytest.mark.asyncio
async def test_supplier_gets_auto_supplier_code():
    client = _client()
    await client.create_customer(name="Acme", type=2)
    payload = _payload(client)
    assert payload["code_fournisseur"] == "auto"
    assert "code_client" not in payload


@pytest.mark.asyncio
async def test_customer_and_supplier_get_both_codes():
    client = _client()
    await client.create_customer(name="Acme", type=3)
    payload = _payload(client)
    assert payload["code_client"] == "auto"
    assert payload["code_fournisseur"] == "auto"


@pytest.mark.asyncio
async def test_explicit_code_is_kept():
    client = _client()
    await client.create_customer(name="Acme", code_client="CU-0001")
    assert _payload(client)["code_client"] == "CU-0001"
