"""The pages of the site, the static files served from the root and the sitemap."""
import datetime

import flask
import requests
import xmltodict
from flask import request, flash, url_for

from lib.web.openapi import operations

import lib.constants as CONST

# pages that must not be in the sitemap
SITEMAP_EXCLUDE = ('/sitemap.xml', '/admin', '/service-worker.js', '/change_password', '/login', '/logout',
                   '/register', '/callsign', '/offline.html', '/world.json', '/callsign.html', '/ping', '/status')


def register_routes(app, ctx):

    @app.route("/", methods=["GET"])
    @app.route("/index.html", methods=["GET"])
    def spots():
        # with declared proxies remote_addr is already the visitor: the headers are not trusted
        ctx.data_manager.increment_visitor_count({} if ctx.behind_proxy else request.environ, request.remote_addr)
        if ctx.cfg is None:
            flash("Configuration not loaded. Please check server logs.", "danger")
        return ctx.render_page(
            "index.html", "the home page",
            timer_interval=ctx.cfg["timer"]["interval"] if ctx.cfg else 0,
            websdr_url=CONST.websdr_url(ctx.cfg or {}),
            adxo_events=ctx.data_manager.adxo_events,
            continents=ctx.data_manager.continents_cq,
            bands=ctx.data_manager.band_frequencies,
            dx_calls=ctx.data_manager.get_dx_calls(),
        )

    @app.route("/service-worker.js", methods=["GET"])
    def sw():
        return app.send_static_file("pwa/service-worker.js")

    @app.route("/offline.html")
    def root():
        return ctx.render_page("offline.html", "the offline page")

    @app.route("/world.json")
    def world_data():
        return app.send_static_file("data/world.json")

    @app.route("/plots.html")
    def plots():
        who = ctx.background_tasks.whoj
        return ctx.render_page(
            "plots.html", "plots",
            who=who.get("data", []),
            last_updated=who.get("last_updated", "No data"),
            dxspider_version=who.get("version", "Unknown"),
            continents=ctx.data_manager.continents_cq,
            bands=ctx.data_manager.band_frequencies,
        )

    @app.route("/propagation.html")
    def propagation():
        solar_data = {}
        url = CONST.SOLAR_DATA_URL
        try:
            ctx.logger.debug(f"Connecting to: {url}")
            req = requests.get(url, timeout=10)
            solar_data = xmltodict.parse(req.content)
            ctx.logger.debug(solar_data)
        except Exception as e:
            ctx.logger.error(f"Error fetching solar data: {e}")
        return ctx.render_page("propagation.html", "propagation", solar_data=solar_data)

    @app.route("/bandplan.html", methods=["GET"])
    def bandplan():
        return ctx.render_page("bandplan.html", "bandplan", bandplan_svg=CONST.BANDPLAN)

    @app.route("/cookies.html", methods=["GET"])
    def cookies():
        return ctx.render_page("cookies.html", "cookies")

    @app.route("/privacy.html", methods=["GET"])
    def privacy():
        return ctx.render_page("privacy.html", "privacy")

    @app.route("/callsign.html", methods=["GET"])
    def callsign_page():
        return ctx.render_page(
            "callsign.html", "the callsign page",
            timer_interval=ctx.cfg["timer"]["interval"] if ctx.cfg else 0,
            callsign=request.args.get("c"),
            websdr_url=CONST.websdr_url(ctx.cfg or {}),
            adxo_events=ctx.data_manager.adxo_events,
            continents=ctx.data_manager.continents_cq,
            bands=ctx.data_manager.band_frequencies,
        )

    @app.route("/api.html", methods=["GET"])
    def api_page():
        spec = ctx.openapi_spec()
        return ctx.render_page("api.html", "the API page", operations=operations(spec),
                               info=spec["info"], server_url=spec["servers"][0]["url"])

    @app.route('/sitemap.xml')
    def sitemap():
        pages = set()
        for rule in app.url_map.iter_rules():
            if "GET" in rule.methods and not rule.arguments:
                pages.add(url_for(rule.endpoint, _external=True))
        pages = {page for page in pages if not any(page.endswith(exclude) for exclude in SITEMAP_EXCLUDE)}

        today = datetime.datetime.now().date()
        xml_content = '<?xml version="1.0" encoding="UTF-8"?>\n'
        xml_content += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        for page in sorted(pages):
            priority = 1.0 if page.endswith('/index.html') or page.endswith('/') else 0.8
            xml_content += (f'    <url>\n        <loc>{page}</loc>\n        <lastmod>{today}</lastmod>\n'
                            f'        <changefreq>monthly</changefreq>\n        <priority>{priority}</priority>\n    </url>\n')
        xml_content += '</urlset>'
        return flask.Response(xml_content, mimetype='application/xml')
