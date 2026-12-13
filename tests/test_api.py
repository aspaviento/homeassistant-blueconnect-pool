"""Cloud failures must not expose credentials or private endpoint URLs."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import ClientResponseError

from custom_components.blueconnect_pool.api import (
    AwsCredentials,
    BlueConnectApiClient,
    BlueConnectApiError,
    BlueConnectAuthError,
    redact_payload,
)


def response(data=None, error=None):
    value = MagicMock()
    value.raise_for_status.side_effect = error
    value.json = AsyncMock(return_value=data)
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=value)
    manager.__aexit__ = AsyncMock(return_value=False)
    return manager


def client():
    return BlueConnectApiClient(
        MagicMock(), "synthetic@example.invalid", "synthetic-password", "synthetic-pool", "synthetic-device"
    )


@pytest.mark.asyncio
async def test_login_rejects_bad_credentials_without_logging_secrets(caplog):
    instance = client()
    error = ClientResponseError(MagicMock(), (), status=401, message="private endpoint")
    instance._session.post.return_value = response(error=error)
    with pytest.raises(BlueConnectAuthError) as caught:
        await instance.async_last_measurements()
    assert "private endpoint" not in str(caught.value)
    assert "synthetic-password" not in caplog.text


@pytest.mark.asyncio
async def test_malformed_login_does_not_log_credentials(caplog):
    instance = client()
    instance._session.post.return_value = response({"credentials": {"access_key": "SYNTHETIC_SECRET"}})
    with pytest.raises(BlueConnectApiError):
        await instance.async_last_measurements()
    assert "SYNTHETIC_SECRET" not in caplog.text


@pytest.mark.asyncio
async def test_revoked_temporary_credentials_retry_once():
    instance = client()
    with (
        patch.object(instance, "_async_ensure_credentials", new_callable=AsyncMock) as login,
        patch.object(instance, "_async_signed_get", new_callable=AsyncMock) as get,
    ):
        get.side_effect = [BlueConnectAuthError("Revoked"), {"status": "OK"}]
        assert await instance.async_last_measurements() == {"status": "OK"}
        assert login.await_count == 2
        assert get.await_count == 2
        get.side_effect = BlueConnectAuthError("Rejected")
        with pytest.raises(BlueConnectAuthError):
            await instance.async_last_measurements()
        assert get.await_count == 4


@pytest.mark.asyncio
async def test_invalid_json_becomes_safe_api_error():
    instance = client()
    instance._credentials = AwsCredentials(
        "synthetic", "synthetic", "synthetic", datetime.now(UTC) + timedelta(hours=1)
    )
    manager = response()
    manager.__aenter__.return_value.json.side_effect = ValueError("private response content")
    instance._session.get.return_value = manager
    with pytest.raises(BlueConnectApiError) as caught:
        await instance.async_last_measurements()
    assert "private response content" not in str(caught.value)


def test_redaction_excludes_all_values():
    result = redact_payload({"credentials": {"secret_key": "SYNTHETIC_SECRET"}, "swimming_pool_id": "SYNTHETIC_POOL"})
    assert "SYNTHETIC_SECRET" not in result
    assert "SYNTHETIC_POOL" not in result
