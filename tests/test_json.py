"""Extension of app JSON capabilities."""

import functools
import json
import subprocess
import sys

import flask
import mongoengine
import pytest
import werkzeug.utils
from bson import DBRef, Decimal128

from flask_mongoengine import MongoEngine
from flask_mongoengine.json import use_json_provider


@pytest.fixture()
def extended_db(app):
    """Provider config fixture."""
    if use_json_provider():
        app.json_provider_class = DummyProvider
    else:
        app.json_encoder = DummyEncoder
    app.config["MONGODB_SETTINGS"] = [
        {
            "db": "flask_mongoengine_test_db",
            "host": "localhost",
            "port": 27017,
            "alias": "default",
            "uuidRepresentation": "standard",
        }
    ]
    test_db = MongoEngine(app)
    db_name = (
        test_db.connection["default"].get_database("flask_mongoengine_test_db").name
    )

    if not db_name.endswith("_test_db"):
        raise RuntimeError(
            f"DATABASE_URL must point to testing db, not to master db ({db_name})"
        )

    # Clear database before tests, for cases when some test failed before.
    test_db.connection["default"].drop_database(db_name)

    yield test_db

    # Clear database after tests, for graceful exit.
    test_db.connection["default"].drop_database(db_name)


class DummyEncoder(flask.json._json.JSONEncoder):
    """
    An example encoder which a user may create and override
    the apps json_encoder with.
    This class is a NO-OP, but used to test proper inheritance.
    """


if use_json_provider():

    class DummyProvider(flask.json.provider.DefaultJSONProvider):
        """Dummy Provider, to test correct MRO in new flask versions."""

else:
    DummyProvider = None


@pytest.mark.skipif(condition=use_json_provider(), reason="New flask use other test")
@pytest.mark.usefixtures("extended_db")
def test_inheritance_old_flask(app):
    assert issubclass(app.json_encoder, DummyEncoder)
    json_encoder_name = app.json_encoder.__name__

    assert json_encoder_name == "MongoEngineJSONEncoder"


@pytest.mark.skipif(
    condition=not use_json_provider(), reason="Old flask use other test"
)
@pytest.mark.usefixtures("extended_db")
def test_inheritance(app):
    assert issubclass(app.json_provider_class, DummyProvider)
    json_provider_class = app.json_provider_class.__name__

    assert json_provider_class == "MongoEngineJSONProvider"
    assert isinstance(app.json, DummyProvider)


