"""Keep Gmail request details out of third-party diagnostic logs."""

import logging
from contextvars import ContextVar

_private_request = ContextVar("gmail_private_request", default=False)
_PRIVATE_LOGGERS = ("httpx", "httpcore", "fastmcp", "mcp", "langchain", "langgraph",
                    "langsmith", "sqlalchemy", "urllib3")


class PrivateGmailLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not _private_request.get():
            return True
        return not any(record.name == name or record.name.startswith(name + ".")
                       for name in _PRIVATE_LOGGERS)


def protect_diagnostic_logs() -> None:
    """Filter existing log handlers while a Gmail request is active."""
    loggers = [logging.getLogger()]
    loggers.extend(logger for logger in logging.Logger.manager.loggerDict.values()
                   if isinstance(logger, logging.Logger))
    for logger in loggers:
        for handler in logger.handlers:
            if not any(isinstance(item, PrivateGmailLogFilter) for item in handler.filters):
                handler.addFilter(PrivateGmailLogFilter())


class PrivateGmailMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or not path.startswith(("/gmail/", "/api/email/")):
            await self.app(scope, receive, send)
            return
        token = _private_request.set(True)
        try:
            await self.app(scope, receive, send)
        finally:
            _private_request.reset(token)
