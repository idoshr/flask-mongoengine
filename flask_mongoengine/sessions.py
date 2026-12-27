import functools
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
            self.accessed = True

        CallbackDict.__init__(self, initial, on_update)
        self.sid = sid
        #: Value of :attr:`sid` this session was loaded with, `None` for the new one.
        self.stored_sid = None
        self.modified = False
        self.accessed = False


def _mark_accessed(method):
    """Wrap dictionary method, that depends on session data, to notice its usage."""

    @functools.wraps(method)
    def wrapped(self, *args, **kwargs):
        self.accessed = True
        return method(self, *args, **kwargs)

    return wrapped


# Flask < 3.1.3 expects that session class tracks access to the data itself.
for _name in (
    "__contains__",
    "__eq__",
    "__getitem__",
    "__iter__",
    "__len__",
    "__ne__",
    "copy",
    "get",
    "items",
    "keys",
    "pop",
    "popitem",
    "setdefault",
    "values",
):
    setattr(MongoEngineSession, _name, _mark_accessed(getattr(CallbackDict, _name)))


def _to_plain_data(value):
    """
    Replace mongoengine containers with regular :class:`dict` and :class:`list`.

    Mongoengine ones notify their document about any change. Document is not available
    after session is loaded, so any change of nested data raises an exception.
    """
    if isinstance(value, dict):
        return {key: _to_plain_data(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_to_plain_data(item) for item in value]
    return value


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

            # Session without expiration was not saved by us, handled as expired.
            if stored_session and stored_session.expiration:
                expiration = stored_session.expiration

                if not expiration.tzinfo:
                    expiration = expiration.replace(tzinfo=timezone.utc)

                if expiration > datetime.now(timezone.utc):
                    session = MongoEngineSession(
                        initial=_to_plain_data(stored_session.data),
                        sid=stored_session.sid,
                    )
                    session.stored_sid = stored_session.sid
                    return session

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

    def _store_session(self, session, expiration: datetime) -> bool:
        """
        Save session data to the database.

        :returns: `False` if session was loaded from the database, but does not exist
            there anymore. For example, user logged out in another request.
        """
        document = self.cls(sid=session.sid, data=session, expiration=expiration)
        stored_sid = getattr(session, "stored_sid", None)
        if stored_sid is None or stored_sid != session.sid:
            document.save()
            return True

        # Not a `save`, as it creates the document again if it was deleted.
        document.validate()
        updated = self.cls.objects(sid=session.sid).update_one(
            set__data=document.data, set__expiration=document.expiration
        )
        # None: amount is unknown, as write concern is disabled.
        return updated is None or updated > 0

    def save_session(self, app, session, response):
        # Should be the first one, any usage of the session below will change it.
        if getattr(session, "accessed", True):
            # Shared cache should not return this response to other users.
            response.vary.add("Cookie")

        cookie_options = self._get_cookie_options(app)

        # If the session is modified to be empty, remove stored data and the cookie.
        # If the session is empty, return without setting the cookie.
        if not session:
            if session.modified:
                response.vary.add("Cookie")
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

        if session.modified and not self._store_session(session, expiration):
            return

        response.vary.add("Cookie")
        response.set_cookie(
            app.config["SESSION_COOKIE_NAME"],
            session.sid,
            expires=expiration,
            **cookie_options,
        )