def test_json_module__does_not_depend_on_flask_version_attribute():
    """`flask.__version__` is deprecated and will be removed in Flask 3.2."""
    code = (
        "import flask\n"
        "vars(flask).pop('__version__', None)\n"
        "vars(flask).pop('__getattr__', None)\n"
        "assert not hasattr(flask, '__version__')\n"
        "import flask_mongoengine\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


@pytest.mark.parametrize("message", ["ORM module", "JSONEncoder", "Passing"])
def test_package_import__does_not_raise_own_deprecation_warnings(message):
    """Projects with warnings converted to errors should be able to import us."""
    if message == "JSONEncoder" and not use_json_provider():
        pytest.skip("Expected with old Flask version")
    subprocess.run(
        [
            sys.executable,
            f"-Werror:{message}:DeprecationWarning",
            "-c",
            "import flask_mongoengine",
        ],
        check=True,
    )


@pytest.mark.skipif(not use_json_provider(), reason="Requires Flask 2.2 or newer")
class TestUserProviderIsKept:
    """Any way to configure JSON, supported by Flask, should work with extension."""

    @pytest.fixture
    def init(self, app):
        app.config["MONGODB_SETTINGS"] = {"db": "flask_mongoengine_test_db"}

        def _init():
            MongoEngine(app)
            return app.json

        return _init

    @pytest.fixture
    def document(self):
        class Note(mongoengine.Document):
            title = mongoengine.StringField()

        return Note(title="text")

    def test__default_provider_settings(self, app, init, document):
        app.json.sort_keys = False
        app.json.compact = True
        app.json.mimetype = "application/vnd.api+json"
        provider = init()

        assert (
            provider.dumps({"b": 1, "a": document})
            == '{"b": 1, "a": {"title": "text"}}'
        )
        response = provider.response({"b": 1, "a": 2})
        assert response.mimetype == "application/vnd.api+json"
        assert response.get_data(as_text=True).strip() == '{"b":1,"a":2}'

    def test__settings_can_be_changed_later(self, app, init):
        init()
        app.json.sort_keys = False
        assert app.json.dumps({"b": 1, "a": 2}) == '{"b": 1, "a": 2}'

    def test__provider_object(self, app, init, document):
        """Class is not replaced, and may require any parameters."""

        class CustomProvider(flask.json.provider.DefaultJSONProvider):
            def __init__(self, app, prefix):
                super().__init__(app)
                self.prefix = prefix

            def dumps(self, obj, **kwargs):
                return self.prefix + super().dumps(obj, **kwargs)

        app.json = CustomProvider(app, prefix=")]}',")
        provider = init()

        assert isinstance(provider, CustomProvider)
        assert provider.dumps(document) == ')]}\',{"title": "text"}'

    @pytest.mark.parametrize("is_static", [True, False])
    def test__default_method(self, app, init, document, is_static):
        def static_default(obj):
            if isinstance(obj, set):
                return sorted(obj)
            return flask.json.provider.DefaultJSONProvider.default(obj)

        def method_default(self, obj):
            assert isinstance(self, CustomProvider)
            return static_default(obj)

        class CustomProvider(flask.json.provider.DefaultJSONProvider):
            default = staticmethod(static_default) if is_static else method_default

        app.json_provider_class = CustomProvider
        app.json = CustomProvider(app)
        provider = init()

        assert provider.dumps([{2, 1}, document]) == '[[1, 2], {"title": "text"}]'
        with pytest.raises(TypeError):
            provider.dumps(object())

    def test__default_function_of_provider_object(self, app, init, document):
        app.json.default = lambda obj: f"<{type(obj).__name__}>"
        provider = init()
        assert provider.dumps([object(), document]) == '["<object>", {"title": "text"}]'

    def test__provider_without_default(self, app, init):
        """Only two methods are required by Flask."""

        class ReprProvider(flask.json.provider.JSONProvider):
            def dumps(self, obj, **kwargs):
                return repr(obj)

            def loads(self, s, **kwargs):
                raise NotImplementedError

        app.json = ReprProvider(app)
        provider = init()
        assert isinstance(provider, ReprProvider)
        assert provider.dumps({"a": 1}) == "{'a': 1}"

    def test__several_extensions(self, app, init, document):
        app.json.sort_keys = False
        init()
        provider = init()
        assert (
            provider.dumps({"b": document, "a": 1})
            == '{"b": {"title": "text"}, "a": 1}'
        )

    def test__jinja_filter__environment_created_before_extension(
        self, app, init, document
    ):
        """Any template filter or global creates environment of the app."""
        app.jinja_env.filters["upper_case"] = str.upper
        init()
        with app.test_request_context("/"):
            html = flask.render_template_string("{{ note|tojson }}", note=document)
        assert html == '{"title": "text"}'

    def test__jinja_filter__user_function_is_not_replaced(self, app, init):
        app.jinja_env.policies["json.dumps_function"] = lambda obj, **kwargs: "custom"
        init()
        with app.test_request_context("/"):
            assert flask.render_template_string("{{ 1|tojson }}") == "custom"

    @pytest.mark.parametrize("setup", ["class_and_object", "object", "flask_subclass"])
    def test__encoder_created_by_provider(self, app, document, setup):
        """Method ``default`` may be already used by objects created in ``__init__``."""

        class CustomProvider(flask.json.provider.DefaultJSONProvider):
            def __init__(self, app):
                super().__init__(app)
                self.indent = None
                self.names = {}
                self._encoder = json.JSONEncoder(default=self.default)

            def dumps(self, obj, **kwargs):
                self._encoder.indent = self.indent
                return self._encoder.encode(obj)

        if setup == "flask_subclass":

            class CustomFlask(flask.Flask):
                json_provider_class = CustomProvider

            app = CustomFlask(__name__)
        else:
            if setup == "class_and_object":
                app.json_provider_class = CustomProvider
            app.json = CustomProvider(app)

        app.config["MONGODB_SETTINGS"] = {"db": "flask_mongoengine_test_db"}
        app.json.indent = 1
        app.json.names["a"] = "b"
        app.json.added = "value"
        MongoEngine(app)

        assert app.json.dumps([document]) == '[\n {\n  "title": "text"\n }\n]'
        assert app.json.names == {"a": "b"}
        assert app.json.added == "value"

    @pytest.mark.parametrize("decorator", [functools, werkzeug.utils])
    def test__encoder_cached_by_provider(self, app, init, document, decorator):
        class CustomProvider(flask.json.provider.DefaultJSONProvider):
            @decorator.cached_property
            def encoder(self):
                return json.JSONEncoder(default=self.default)

            def dumps(self, obj, **kwargs):
                return self.encoder.encode(obj)

        app.json = CustomProvider(app)
        assert app.json.dumps([1]) == "[1]"
        assert init().dumps(document) == '{"title": "text"}'

    def test__default_function_set_by_provider(self, app, init, document):
        class CustomProvider(flask.json.provider.DefaultJSONProvider):
            def __init__(self, app):
                super().__init__(app)
                self.default = lambda obj: f"<{type(obj).__name__}>"

        app.json = CustomProvider(app)
        provider = init()
        assert provider.dumps([object(), document]) == '["<object>", {"title": "text"}]'

    def test__class_replaced_without_object(self, app, init, document):
        """Settings of the object, already created by Flask, are not lost."""

        class CustomProvider(flask.json.provider.DefaultJSONProvider):
            def __init__(self, app):
                super().__init__(app)
                self.compact = True

        app.json.sort_keys = False
        app.json_provider_class = CustomProvider
        provider = init()
        assert isinstance(provider, CustomProvider)
        assert provider.compact is True
        assert (
            provider.dumps({"b": document, "a": 1})
            == '{"b": {"title": "text"}, "a": 1}'
        )

    @pytest.mark.parametrize("is_static", [True, False])
    def test__default_of_parent_class_replaced_later(
        self, app, init, document, monkeypatch, is_static
    ):
        from flask_mongoengine.json import MongoEngineJSONProvider

        def default(*args):
            return f"<{type(args[-1]).__name__}>"

        class CustomProvider(flask.json.provider.DefaultJSONProvider):
            if not is_static:

                def default(self, obj):
                    raise NotImplementedError

        app.json = CustomProvider(app)
        provider = init()
        expected = '["<object>", {"title": "text"}]'

        parent = (
            flask.json.provider.DefaultJSONProvider if is_static else CustomProvider
        )
        monkeypatch.setattr(
            parent, "default", staticmethod(default) if is_static else default
        )
        assert provider.dumps([object(), document]) == expected
        if is_static:
            assert MongoEngineJSONProvider(app).dumps([object(), document]) == expected

    def test__documentation_example(self, app, init, document):
        from flask_mongoengine.json import MongoEngineJSONProvider

        class CustomJSONEncoder(MongoEngineJSONProvider):
            @staticmethod
            def default(obj):
                if isinstance(obj, Decimal128):
                    return str(obj)
                return MongoEngineJSONProvider.default(obj)

        app.json_provider_class = CustomJSONEncoder
        app.json = app.json_provider_class(app)
        provider = init()
        assert (
            provider.dumps([Decimal128("1.5"), document])
            == '["1.5", {"title": "text"}]'
        )


def test_nested_mongo_objects(app, db):
    """Mongo objects may be at any place of the converted data."""

    class Author(mongoengine.EmbeddedDocument):
        name = mongoengine.StringField()

    class Book(db.Document):
        author = db.EmbeddedDocumentField(document_type=Author)

    book = Book(author=Author(name="Ann")).save()
    reference = DBRef("book", book.pk)
    data = {"books": Book.objects, "one": [book.author], "ids": [book.pk, reference]}

    with app.test_request_context("/"):
        result = flask.json.loads(flask.jsonify(data).get_data())

    assert result == {
        "books": [{"_id": {"$oid": str(book.pk)}, "author": {"name": "Ann"}}],
        "one": [{"name": "Ann"}],
        "ids": [str(book.pk), str(book.pk)],
    }
