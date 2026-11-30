import asyncio
import logging
import signal

from app.application.production_worker import ProductionWorker
from app.core.config import Settings
from app.core.logging import configure_logging
from app.infrastructure.database import Database

logger = logging.getLogger(__name__)


async def main() -> None:
    settings = Settings()
    configure_logging(settings.log_level)
    database = Database(settings)
    worker = ProductionWorker(settings=settings, database=database)
    loop = asyncio.get_running_loop()
    for signal_name in ("SIGINT", "SIGTERM"):
        signal_value = getattr(signal, signal_name, None)
        if signal_value is not None:
            try:
                loop.add_signal_handler(signal_value, worker.request_stop)
            except NotImplementedError:
                pass
    logger.info("production worker started", extra={"worker_id": worker.worker_id})
    try:
        await worker.run_forever()
    finally:
        worker.request_stop()
        await database.dispose()


if __name__ == "__main__":
    asyncio.run(main())
