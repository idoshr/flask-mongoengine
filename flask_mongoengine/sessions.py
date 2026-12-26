import logging
import uuid
from datetime import datetime, timedelta, timezone

from flask.sessions import SessionInterface, SessionMixin
from werkzeug.datastructures import CallbackDict

logger = logging.getLogger("flask_mongoengine")

__all__ = ("MongoEngineSession", "MongoEngineSessionInterface")


class MongoEngineSession(CallbackDict, SessionMixin):
    def __init__(self, initial=None, sid=None):
        def on_update(self):
            self.modified = True

        CallbackDict.__init__(self, initial, on_update)
        self.sid = sid
        self.modified = False


class MongoEngineSessionInterface(SessionInterface):
    """SessionInterface for mongoengine"""

    def __init__(self, db, collection="session"):
        """
        The MongoSessionInterface

        :param db: The app's db eg: MongoEngine()
        :param collection: The session collection name defaults to "session"
        """

        logger.warning(
            "Session management by flask-mongoengine soon to be deprecated. "
            "We recommend to migrate to flask-session. "
            "For migration guide follow this instruction: "
            "https://flask-mongoengine-3.readthedocs.io/en/latest/session_interface.html"
        )

        if not isinstance(collection, str):
            raise ValueError("Collection argument should be string")

        class DBSession(db.Document):
            sid = db.StringField(primary_key=True)
            data = db.DictField()
            expiration = db.DateTimeField()
            meta = {
                "allow_inheritance": False,
                "collection": collection,
                "indexes": [
                    {
                        "fields": ["expiration"],
                        "expireAfterSeconds": 60 * 60 * 24 * 7 * 31,
                    }
                ],
            }

        self.cls = DBSession

    def get_expiration_time(self, app, session) -> timedelta:
        if session.permanent:
            return app.permanent_session_lifetime
        # Fallback to 1 day session ttl, if SESSION_TTL not set.
        return timedelta(**app.config.get("SESSION_TTL", {"days": 1}))

    def open_session(self, app, request):
        sid = request.cookies.get(app.config["SESSION_COOKIE_NAME"])
        if sid:
            stored_session = self.cls.objects(sid=sid).first()

            if stored_session:
                expiration = stored_session.expiration

                if not expiration.tzinfo:
                    expiration = expiration.replace(tzinfo=timezone.utc)

                if expiration > datetime.now(timezone.utc):
                    return MongoEngineSession(
                        initial=stored_session.data, sid=stored_session.sid
                    )

        return MongoEngineSession(sid=str(uuid.uuid4()))

    def _get_cookie_options(self, app) -> dict:
        """Cookie attributes based on Flask ``SESSION_COOKIE_*`` configuration."""
        options = {
            "domain": self.get_cookie_domain(app),
            "path": self.get_cookie_path(app),
            "secure": self.get_cookie_secure(app),
            "httponly": self.get_cookie_httponly(app),
            "samesite": self.get_cookie_samesite(app),
        }
        # Flask >= 3.1.0
        if hasattr(self, "get_cookie_partitioned") and self.get_cookie_partitioned(app):
            options["partitioned"] = True
        return options

    def save_session(self, app, session, response):
        cookie_options = self._get_cookie_options(app)

        # If the session is modified to be empty, remove stored data and the cookie.
        # If the session is empty, return without setting the cookie.
        if not session:
            if session.modified:
                # Without this, old cookie value is still valid until expiration.
                self.cls.objects(sid=session.sid).delete()
                # Not a `delete_cookie`, as it has less options in old Werkzeug.
                response.set_cookie(
                    app.config["SESSION_COOKIE_NAME"],
                    expires=0,
                    max_age=0,
                    **cookie_options,
                )
            return

        expiration = datetime.now(timezone.utc) + self.get_expiration_time(app, session)

        if session.modified:
            self.cls(sid=session.sid, data=session, expiration=expiration).save()

        response.set_cookie(
            app.config["SESSION_COOKIE_NAME"],
            session.sid,
            expires=expiration,
            **cookie_options,
        )
