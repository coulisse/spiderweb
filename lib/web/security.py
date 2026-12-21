"""Security headers of every response."""
from flask import request, g

CDN = "cdnjs.cloudflare.com cdn.jsdelivr.net"
# Sign-in providers: the link of the account is a POST that the server answers with a redirect to the provider,
# and form-action applies to the redirect too. One entry for every provider.
OAUTH_FORM_HOSTS = ("https://accounts.google.com",      # Google
                    "https://login.microsoftonline.com")  # Microsoft
# pages whose charts need inline styles
# the pages with a form that holds a token: never kept in a cache
NO_STORE_ENDPOINTS = ('login', 'register', 'change_password', 'ping', 'status')   # ping and status: the answer of now
INLINE_STYLE_ENDPOINTS = ('plots', 'get_heatmap_data', 'get_dx_spots_per_month', 'get_dx_spots_trend',
                          'get_dx_hour_band', 'get_world_dx_spots_live')


def content_security_policy(nonce, inline_styles=False):
    script_nonce = f" 'nonce-{nonce}'" if nonce else ""     # an empty nonce would be a malformed value
    style = f"style-src 'self' {CDN}" + (" 'unsafe-inline'" if inline_styles else "")
    return ("default-src 'self';"
            f"script-src 'self' {CDN}{script_nonce};"
            f"{style};"
            "object-src 'none';base-uri 'self';"
            f"connect-src 'self' {CDN} sidc.be prop.kc2g.com www.hamqsl.com;"
            "font-src 'self' cdn.jsdelivr.net;"
            "frame-src 'self';frame-ancestors 'none';"
            f"form-action 'self' {' '.join(OAUTH_FORM_HOSTS)};"
            f"img-src 'self' data: cdnjs.cloudflare.com sidc.be prop.kc2g.com;"
            "manifest-src 'self';media-src 'self';worker-src 'self';"
            "report-uri /csp-reports;")


def register_security_headers(app):
    @app.after_request
    def add_security_headers(resp):
        if request.is_secure:  # browsers ignore it over http
            resp.headers["Strict-Transport-Security"] = "max-age=31536000"
        resp.headers["X-Frame-Options"] = "SAMEORIGIN"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        # a page can ask for more (the pages with a secret are no-store)
        if request.endpoint in NO_STORE_ENDPOINTS:
            resp.headers["Cache-Control"] = "no-store"
        resp.headers.setdefault("Cache-Control", "public, no-cache, must-revalidate, max-age=900")
        resp.headers["Pragma"] = "no-cache"
        resp.headers["ETag"] = app.config["VERSION"]
        resp.headers["Content-Security-Policy"] = content_security_policy(
            g.get("csp_nonce", ""), request.endpoint in INLINE_STYLE_ENDPOINTS)
        return resp
