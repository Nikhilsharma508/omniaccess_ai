import os
import logging
from logging.handlers import RotatingFileHandler
from backend.src.config import settings

def setup_logging():
    """Configures logging to write to both the console and a rotating file."""
    # Ensure directory exists
    log_dir = os.path.dirname(settings.log_file_path)
    os.makedirs(log_dir, exist_ok=True)

    log_formatter = logging.Formatter(
        "%(asctime)s │ %(levelname)-8s │ %(name)s │ %(message)s",
        datefmt="%H:%M:%S"
    )

    root_logger = logging.getLogger()
    
    # Only setup once if handlers aren't already present
    if not root_logger.handlers:
        root_logger.setLevel(logging.INFO)

        # Console Handler
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(log_formatter)
        root_logger.addHandler(console_handler)

        # File Handler (rotate at 10MB, keep 5 backups)
        file_handler = RotatingFileHandler(
            settings.log_file_path, 
            maxBytes=10*1024*1024, 
            backupCount=5,
            encoding="utf-8"
        )
        file_handler.setFormatter(log_formatter)
        root_logger.addHandler(file_handler)

    return root_logger
