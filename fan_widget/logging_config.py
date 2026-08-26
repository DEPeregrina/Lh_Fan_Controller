"""Configuración centralizada de logging con rotación de ficheros."""
from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

LOG_DIR = Path.home() / ".local" / "share" / "fan-widget" / "logs"
LOG_FILE = LOG_DIR / "fan-widget.log"


def setup_logging(debug: bool = False) -> logging.Logger:
    logger = logging.getLogger("fan_widget")
    logger.setLevel(logging.DEBUG if debug else logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)
    except OSError as exc:
        # Un directorio HOME de solo lectura no debe impedir controlar el ventilador.
        logger.addHandler(logging.NullHandler())
        logging.getLogger(__name__).debug("No se pudo crear el log: %s", exc)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(fmt)
    logger.addHandler(console_handler)

    if not any(isinstance(handler, logging.handlers.RotatingFileHandler) for handler in logger.handlers):
        logger.warning("No se pudo escribir %s; se usará solo el registro de consola", LOG_FILE)

    return logger
