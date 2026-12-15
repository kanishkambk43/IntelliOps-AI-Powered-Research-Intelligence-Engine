
import logging
from uuid import uuid4

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.request_context import request_id_context


logger = logging.getLogger(__name__)


class RequestIDMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next):
        request_id = uuid4().hex[:12]

        token = request_id_context.set(request_id)

        request.state.request_id = request_id

        try:
            logger.info(
                "Request started: %s %s",
                request.method,
                request.url.path
            )

            response = await call_next(request)

            response.headers["X-Request-ID"] = request_id

            logger.info(
                "Request finished: %s %s status=%d",
                request.method,
                request.url.path,
                response.status_code
            )

            return response

        except Exception:
            logger.exception(
                "Unhandled request error: %s %s",
                request.method,
                request.url.path
            )
            raise

        finally:
            request_id_context.reset(token)
