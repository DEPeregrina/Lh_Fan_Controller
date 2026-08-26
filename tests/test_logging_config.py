import logging
import unittest
from unittest.mock import patch

from fan_widget.logging_config import setup_logging


class LoggingConfigTests(unittest.TestCase):
    def tearDown(self):
        logging.getLogger("fan_widget").handlers.clear()

    def test_read_only_log_directory_falls_back_to_console(self):
        with patch("pathlib.Path.mkdir", side_effect=OSError("read-only")):
            logger = setup_logging()
        self.assertTrue(any(isinstance(handler, logging.StreamHandler) for handler in logger.handlers))


if __name__ == "__main__":
    unittest.main()
