from __future__ import annotations

import logging

from logging_setup import configure_logging


def test_rotating_log_is_created_and_redacts_secret(tmp_path):
    log_path = configure_logging(str(tmp_path), console=False)
    logging.getLogger("test").error("api_key=super-secret Authorization: Bearer-token Bearer abc.def-123")
    logging.shutdown()
    content = open(log_path, encoding="utf-8").read()
    assert "super-secret" not in content
    assert "Bearer-token" not in content
    assert "abc.def-123" not in content
    assert "[REDACTED]" in content
