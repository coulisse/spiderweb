# ***********************************************************************************
# Module that contain classess for providing data to plotting front-end page
# ***********************************************************************************
__author__ = "IU1BOW - Corrado"
import threading
import time
#from lib.qry import query_manager
import pandas as pd


# -----------------------------------------------------------------------------------
# Pieces of SQL built from the band and continent tables (json files of the server).
# Only placeholders are written in the SQL: every value is a bound parameter.
# -----------------------------------------------------------------------------------
def case_by_band(bands, values):
    """CASE expression on the frequency, one WHEN for each band: returns (sql, params).

    values: what the CASE gives for each band, in the same order of the bands.
    A band with a frequency that is not a number is an error of the json file."""
    params = []
    for band, value in zip(bands, values):
        params += [float(band["min"]), float(band["max"]), value]
    return "CASE" + " WHEN freq BETWEEN ? AND ? THEN ?" * len(bands), params


def case_by_cq(column, continents):
    """CASE expression on a column with the CQ zone, one WHEN for each continent: returns (sql, params).

    column is written in the code, never a value of the user. The zones of a continent
    come as "1,2,3" in the json file: each one must be a whole number."""
    sql = "CASE"
    params = []
    for continent in continents:
        zones = [int(zone) for zone in str(continent["cq"]).split(",")]
        sql += " WHEN " + column + " IN (" + ",".join("?" * len(zones)) + ") THEN ?"
        params += zones + [continent["id"]]
    return sql, params

# -----------------------------------------------------------------------------------
# Base class (as template for other classes)
# -----------------------------------------------------------------------------------
class BaseDataProvider:
    """Keeps in memory the data of a chart and refreshes them periodically.

    A subclass sets RESPONSE_KEY and REFRESH_SECONDS and implements _build(), which queries the
    database and returns the data. A failed refresh keeps the previous data and is retried at the
    next period (before, one error stopped the refresh for ever).
    """

    REFRESH_SECONDS = 15 * 60
    RETRY_SECONDS = 60      # after a failed refresh (database not reachable yet) do not wait for the whole period
    RESPONSE_KEY = "data"

    # constructor: you have to pass logger, continent list and bands (for frequencies)
    # this method call the first refresh
    def __init__(self, logger, qm, continents, bands):
        self.logger = logger
        self.logger.info("Class: %s init start", self.__class__.__name__)
        self.qm = qm
        self.continents = continents
        self.bands = bands
        self.glb_data = {}
        self.glb_last_refresh = None
        self._timer = None
        self._stopped = False
        self.refresh()
        self.logger.info("Class: %s init end", self.__class__.__name__)

    def _build(self):
        raise NotImplementedError

    def _query_ok(self):
        """Raises if the last query did not run, so that the refresh keeps the data and is retried soon."""
        if getattr(self.qm, "failed", False) is True:
            raise RuntimeError("the database query failed")

    def stop(self):
        """Stops the periodic refresh (the provider has been replaced by a new one)."""
        self._stopped = True
        if self._timer is not None:
            self._timer.cancel()

    # refresh is used to refetch data from db and store in memory
    def refresh(self):
        if self._stopped:
            return
        self.logger.info("Class: %s refresh data", self.__class__.__name__)
        delay = self.REFRESH_SECONDS
        try:
            self.glb_data = self._build()
            self.glb_last_refresh = time.time()
        except Exception:
            self.logger.exception("Class: %s refresh failed, keeping the previous data", self.__class__.__name__)
            delay = min(self.RETRY_SECONDS, self.REFRESH_SECONDS)
        finally:
            if not self._stopped:
                self._timer = threading.Timer(delay, self.refresh)
                self._timer.daemon = True  # does not keep the process alive
                self._timer.start()

    # return data to the caller
    def get_data(self):
        return {"last_refresh": self.glb_last_refresh, self.RESPONSE_KEY: self.glb_data}


