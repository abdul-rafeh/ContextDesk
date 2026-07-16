from __future__ import annotations

import argparse
import asyncio
import logging
import signal
from uuid import uuid4

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.logging import configure_logging
from app.services.document_processing import DocumentProcessingService

logger = logging.getLogger("contextdesk.document_processor")
shutdown_requested = asyncio.Event()


async def run_once(worker_id: str) -> bool:
    async with AsyncSessionLocal() as session:
        service = DocumentProcessingService(session)
        processed = await service.process_next_job(worker_id=worker_id)
    return processed


async def run_worker(*, worker_id: str, once: bool) -> None:
    settings = get_settings()
    configure_logging(settings, service="worker")
    logger.info("document_processor_started worker_id=%s once=%s", worker_id, once)
    processed_count = 0

    while not shutdown_requested.is_set():
        processed_any = False
        for _ in range(max(settings.document_worker_batch_size, 1)):
            processed = await run_once(worker_id)
            processed_any = processed_any or processed
            if not processed:
                break
            processed_count += 1
            if settings.worker_max_jobs_per_process and (
                processed_count >= settings.worker_max_jobs_per_process
            ):
                logger.info("document_processor_max_jobs_reached count=%s", processed_count)
                return

        if once:
            logger.info("document_processor_once_complete processed=%s", processed_any)
            return

        try:
            await asyncio.wait_for(
                shutdown_requested.wait(),
                timeout=max(settings.document_worker_poll_seconds, 1),
            )
        except TimeoutError:
            pass
    logger.info("document_processor_shutdown worker_id=%s processed=%s", worker_id, processed_count)


def install_signal_handlers() -> None:
    loop = asyncio.get_running_loop()
    for signal_name in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signal_name, shutdown_requested.set)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the ContextDesk document processor worker.")
    parser.add_argument("--once", action="store_true", help="Process one available batch and exit.")
    parser.add_argument("--worker-id", default="", help="Stable worker identifier for job locks.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = get_settings()
    worker_id = args.worker_id or settings.document_worker_id or f"worker-{uuid4()}"

    async def runner() -> None:
        install_signal_handlers()
        await run_worker(worker_id=worker_id, once=args.once)

    asyncio.run(runner())


if __name__ == "__main__":
    main()
