"""JSON routes used by the pages."""
import flask
from flask import request

from lib.web.helpers import json_response, json_or_204, json_error, MAX_CALLSIGN_LENGTH, MAX_CONTINENT_LENGTH


def register_routes(app, ctx, csrf):
    @app.route("/spotlist", methods=["POST"])
    @csrf.exempt
    def spotlist():
        parameters = request.get_json(silent=True)
        if not isinstance(parameters, dict):
            return json_error("A JSON object is required", 400)
        ctx.logger.debug(parameters)
        if ctx.cfg is None:
            return flask.Response(status=500)
        return json_response(ctx.data_manager.spotquery(parameters))

    @app.route("/ping", methods=["GET"])
    def ping():
        """Is the site alive? No database, no configuration and no session are touched, so a monitor can ask often."""
        return json_response({"status": "ok"})

    @app.route("/status", methods=["GET"])
    def status():
        """Can the site read the spots? It is the database that the indicator of the menu bar shows."""
        return json_response({"database": "connected" if ctx.data_manager.database_connected() else "disconnected"})

    @app.route("/openapi.json", methods=["GET"])
    def openapi_json():
        return json_response(ctx.openapi_spec())

    @app.route("/callsign", methods=["GET"])
    def find_callsign_api():
        callsign = request.args.get("c", "")
        if not callsign.strip() or len(callsign) > MAX_CALLSIGN_LENGTH:
            return json_error("Parameter c is not a valid callsign", 400)
        response = ctx.data_manager.pfxt.find(callsign)
        if response is None:
            response = flask.Response(status=204)
        return response

    @app.route("/plot_get_heatmap_data", methods=["POST"])
    @csrf.exempt
    def get_heatmap_data():
        parameters = request.get_json(silent=True)
        continent = parameters.get("continent") if isinstance(parameters, dict) else None
        if not isinstance(continent, str) or not 0 < len(continent) <= MAX_CONTINENT_LENGTH:
            return json_error("A continent is required", 400)
        data = ctx.data_manager.heatmap_cbp.get_data(continent)
        if data is None:
            return json_error("Unknown continent", 400)
        return json_or_204(data)

    @app.route("/plot_get_dx_spots_per_month", methods=["POST"])
    @csrf.exempt
    def get_dx_spots_per_month():
        return json_or_204(ctx.data_manager.bar_graph_spm.get_data())

    @app.route("/plot_get_dx_spots_trend", methods=["POST"])
    @csrf.exempt
    def get_dx_spots_trend():
        return json_or_204(ctx.data_manager.line_graph_st.get_data())

    @app.route("/plot_get_hour_band", methods=["POST"])
    @csrf.exempt
    def get_dx_hour_band():
        return json_or_204(ctx.data_manager.bubble_graph_hb.get_data())

    @app.route("/plot_get_world_dx_spots_live", methods=["POST"])
    @csrf.exempt
    def get_world_dx_spots_live():
        return json_or_204(ctx.data_manager.geo_graph_wdsl.get_data())

    @app.route("/csp-reports", methods=['POST'])
    @csrf.exempt
    def csp_reports():
        report_data = request.get_data(as_text=True)
        ctx.logger.warning("CSP Report: %s", report_data)
        return flask.Response(status=204)
