from flask import request
from flask.sessions import SecureCookieSessionInterface


class SessionInterface(SecureCookieSessionInterface):
    """Session cookie marked "Secure" only when the request arrived over https.

    A fixed Secure flag would make the login impossible over plain http, which must stay possible.
    Behind a proxy that terminates https the application sees http: the cookie then is not Secure.
    """

    def get_cookie_secure(self, app):
        return request.is_secure