# -----------------------------------------------------------------------------------
# Class for managing data for Continent/Band chart
# -----------------------------------------------------------------------------------
class ContinentsBandsProvider(BaseDataProvider):
    def __init__(self, logger, qm, continents, bands):
        # Calling constructor of base class
        super().__init__(logger, qm, continents, bands)

    def __load_data(self, band_frequencies, continents_cq):

        self.logger.info("Start")
        self.logger.info("doing query...")

        self.logger.debug(band_frequencies)
        bands = band_frequencies["bands"]
        bands_sql, bands_params = case_by_band(bands, [band["id"] for band in bands])
        spottercq_sql, spottercq_params = case_by_cq("spottercq", continents_cq["continents"])
        spotcq_sql, spotcq_params = case_by_cq("spotcq", continents_cq["continents"])

        # the SQL has only placeholders: the values are in params
        qry_string = (  # nosec B608
            "SELECT " + spottercq_sql + " ELSE spottercq END, "
            + spotcq_sql + " ELSE spotcq END, "
            + bands_sql + " END, count(0) number "
            "FROM spot "
            "WHERE rowid > (SELECT max(rowid) max_rowid FROM spot) - 5000 "
            "AND time > UNIX_TIMESTAMP()-3600 "
            "GROUP BY 1, 2, 3;"
        )
        params = spottercq_params + spotcq_params + bands_params

        self.logger.debug("%s %s", qry_string, params)
        self.qm.qry(qry_string, params)
        self._query_ok()
        data = self.qm.get_data()
        if len(data) == 0:
            self.logger.warning("no data found")

        self.logger.info("query done")
        self.logger.debug(data)

        return data

    # function for search continent in the global data returned by query and making a cartesian product
    # in order to prepare data for heatmap
    def __normalize_continent(self, data_list, continent, continents_list, band_list):
        data_filtered = []
        for i, item_data in enumerate(data_list):
            if item_data[0] == continent and item_data[3] is not None:
                element = []
                element.append(item_data[1])
                element.append(item_data[2])
                element.append(item_data[3])
                data_filtered.append(element)

        cartesian_product = []

        for j, item_continent in enumerate(continents_list):
            for k, item_band in enumerate(band_list):
                found = 0
                for lis, item_filtered in enumerate(data_filtered):
                    if (
                        item_filtered[0] == item_continent["id"]
                        and item_filtered[1] == item_band["id"]
                    ):
                        # cartesian_product.append(item_filtered)
                        element = []
                        element.append(j)
                        element.append(k)
                        element.append(item_filtered[2])
                        cartesian_product.append(element)
                        found = 1
                if found == 0:
                    element = []
                    element.append(j)
                    element.append(k)
                    element.append(0)
                    cartesian_product.append(element)

        self.logger.debug("cartesian product for continent: " + continent)
        self.logger.debug(cartesian_product)
        return cartesian_product

    RESPONSE_KEY = "band activity"

    def _build(self):
        lcl_data = {}
        qry_data = self.__load_data(self.bands, self.continents)
        for item in self.continents["continents"]:
            continent = item["id"]
            lcl_data[continent] = self.__normalize_continent(
                qry_data, continent, self.continents["continents"], self.bands["bands"]
            )
        return lcl_data

    def get_data(self, continent_filter):
        """Data of a continent; None if it is not one of the configured continents."""
        if continent_filter not in self.glb_data:
            return None
        return {"last_refresh": self.glb_last_refresh, self.RESPONSE_KEY: self.glb_data[continent_filter]}


