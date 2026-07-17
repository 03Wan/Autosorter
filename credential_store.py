from __future__ import annotations

import logging

import keyring
from keyring.errors import KeyringError, PasswordDeleteError


SERVICE_NAME = "Autosorter"
API_KEY_ACCOUNT = "llm-api-key"
UPDATE_TOKEN_ACCOUNT = "update-access-token"
CONFIG_MARKER = "KEYRING"
PLACEHOLDERS = {"", "YOUR_API_KEY", CONFIG_MARKER}


def is_real_secret(value: str | None) -> bool:
    return str(value or "").strip() not in PLACEHOLDERS


def _load_secret(account: str) -> str:
    try:
        return (keyring.get_password(SERVICE_NAME, account) or "").strip()
    except KeyringError as exc:
        logging.error("读取系统凭据库失败: %s", exc)
        return ""


def _store_secret(account: str, value: str) -> bool:
    secret = (value or "").strip()
    try:
        if not secret or secret == "YOUR_API_KEY":
            try:
                keyring.delete_password(SERVICE_NAME, account)
            except PasswordDeleteError:
                pass
            return True
        keyring.set_password(SERVICE_NAME, account, secret)
        return True
    except KeyringError as exc:
        logging.error("保存到系统凭据库失败: %s", exc)
        return False


def load_api_key() -> str:
    return _load_secret(API_KEY_ACCOUNT)


def store_api_key(value: str) -> bool:
    return _store_secret(API_KEY_ACCOUNT, value)


def load_update_token() -> str:
    return _load_secret(UPDATE_TOKEN_ACCOUNT)


def store_update_token(value: str) -> bool:
    return _store_secret(UPDATE_TOKEN_ACCOUNT, value)
