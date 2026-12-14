import json
import logging
import sys
from datetime import UTC, datetime

from forgecode.core.config import Settings


class JsonFormatter(logging.Formatter):
    """Format application logs as structured JSON."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.fromtimestamp(
                record.created,
                tz=UTC,
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        event = getattr(record, "event", None)

        if event is not None:
            log_entry["event"] = event

        request_id = getattr(record, "request_id", None)

        if request_id is not None:
            log_entry["request_id"] = request_id

        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(
            log_entry,
            ensure_ascii=False,
            default=str,
        )


class ForgeCodeStreamHandler(logging.StreamHandler):
    """Dedicated handler for ForgeCode application logs."""


def configure_logging(settings: Settings) -> None:
    """Configure application-wide structured logging."""

    root_logger = logging.getLogger()

    handler = next(
        (
            item
            for item in root_logger.handlers
            if isinstance(item, ForgeCodeStreamHandler)
        ),
        None,
    )

    if handler is None:
        handler = ForgeCodeStreamHandler(sys.stdout)
        root_logger.addHandler(handler)

    handler.setFormatter(JsonFormatter())

    log_level = logging.getLevelNamesMapping().get(
        settings.log_level,
        logging.INFO,
    )

    root_logger.setLevel(log_level)