# -----------------------------------------------------------------------------------
# Class for managing data for Spots per months chart
# -----------------------------------------------------------------------------------
class SpotsPerMounthProvider(BaseDataProvider):
    def __init__(self, logger, qm):
        # Calling constructor of base class
        super().__init__(logger, qm, [], [])

    def __load_data(self):

        self.logger.info("Start")
        self.logger.info("doing query...")

        # construct final query string
        qry_string = """
		select month(s1.ym) as referring_month, 
			cast(sum(
				case 
					when YEAR(s1.ym)=YEAR(now()) 
					then s1.total 
					else 0
				end
				) as int) as current_year,
			cast(sum(
				case 
					when YEAR(s1.ym)=YEAR(now())-1 
					then s1.total 
					else 0
				end
				) as int) as one_year_ago,
			cast(sum(
				case 
					when YEAR(s1.ym)=YEAR(now())-2 
					then s1.total 
					else 0
				end
				) as int) as two_year_ago		
			from (
				/* extract number of qso per year */
				select 
					CAST(
						CONCAT(
							YEAR(FROM_UNIXTIME(time)),		
							'-',
							right(concat('0',MONTH(FROM_UNIXTIME(time))),2),   
							'-',
							'01'
							)
						AS DATE) as ym,
						count(0) as total
					from spot 
						WHERE FROM_UNIXTIME(time) > DATE_SUB(now(), INTERVAL 36 MONTH)
						GROUP by 1
						/*union used to initialize all months */
						union select '1976-01-01', 0        
						union select '1976-02-01', 0         
						union select '1976-03-01', 0       
						union select '1976-04-01', 0
						union select '1976-05-01', 0
						union select '1976-06-01', 0
						union select '1976-07-01', 0
						union select '1976-08-01', 0
						union select '1976-09-01', 0
						union select '1976-10-01', 0
						union select '1976-11-01', 0
						union select '2019-12-01', 0          
			) as s1
			group by referring_month
		;
			"""
        self.logger.debug(qry_string)
        self.qm.qry(qry_string)
        self._query_ok()
        data = self.qm.get_data()
        if len(data) == 0:
            self.logger.warning("no data found")

        self.logger.info("query done")
        self.logger.debug(data)

        return data

    RESPONSE_KEY = "spots_per_month"
    REFRESH_SECONDS = 60 * 60 * 24

    def _build(self):
        lcl_data = {}
        for item in self.__load_data():
            lcl_data[item[0]] = {"year_0": item[1], "year_1": item[2], "year_2": item[3]}
        self.logger.debug(lcl_data)
        return lcl_data


# -----------------------------------------------------------------------------------
# Class for managing data for Spots trend chart
# -----------------------------------------------------------------------------------
class SpotsTrend(BaseDataProvider):
    def __init__(self, logger, qm):
        # Calling constructor of base class
        super().__init__(logger, qm, [], [])

    def __load_data(self):

        self.logger.info("Start")
        self.logger.info("doing query...")

        # construct final query string
        qry_string = """
		select     
			FROM_UNIXTIME(time,'%Y-%m-%d') as day,                 
			count(0) as total         
			from spot                 
			WHERE FROM_UNIXTIME(time) > DATE_SUB(now(), INTERVAL 60 MONTH)                 
			GROUP by 1
		;
		"""
        self.logger.debug(qry_string)
        self.qm.qry_pd(qry_string)
        self._query_ok()
        df = self.qm.get_data()

        self.logger.info("query done")
        self.logger.debug(df)

        if len(df) == 0:
            self.logger.warning("no data found")
        else:
            # normalize data eliminating peaks
            df["day"] = pd.to_datetime(df["day"])
            df = df.set_index("day")
            df = df.resample("D").ffill()
            df = df.rolling("30D").mean()
            df["total"] = df["total"].round(0)

        return df

    RESPONSE_KEY = "spots_trend"
    REFRESH_SECONDS = 60 * 60 * 24

    def _build(self):
        lcl_data = {}
        # iterate panda dataframe
        for index, row in self.__load_data().iterrows():
            lcl_data[str(index.date())] = row["total"]
        self.logger.debug(lcl_data)
        return lcl_data


