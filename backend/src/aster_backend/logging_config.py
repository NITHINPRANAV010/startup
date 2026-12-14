import json
import logging
from datetime import UTC, datetime


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("task_id", "event_type", "error_code"):
            value = getattr(record, key, None)
            if value is not None:
                data[key] = value
        return json.dumps(data, separators=(",", ":"), default=str)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    access_logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, OAuthCallbackAccessFilter) for f in access_logger.filters):
        access_logger.addFilter(OAuthCallbackAccessFilter())


class OAuthCallbackAccessFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        return (
            "/api/v1/integrations/google/callback" not in message
            and "/api/v1/integrations/gmail/callback" not in message
        )
