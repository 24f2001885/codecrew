"""Background job queue support using Redis Queue (RQ)."""

import logging

from flask import current_app
from redis import Redis
from rq import Queue, Retry

logger = logging.getLogger(__name__)

DEFAULT_QUEUE_NAME = "default"
RETRY_INTERVALS = [10, 30, 60]


def get_queue():
    """
    Return the configured RQ queue.

    Redis is not initialized in testing mode because tests execute
    jobs synchronously without requiring a Redis server.
    """
    if current_app.config.get("TESTING", False):
        return None

    redis_url = current_app.config.get("REDIS_URL")

    try:
        if not redis_url:
            raise RuntimeError("REDIS_URL is not configured.")

        connection = Redis.from_url(redis_url)

        return Queue(
            DEFAULT_QUEUE_NAME,
            connection=connection,
        )

    except Exception as exc:
        logger.error(
            "Failed to initialize background queue. Error type: %s",
            type(exc).__name__,
        )
        raise


def enqueue(job, *args):
    """
    Execute a job synchronously during testing or enqueue it in RQ.

    Failed queued jobs receive up to three retries with increasing
    delays. Job arguments are never written to application logs.
    """
    if not callable(job):
        raise TypeError("job must be a callable function.")

    job_name = getattr(job, "__qualname__", type(job).__name__)

    # Execute immediately in testing; no Redis or worker required.
    if current_app.config.get("TESTING", False):
        try:
            return job(*args)

        except Exception as exc:
            logger.error(
                "Synchronous job '%s' failed. Error type: %s",
                job_name,
                type(exc).__name__,
            )
            raise

    # Queue the job in development and production.
    queue = get_queue()

    try:
        return queue.enqueue(
            job,
            *args,
            retry=Retry(
                max=3,
                interval=RETRY_INTERVALS,
            ),
        )

    except Exception as exc:
        logger.error(
            "Failed to enqueue job '%s'. Error type: %s",
            job_name,
            type(exc).__name__,
        )
        raise
