
from contextvars import ContextVar #ContextVar stores information separately for each asynchronous request.

request_id_context: ContextVar[str] = ContextVar(
    "request_id",
    default="-"
)
