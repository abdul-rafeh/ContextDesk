from __future__ import annotations

import argparse
import asyncio
import logging
import signal

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.logging import configure_logging
from app.services.document_processing import DocumentProcessingService

logger = logging.getLogger("contextdesk.scheduler")
shutdown_requested = asyncio.Event()


async def recover_stale_jobs() -> int:
    async with AsyncSessionLocal() as session:
        service = DocumentProcessingService(session)
        return await service.recover_stale_jobs()


async def run_scheduler(*, once: bool) -> None:
    settings = get_settings()
    configure_logging(settings, service="scheduler")
    logger.info("scheduler_started once=%s", once)

    while not shutdown_requested.is_set():
        recovered = await recover_stale_jobs()
        logger.info("scheduler_recovered_stale_jobs count=%s", recovered)
        if once:
            return
        try:
            await asyncio.wait_for(
                shutdown_requested.wait(),
                timeout=max(settings.job_stale_after_seconds // 2, 30),
            )
        except TimeoutError:
            pass
    logger.info("scheduler_shutdown")


def install_signal_handlers() -> None:
    loop = asyncio.get_running_loop()
    for signal_name in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signal_name, shutdown_requested.set)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run ContextDesk operational scheduler.")
    parser.add_argument("--once", action="store_true", help="Run one maintenance pass and exit.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    async def runner() -> None:
        install_signal_handlers()
        await run_scheduler(once=args.once)

    asyncio.run(runner())


if __name__ == "__main__":
    main()
