import json
import os
import shutil
import tempfile

import lib.constants as CONST
from lib.config_schema import validate_config
from lib import env_config


class AppConfig:
    """Manages application configuration loading and saving."""
    BACKUP = CONST.CFG_JSON + ".bak"

    def __init__(self, logger):
        self.logger = logger
        self.cfg = self._load_config()
        self._apply_environment()

    def _read(self, path):
        with open(path) as json_data_file:
            return json.load(json_data_file)

    def _load_config(self):
        """Loads configuration from JSON files; an invalid file is replaced by the last good copy."""
        try:
            cfg = self._read(CONST.CFG_JSON)
        except FileNotFoundError:
            self.logger.warning(f"config.json not found in: {CONST.LOCAL_CFG}. Falling back to template.")
            try:
                return self._read(CONST.CFG_JSON_TEMPLATE)
            except Exception as e:
                self.logger.error(f"Error loading template config: {e}")
                return None
        except ValueError as e:
            self.logger.error(f"config.json is not valid JSON: {e}")
            cfg = None
        if cfg is not None:
            errors = validate_config(cfg)
            if not errors:
                return cfg
            self.logger.error("config.json is not valid: %s", "; ".join(errors))
        try:
            backup = self._read(self.BACKUP)
            if not validate_config(backup):
                self.logger.warning("Using the last good configuration (%s)", self.BACKUP)
                return backup
        except (OSError, ValueError):
            pass
        return cfg  # nothing better: the errors are in the log

    def _apply_environment(self):
        """The environment variables win over the file and are saved in it, when they change something."""
        if self.cfg is None:
            return
        with_env = env_config.apply(self.cfg)
        if with_env != self.cfg:
            self.logger.info("Configuration set by environment variables: %s", ", ".join(sorted(env_config.locked_keys())))
            if not self.save_config(with_env):
                self.cfg = with_env

    def save_config(self, new_cfg_data):
        """Saves a valid configuration, keeping the previous one as a backup. Returns True when saved."""
        new_cfg_data = env_config.apply(new_cfg_data)    # what the environment sets cannot be changed from the page
        errors = validate_config(new_cfg_data)
        if errors:
            self.logger.error("Configuration refused: %s", "; ".join(errors))
            return False
        try:
            os.makedirs(os.path.dirname(CONST.CFG_JSON), exist_ok=True)
            if os.path.exists(CONST.CFG_JSON):
                shutil.copy2(CONST.CFG_JSON, self.BACKUP)
            # written to a temporary file and then renamed: a crash cannot leave a half file
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(CONST.CFG_JSON), suffix=".tmp")
            with os.fdopen(fd, 'w') as f:
                json.dump(new_cfg_data, f, indent=2)
            os.chmod(tmp, 0o600)
            os.replace(tmp, CONST.CFG_JSON)
            self.cfg = new_cfg_data  # Update the in-memory config
            self.logger.info("Configuration saved successfully.")
            return True
        except Exception as e:
            self.logger.error(f"Error saving configuration: {e}")
            return False
