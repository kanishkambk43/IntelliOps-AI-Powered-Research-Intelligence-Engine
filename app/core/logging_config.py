
import logging
import sys

import colorlog

from app.core.request_context import request_id_context


class RequestIDFilter(logging.Filter):
    def filter(self, record):
        record.request_id = request_id_context.get()
        return True


def setup_logging(log_level: str = "INFO") -> None:

    level = getattr(
        logging,
        log_level.upper(),
        logging.INFO
    )

    formatter = colorlog.ColoredFormatter(
        "%(log_color)s%(asctime)s | %(levelname)-8s | "
        "request=%(request_id)s | %(name)s | "
        "%(message)s%(reset)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        log_colors={
            "DEBUG": "cyan",
            "INFO": "green",
            "WARNING": "yellow",
            "ERROR": "red",
            "CRITICAL": "bold_red",
        },
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    # Attach the request ID to every record processed
    # by this handler.
    handler.addFilter(RequestIDFilter())

    logging.basicConfig(
        level=level,
        handlers=[handler],
        force=True,
    )

    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.WARNING
    )

    logging.getLogger("sqlalchemy.pool").setLevel(
        logging.WARNING
    )

    logging.getLogger(__name__).info(
        "IntelliOps request-aware logging initialized"
    )
