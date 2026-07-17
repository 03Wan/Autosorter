from __future__ import annotations

import logging
import os
import re
from logging.handlers import RotatingFileHandler


class SensitiveDataFilter(logging.Filter):
    _key_value_pattern = re.compile(
        r"(?i)(api[_ -]?key|access[_ -]?token|authorization)\s*[:=]\s*[^\s,;]+"
    )
    _bearer_pattern = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+")

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        message = self._key_value_pattern.sub(lambda match: f"{match.group(1)}=[REDACTED]", message)
        message = self._bearer_pattern.sub("Bearer [REDACTED]", message)
        record.msg = message
        record.args = ()
        return True


def configure_logging(data_dir: str, *, console: bool = True) -> str:
    os.makedirs(data_dir, exist_ok=True)
    log_path = os.path.join(data_dir, "autosorter.log")
    formatter = logging.Formatter(
        "%(asctime)s - [%(threadName)s] - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    privacy_filter = SensitiveDataFilter()
    handlers: list[logging.Handler] = []
    file_handler = RotatingFileHandler(log_path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.addFilter(privacy_filter)
    handlers.append(file_handler)
    if console:
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        stream.addFilter(privacy_filter)
        handlers.append(stream)
    logging.basicConfig(level=logging.INFO, handlers=handlers, force=True)
    return log_path
