"""Entry point: `flask --app webapp.py run`, `python webapp.py` and wsgi.py (bjoern) use the `app` defined here."""
import logging
import logging.config

import lib.constants as CONST
from lib.util import copy_missing, check_create_path
from lib.web import create_app

# --- Logging Setup ---
# Step 1: Check if the log configuration file exists
try:
    logging.config.fileConfig(CONST.INI_CONFIG, disable_existing_loggers=True)
    logger = logging.getLogger(__name__)
    logger.info("Logging configured using file: %s", CONST.INI_CONFIG)
except FileNotFoundError:
    # Step 2: If the file doesn't exist, set up a basic logging configuration
    logging.basicConfig(
        level=logging.INFO,  # Set the default logging level
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(),  # Log to console
        ]
    )
    logger = logging.getLogger(__name__)
    logger.warning("Log configuration file not found (%s) Using basic logging configuration.", CONST.INI_CONFIG)
except Exception as e:
    # Catch other potential errors during file configuration
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[logging.StreamHandler()]
    )
    logger = logging.getLogger(__name__)
    logger.error("Error loading log configuration from file (%s): %s. Using basic error logging.", CONST.INI_CONFIG, e)

# --- Application Initialization for 'flask run' and direct execution ---

# Step 1: Ensure local paths exist *before* trying to load config or initialize anything that relies on them.
copy_missing('cfg', CONST.LOCAL_CFG)
check_create_path(CONST.LOCAL_LOG)
check_create_path(CONST.LOCAL_DATA)

# Step 2: Create the Flask application: all the setup is in lib/web.
app = create_app(logger)

# --- Direct Execution (for `python webapp.py`) ---
if __name__ == "__main__":
    logger.info("Running application via direct script execution (__main__).")
    app.run(host="0.0.0.0", port=5000, debug=app.config.get("DEBUG", False))
