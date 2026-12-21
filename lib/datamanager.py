import json
import threading
import time

import lib.constants as CONST
from lib.spotmode import spot_mode, exclusive_modes
from lib.adxo import get_adxo_events
from lib.qry import query_manager
from lib.cty import prefix_table
from lib.plot_data_provider import ContinentsBandsProvider, SpotsPerMounthProvider, SpotsTrend, HourBand, WorldDxSpotsLive
from lib.qry_builder import query_build, query_build_callsign, query_build_callsing_list

PROVIDERS = ("heatmap_cbp", "bar_graph_spm", "line_graph_st", "bubble_graph_hb", "geo_graph_wdsl")


class DataManager:
    """Manages various data objects and query functionalities."""
    def __init__(self, logger, config):
        self.logger = logger
        self.config = config
        self.band_frequencies = {}
        self.modes_frequencies = {}
        self.continents_cq = {}
        self.pfxt = None
        self.qm = None
        self.heatmap_cbp = None
        self.bar_graph_spm = None
        self.line_graph_st = None
        self.bubble_graph_hb = None
        self.geo_graph_wdsl = None
        self.visits = self._load_visits()
        self.adxo_events = None
        self._init_reload_state()

        self._init_data_objects()

    def _init_reload_state(self):
        """The state of the reload of the data objects that runs in the background."""
        self._status_lock = threading.Lock()
        self._status = False
        self._status_at = None
        self._reload_lock = threading.Lock()
        self._reload_again = False
        self.reloading = False
        self.reload_error = None

    def _load_visits(self):
        """Loads visit data from file."""
        try:
            with open(CONST.VISITS_FILE) as json_visitors:
                visits = json.load(json_visitors)
        except FileNotFoundError:
            visits = {}
        except json.decoder.JSONDecodeError:
            self.logger.warning("No valid data in visit JSON. Resetting visits.")
            visits = {}
        return visits

    def save_visits(self):
        """Saves current visit data to file."""
        with open(CONST.VISITS_FILE, "w") as json_file:
            json.dump(self.visits, json_file)
        self.logger.info(f'Visits saved to: {CONST.VISITS_FILE}')

    def _build_data_objects(self):
        """Builds the data objects, without touching the ones in use. It is slow: the providers ask the database."""
        with open(CONST.BANDS) as json_bands:
            band_frequencies = json.load(json_bands)

        with open(CONST.MODES) as json_modes:
            modes_frequencies = exclusive_modes(json.load(json_modes))

        with open(CONST.CONTINENTS) as json_continents:
            continents_cq = json.load(json_continents)

        pfxt = prefix_table(CONST.CTY_DATA, CONST.COUNTRIES)
        qm = query_manager(self.config.cfg)

        return {
            "band_frequencies": band_frequencies,
            "modes_frequencies": modes_frequencies,
            "continents_cq": continents_cq,
            "pfxt": pfxt,
            "qm": qm,
            "heatmap_cbp": ContinentsBandsProvider(self.logger, qm, continents_cq, band_frequencies),
            "bar_graph_spm": SpotsPerMounthProvider(self.logger, qm),
            "line_graph_st": SpotsTrend(self.logger, qm),
            "bubble_graph_hb": HourBand(self.logger, qm, band_frequencies),
            "geo_graph_wdsl": WorldDxSpotsLive(self.logger, qm, pfxt),
        }

    def _init_data_objects(self):
        """Initializes various data objects and managers: the new ones replace the old ones when all are ready."""
        self.logger.info("Initializing data objects...")
        new = self._build_data_objects()
        old_qm = self.qm
        old_providers = [getattr(self, n) for n in PROVIDERS if getattr(self, n) is not None]
        for name, value in new.items():
            setattr(self, name, value)
        for provider in old_providers:
            provider.stop()     # its timer would go on for ever, on a closed connection
        if old_qm is not None:
            try:
                old_qm.close()
                self.logger.info("Existing query_manager instance closed.")
            except Exception as e:
                self.logger.warning(f"Failed to gracefully close existing query_manager: {e}")
        self._status_at = None
        self.logger.info("Data objects initialized.")

    DB_STATUS_SECONDS = 10      # every visitor asks: the database is not asked more often than this

    def database_connected(self):
        """True if the database answers; the answer is kept for a few seconds."""
        with self._status_lock:
            now = time.monotonic()
            if self._status_at is None or now - self._status_at >= self.DB_STATUS_SECONDS:
                qm = self.qm
                self._status = bool(qm is not None and qm.ping())
                self._status_at = now
            return self._status

    def reload_in_background(self):
        """Initializes the data objects again in a thread, so that who asks does not wait.

        Meanwhile the site uses the previous objects, which are replaced when the new ones are ready; if the new ones
        cannot be built the previous ones stay and `reload_error` says why. A request made while it is running makes it
        run once more at the end, to use the latest configuration."""
        with self._reload_lock:
            if self.reloading:
                self._reload_again = True
                return
            self.reloading = True
            self.reload_error = None
        threading.Thread(target=self._reload_loop, name="reload-data-objects", daemon=True).start()

    def _reload_loop(self):
        while True:
            try:
                self._init_data_objects()
                self.reload_error = None
            except Exception as e:
                self.logger.error(f"Data objects not reloaded, the previous ones stay: {e}")
                self.reload_error = str(e)
            with self._reload_lock:
                if not self._reload_again:
                    self.reloading = False
                    return
                self._reload_again = False

    def spotquery(self, parameters):
        """Executes a spot query based on provided parameters."""
        try:
            if 'callsign' in parameters:
                self.logger.debug('Searching by callsign')
                query_string, params = query_build_callsign(self.logger, parameters['callsign'])
            else:
                self.logger.debug('Searching with other filters')
                query_string, params = query_build(self.logger, parameters, self.band_frequencies, self.modes_frequencies, self.continents_cq,
                                                  [e.get('callsign') for e in self.adxo_events or []])

            if not query_string:
                return []

            self.qm.qry(query_string, params)
            data = self.qm.get_data()
            row_headers = self.qm.get_headers()

            if not data:
                self.logger.warning("No data found for the query.")
                return []

            payload = []
            for result in data:
                main_result = dict(zip(row_headers, result))
                search_prefix = self.pfxt.find(main_result["dx"])
                main_result["country"] = search_prefix.get("country", "unknown country")
                main_result["iso"] = search_prefix.get("iso", "xx")
                main_result["mode"] = spot_mode(main_result.get("comm"), main_result["freq"], self.modes_frequencies)
                payload.append(main_result)
            return payload
        except Exception as e:
            self.logger.error(f"Error in spotquery: {e}")
            return []

    def get_dx_calls(self):
        """Retrieves a list of DX callsigns."""
        try:
            query_string = query_build_callsing_list()
            self.qm.qry(query_string)
            data = self.qm.get_data()
            row_headers = self.qm.get_headers()

            payload = [dict(zip(row_headers, result))["dx"] for result in data]
            self.logger.debug("Last DX Callsigns: %s", payload)
            return payload
        except Exception as e:
            self.logger.error(f"Error fetching DX calls: {e}")
            return []

    def get_adxo_events_data(self):
        """Fetches ADXO events."""
        self.adxo_events = get_adxo_events()
        self.logger.info("ADXO events fetched.")
        return self.adxo_events

    def increment_visitor_count(self, request_environ, remote_addr):
        """Increments visitor count based on IP."""
        # behind a proxy the address of the visitor is in a header; the first of a list is the visitor
        user_ip = (request_environ.get('HTTP_CF_CONNECTING_IP') or request_environ.get('HTTP_X_FORWARDED_FOR')
                   or request_environ.get('HTTP_X_REAL_IP') or remote_addr or '').split(',')[0].strip()
        self.visits[user_ip] = self.visits.get(user_ip, 0) + 1
