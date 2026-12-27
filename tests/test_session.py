from datetime import datetime, timedelta, timezone

import pytest
from flask import session
from pytest_mock import MockerFixture

from flask_mongoengine import MongoEngineSessionInterface


@pytest.fixture(autouse=True)
def setup_endpoints(app, db):
    app.session_interface = MongoEngineSessionInterface(db)

    @app.route("/")
    def index():
        session["a"] = "hello session"
        return session["a"]

    @app.route("/check-session")
    def check_session():
        return f'session: {session["a"]}'


@pytest.fixture
def permanent_session_app(app):
    @app.before_request
    def make_session_permanent():
        session.permanent = True

    return app


def test__save_session__called_on_session_set(app, mocker: MockerFixture):
    save_spy = mocker.spy(MongoEngineSessionInterface, "save_session")
    expiration_spy = mocker.spy(MongoEngineSessionInterface, "get_expiration_time")
    client = app.test_client()

    response = client.get("/")
    call_args, _ = expiration_spy.call_args_list[0]

    assert response.status_code == 200
    assert response.data.decode("utf-8") == "hello session"
    assert app.session_interface.cls.objects.count() == 1
    save_spy.assert_called_once()
    assert call_args[2].permanent is False  # session object


def test__save_session__called_on_session_set__should_respect_permanent_session_setting(
    permanent_session_app, mocker: MockerFixture
):
    expiration_spy = mocker.spy(MongoEngineSessionInterface, "get_expiration_time")
    client = permanent_session_app.test_client()
    client.get("/")

    call_args, _ = expiration_spy.call_args_list[0]
    assert call_args[2].permanent is True  # session object


def test__open_session_called_on_session_get(app, mocker: MockerFixture):
    client = app.test_client()
    open_spy = mocker.spy(MongoEngineSessionInterface, "open_session")
    client.get("/")
    open_spy.assert_called_once()  # On init call with no session

    response = client.get("/check-session")

    assert response.status_code == 200
    assert response.data.decode("utf-8") == "session: hello session"
    assert open_spy.call_count == 2  # On init + get with sid


@pytest.mark.parametrize("unsupported_value", (1, None, True, False, [], {}))
def test_session_interface__should_raise_value_error_if_collection_name_not_string(
    db, unsupported_value
):
    with pytest.raises(ValueError) as error:
        MongoEngineSessionInterface(db, collection=unsupported_value)

    assert str(error.value) == "Collection argument should be string"


@pytest.fixture
def logout_app(app):
    @app.route("/logout")
    def logout():
        session.clear()
        return "bye"

    @app.route("/user")
    def user():
        return session.get("a", "anonymous")

    return app


def test__save_session__respects_flask_cookie_settings(app):
    app.config.update(
        SESSION_COOKIE_SECURE=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_PATH="/some-path",
    )
    cookie = app.test_client().get("/").headers["Set-Cookie"]

    assert "Secure" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie
    assert "Path=/some-path" in cookie


def test__save_session__cookie_and_data_removed_on_session_clear(logout_app):
    app = logout_app
    client = app.test_client()
    client.get("/")
    assert app.session_interface.cls.objects.count() == 1

    response = client.get("/logout")

    assert app.session_interface.cls.objects.count() == 0
    assert "Max-Age=0" in response.headers["Set-Cookie"]


def test__open_session__cookie_not_accepted_after_session_clear(logout_app):
    """Stolen or saved cookie should not work, after user logged out."""
    cookie = logout_app.test_client().get("/").headers["Set-Cookie"].split(";")[0]
    client = logout_app.test_client(use_cookies=False)
    headers = {"Cookie": cookie}
    assert client.get("/user", headers=headers).data == b"hello session"

    client.get("/logout", headers=headers)

    assert client.get("/user", headers=headers).data == b"anonymous"


def test__open_session__expired_session_not_accepted(logout_app):
    client = logout_app.test_client()
    client.get("/")
    assert client.get("/user").data == b"hello session"

    logout_app.session_interface.cls.objects.update(
        expiration=datetime.now(timezone.utc) - timedelta(seconds=1)
    )

    assert client.get("/user").data == b"anonymous"


def test__save_session__logged_out_session_is_not_restored(logout_app):
    """User logged out, while another request with the same cookie was running."""
    headers = {}

    @logout_app.route("/slow")
    def slow():
        assert session["a"] == "hello session"
        logout_app.test_client(use_cookies=False).get("/logout", headers=headers)
        session["seen"] = True
        return "done"

    cookie = logout_app.test_client().get("/").headers["Set-Cookie"].split(";")[0]
    headers["Cookie"] = cookie
    response = logout_app.test_client(use_cookies=False).get("/slow", headers=headers)

    assert response.data == b"done"
    assert "Set-Cookie" not in response.headers
    assert logout_app.session_interface.cls.objects.count() == 0
    response = logout_app.test_client(use_cookies=False).get("/user", headers=headers)
    assert response.data == b"anonymous"


def test__save_session__stored_session_is_updated(logout_app):
    @logout_app.route("/update")
    def update():
        session["nested"] = {"list": [1, {"key": "value"}]}
        return "done"

    @logout_app.route("/nested")
    def nested():
        return f"{session['a']}, {session['nested']['list'][1]['key']}"

    client = logout_app.test_client()
    client.get("/")
    sessions = logout_app.session_interface.cls.objects
    sessions.update(expiration=datetime.now(timezone.utc) + timedelta(minutes=1))
    old_expiration = sessions.first().expiration

    assert "Set-Cookie" in client.get("/update").headers

    assert client.get("/nested").data == b"hello session, value"
    assert sessions.count() == 1
    assert sessions.first().expiration > old_expiration


def test__save_session__session_id_can_be_changed(logout_app):
    """Usual protection from session fixation on login."""

    @logout_app.route("/login")
    def login():
        session.sid = "new-session-id"
        session["a"] = "new session"
        return "done"

    client = logout_app.test_client()
    client.get("/")

    assert "session=new-session-id" in client.get("/login").headers["Set-Cookie"]
    assert client.get("/user").data == b"new session"


class TestVaryCookie:
    """Shared cache should not return response with session data to other users."""

    @pytest.fixture
    def client(self, logout_app):
        @logout_app.route("/public")
        def public():
            return "same for everyone"

        @logout_app.route("/is-logged-in")
        def is_logged_in():
            return str("a" in session)

        @logout_app.route("/is-empty")
        def is_empty():
            return str(not session)

        return logout_app.test_client()

    @pytest.mark.parametrize("url", ["/", "/user", "/is-logged-in", "/is-empty"])
    def test__added__if_session_used(self, client, url):
        assert client.get(url).headers["Vary"] == "Cookie"

    def test__added__if_cookie_set_or_removed(self, client):
        client.get("/")
        response = client.get("/public")
        assert "Set-Cookie" in response.headers
        assert response.headers["Vary"] == "Cookie"
        response = client.get("/logout")
        assert "Set-Cookie" in response.headers
        assert response.headers["Vary"] == "Cookie"

    def test__not_added__if_session_not_used(self, client):
        response = client.get("/public")
        assert "Set-Cookie" not in response.headers
        assert "Vary" not in response.headers
