"""
Logging setup, driven entirely by the settings in app/core/config.py.

Call configure_logging() once when the app starts (main.py does this).
In any other module, use:
    import logging
    logger = logging.getLogger(__name__)
"""

import logging.config

from app.core.config import settings

_FORMATS = {
    "simple": "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    "detailed": "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s",
}


def configure_logging() -> None:
    handlers = {
        "console": {"class": "logging.StreamHandler", "formatter": "default"},
    }
    if settings.log_to_file:
        settings.log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers["file"] = {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(settings.log_file),
            "maxBytes": 5_000_000,
            "backupCount": 3,
            "encoding": "utf-8",
            "formatter": "default",
        }

    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {"default": {"format": _FORMATS[settings.log_format]}},
            "handlers": handlers,
            "root": {"level": settings.log_level, "handlers": list(handlers)},
        }
    )