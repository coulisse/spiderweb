#timers
TIMER_VISIT = 1000
TIMER_ADXO = 12 * 3600
TIMER_WHO = 7 * 60

#files and path
LOCAL = 'local'
LOCAL_CFG = LOCAL+'/cfg'
LOCAL_DATA = LOCAL+'/data'
LOCAL_LOG = LOCAL+'/log'
CFG_JSON = LOCAL_CFG+"/config.json"
SECRET_KEY_FILE = LOCAL_DATA+"/secret_keys.json"
DEFAULT_SESSION_HOURS = 12
CFG_JSON_TEMPLATE = CFG_JSON+".template"
BANDS = LOCAL_CFG+"/bands.json"
MODES = LOCAL_CFG+"/modes.json"
CONTINENTS = LOCAL_CFG+"/continents.json"
COUNTRIES = LOCAL_CFG+"/country.json"
INI_CONFIG = LOCAL_CFG+"/webapp_log_config.ini"
VISITS_FILE = LOCAL_DATA+"/visits.json"
CTY_DATA = LOCAL_DATA+"/cty_wt_mod.dat"
VERSION_FILE = "static/version.txt"
BANDPLAN = "static/bandplan.svg"


#various
SOLAR_DATA_URL = "https://www.hamqsl.com/solarxml.php"

DEFAULT_ADMIN_USERNAME = 'admin'
DEFAULT_ADMIN_PASSWORD = 'password' # This password MUST be changed

WHO_TIMEOUT = 10 #timeout in seconds

# WebSDR opened by the headphones icon of a spot: {freq} is in kHz, {mode} is usb, lsb or cw
DEFAULT_WEBSDR_URL = "http://websdr.ewi.utwente.nl:8901/?tune={freq}{mode}"


def websdr_url(cfg_data):
    """URL of the WebSDR for the headphones icon, or "" when the icon is disabled (websdr_enabled, default true)."""
    if cfg_data.get("websdr_enabled", True) is not True:
        return ""
    return cfg_data.get("websdr_url", DEFAULT_WEBSDR_URL)