# -----------------------------------------------------------------------------------
# Class for managing data for Hour/Band chart
# -----------------------------------------------------------------------------------
class HourBand(BaseDataProvider):
    def __init__(self, logger, qm, bands):
        # Calling constructor of base class
        super().__init__(logger, qm, [], bands)

    def __load_data(self):

        self.logger.info("Start")
        self.logger.info("doing query...")

        self.logger.debug(self.bands)
        bands = self.bands["bands"]
        bands_sql, bands_params = case_by_band(bands, [band["id"] for band in bands])
        weight_sql, weight_params = case_by_band(bands, [str(band["min"]) for band in bands])

        # the SQL has only placeholders: the values are in params
        qry_string = (  # nosec B608
            "SELECT s1.band, s1.hour, s1.total FROM ("
            "SELECT cast(concat(HOUR (FROM_UNIXTIME(time))) AS unsigned) AS hour, "
            + bands_sql + ' ELSE "other" END AS band, '
            "cast(" + weight_sql + " ELSE 0 END AS unsigned) AS band_weight, "
            "count(0) AS total "
            "FROM spot "
            "WHERE FROM_UNIXTIME(time) > DATE_SUB(now(), INTERVAL 1 MONTH) "
            "AND rowid > (SELECT max(rowid)-500000 FROM spot) "
            "GROUP BY 1, 2"
            ") AS s1 "
            "ORDER BY s1.band, s1.hour;"
        )
        params = bands_params + weight_params

        self.logger.debug("%s %s", qry_string, params)
        self.qm.qry(qry_string, params)
        self._query_ok()
        data = self.qm.get_data()
        if len(data) == 0:
            self.logger.warning("no data found")

        self.logger.info("query done")
        self.logger.debug(data)

        return data

    RESPONSE_KEY = "hour_band"
    REFRESH_SECONDS = 60 * 60 * 24

    def _build(self):
        lcl_data = {}
        for i, j, k in self.__load_data():
            lcl_data.setdefault(i, {})[j] = k
        self.logger.debug(lcl_data)
        return lcl_data


# -----------------------------------------------------------------------------------
# Class for managing data for World DX SPOTS current activity
# -----------------------------------------------------------------------------------
class WorldDxSpotsLive(BaseDataProvider):

    def __init__(self, logger, qm, pfxt):
        # Calling constructor of base class
        self.glb_pfxt = pfxt
        super().__init__(logger, qm, [], [])

    def __load_data(self):
        self.logger.info("Start")
        self.logger.info("doing query...")

        # construct final query string
        qry_string = """
			select spotcall as dx
			from  spot    
			WHERE FROM_UNIXTIME(time) > DATE_SUB(now(), INTERVAL 1 HOUR)
			and rowid > (select max(rowid)-10000 from spot) 
			group by 1;
		"""

        self.logger.debug(qry_string)
        self.qm.qry(qry_string)
        self._query_ok()
        data = self.qm.get_data()
        row_headers = self.qm.get_headers()
        if len(data) == 0:
            self.logger.warning("no data found")

        self.logger.info("query done")
        self.logger.debug(data)

        # define country table for search info on callsigns
        df = pd.DataFrame(columns=["row_id", "dx", "lat", "lon"])
        dx = []
        lat = []
        lon = []
        row_id = []
        idx = 0

        for result in data:
            main_result = dict(zip(row_headers, result))
            # find the country in prefix table
            search_prefix = self.glb_pfxt.find(main_result["dx"])
            if search_prefix["country"] != "unknown country":
                # merge recordset and contry prefix
                dx.append(main_result["dx"])
                lon.append(float(search_prefix["lat"]))
                lat.append(-float(search_prefix["lon"]))
                idx += 1
                row_id.append(idx)

        df["dx"] = dx
        df["lat"] = lat
        df["lon"] = lon
        df["row_id"] = row_id
        df_grp = df.groupby(["lat", "lon"])["row_id"].count().reset_index(name="count")

        if df is None == 0:
            self.logger.warning("no data found")

        return df_grp

    RESPONSE_KEY = "world_dx_spots_live"
    REFRESH_SECONDS = 5 * 60

    def _build(self):
        qry_data = self.__load_data()
        self.logger.debug(qry_data)
        lcl_data = [dict(lat=row["lat"], lon=row["lon"], count=row["count"]) for _, row in qry_data.iterrows()]
        self.logger.debug(lcl_data)
        return lcl_data
