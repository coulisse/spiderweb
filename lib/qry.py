# *****************************************************************************************
# module used to make query to mariadb
# *****************************************************************************************
import logging

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

logger = logging.getLogger(__name__)


class query_manager:
    """Runs the queries on MariaDB. SQLAlchemy is used only for the connection and its pool (issue #82):
    the queries stay in plain SQL, with "?" as placeholder for the bound parameters."""

    def __init__(self, cfg):
        self.__data = dict()
        self.__row_headers = dict()
        self.__engine = None
        self.failed = False   # True when the last query did not run: the providers of the charts retry soon

        try:
            self.__engine = create_engine(
                URL.create(
                    "mariadb+mariadbconnector",
                    username=cfg["mysql"]["user"],
                    password=cfg["mysql"]["passwd"],
                    host=cfg["mysql"]["host"],
                    database=cfg["mysql"]["db"],
                ),
                pool_size=5,
                pool_pre_ping=True,   # a connection closed by the server is replaced
                pool_recycle=1800,
            )
            logger.info("DB engine created (SQLAlchemy, mariadb connector).")
        except Exception as e:
            logger.error(f"Error creating the DB engine: {e}")
            self.__engine = None

    # used to close the connection pool
    def close(self):
        if self.__engine is not None:
            try:
                self.__engine.dispose()
                logger.info("DB engine closed.")
            except Exception as e:
                logger.warning(f"Error closing the DB engine: {e}")
            finally:
                self.__engine = None

    # normal query
    def qry(self, qs, params=()):
        self.__data = dict()
        self.__row_headers = dict()
        self.failed = False
        if self.__engine is None:
            self.failed = True
            logger.error("No DB engine available! Cannot execute query.")
            self.__data = []
            self.__row_headers = []
            return
        try:
            with self.__engine.connect() as cnx:
                result = cnx.exec_driver_sql(qs, tuple(params))
                self.__data = [tuple(row) for row in result.fetchall()]
                self.__row_headers = list(result.keys())
        except Exception as e2:
            self.failed = True
            logger.error(e2)

    def ping(self):
        """True if the database answers. It does not touch the data of the last query."""
        if self.__engine is None:
            return False
        try:
            with self.__engine.connect() as cnx:
                cnx.exec_driver_sql("SELECT 1")
            return True
        except Exception as e:
            logger.warning(f"Database not reachable: {e}")
            return False

    def get_data(self):
        return self.__data

    def get_headers(self):
        return self.__row_headers

    # query with pandas
    def qry_pd(self, qs):
        self.__data = pd.DataFrame()
        self.__row_headers = dict()
        self.failed = False
        if self.__engine is None:
            self.failed = True
            logger.error("No DB engine available! Cannot execute query_pd.")
            self.__row_headers = []
            return
        try:
            self.__data = pd.read_sql(qs, con=self.__engine)
        except Exception as e2:
            self.failed = True
            logger.error(e2)
