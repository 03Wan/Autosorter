from __future__ import annotations

import credential_store


def test_credential_store_roundtrip_uses_os_backend(monkeypatch):
    values = {}
    monkeypatch.setattr(
        credential_store.keyring,
        "set_password",
        lambda service, account, value: values.__setitem__((service, account), value),
    )
    monkeypatch.setattr(
        credential_store.keyring,
        "get_password",
        lambda service, account: values.get((service, account)),
    )

    assert credential_store.store_api_key("secret-value")
    assert credential_store.load_api_key() == "secret-value"
    assert credential_store.store_update_token("release-token")
    assert credential_store.load_update_token() == "release-token"
    assert credential_store.is_real_secret("secret-value")
    assert not credential_store.is_real_secret(credential_store.CONFIG_MARKER)
