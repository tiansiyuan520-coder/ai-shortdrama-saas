import json
import logging
from datetime import UTC, datetime
from logging import LogRecord


class JsonFormatter(logging.Formatter):
    def format(self, record: LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("request_id", "method", "path", "status_code", "duration_ms"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


class RequestContextFilter(logging.Filter):
    def filter(self, record: LogRecord) -> bool:
        from app.core.request_context import request_id_context

        if getattr(record, "request_id", None) is None:
            request_id = request_id_context.get()
            if request_id:
                record.request_id = request_id
        return True


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RequestContextFilter())
    logging.basicConfig(level=level.upper(), handlers=[handler], force=True)
    # httpx INFO logs include complete request URLs. Provider result URLs can be
    # short-lived signed links, so transport logs stay at WARNING or higher.
    logging.getLogger("httpx").setLevel(logging.WARNING)
