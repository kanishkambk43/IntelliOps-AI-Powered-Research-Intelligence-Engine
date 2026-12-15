
import asyncio
import logging
import time
from functools import wraps

logger = logging.getLogger(__name__)


def track_node_time(func):
    """
    Track execution time of an async LangGraph node.
    """

    @wraps(func)
    async def wrapper(*args, **kwargs):

        start_time = time.perf_counter()
        status = "completed"

        try:
            return await func(*args, **kwargs)

        except asyncio.CancelledError:
            status = "cancelled"
            raise

        except Exception:
            status = "failed"
            raise

        finally:
            duration = time.perf_counter() - start_time

            logger.info(
                "LangGraph node=%s status=%s duration=%.3fs",
                func.__name__,
                status,
                duration
            )

    return wrapper
