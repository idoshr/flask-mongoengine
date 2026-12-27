import uuid
import warnings

import mongoengine
import pytest
from bson.binary import PYTHON_LEGACY, STANDARD
from bson.codec_options import CodecOptions
from flask import Flask
from mongoengine.connection import ConnectionFailure
from mongoengine.context_managers import switch_db
from pymongo.database import Database
from pymongo.errors import InvalidURI
from pymongo.mongo_client import MongoClient
from pymongo.read_preferences import ReadPreference

from flask_mongoengine import MongoEngine, current_mongoengine_instance


def is_mongo_mock_not_installed() -> bool:
    try:
        import mongomock  # noqa
    except ImportError:
        return True
    return False


def get_mongomock_client():
    if not is_mongo_mock_not_installed():
        import mongomock

        return mongomock.MongoClient
    else:
        return None


def is_mongoengine_version_greater_than(major, minor, patch):
    return mongoengine.VERSION >= (major, minor, patch)


def test_connection__should_use_defaults__if_no_settings_provided(app):
    """Make sure a simple connection to a standalone MongoDB works."""
    db = MongoEngine()

    # Verify no extension for Mongoengine yet created for app
    assert app.extensions == {}
    assert current_mongoengine_instance() is None

    # Create db connection. Should return None.
    assert db.init_app(app) is None

    # Verify db added to Flask extensions.
    assert current_mongoengine_instance() == db

    # Verify db settings passed to pymongo driver.
    # Default mongoengine db is 'default', default Flask-Mongoengine db is 'test'.
    connection = mongoengine.get_connection()
    mongo_engine_db = mongoengine.get_db()
    assert isinstance(mongo_engine_db, Database)
    assert isinstance(connection, MongoClient)
    assert mongo_engine_db.name == "test"
    assert connection.HOST == "localhost"
    assert connection.PORT == 27017


@pytest.mark.parametrize(
    ("config_extension"),
    [
        {
            "MONGODB_SETTINGS": {
                "ALIAS": "simple_conn",
                "HOST": "localhost",
                "PORT": 27017,
                "DB": "flask_mongoengine_test_db",
            }
        },
        {
            "MONGODB_HOST": "localhost",
            "MONGODB_PORT": 27017,
            "MONGODB_DB": "flask_mongoengine_test_db",
            "MONGODB_ALIAS": "simple_conn",
        },
    ],
    ids=("Dict format", "Config variable format"),
)
def test_connection__should_pass_alias__if_provided(app, config_extension):
    """Make sure a simple connection pass ALIAS setting variable."""
    db = MongoEngine()
    app.config.update(config_extension)

    # Verify no extension for Mongoengine yet created for app
    assert app.extensions == {}
    assert current_mongoengine_instance() is None

    # Create db connection. Should return None.
    assert db.init_app(app) is None

    # Verify db added to Flask extensions.
    assert current_mongoengine_instance() == db

    # Verify db settings passed to pymongo driver.
    # ALIAS is used to find correct connection.
    # As we do not use default alias, default call to mongoengine.get_connection
    # should raise.
    with pytest.raises(ConnectionFailure):
        mongoengine.get_connection()

    connection = mongoengine.get_connection("simple_conn")
    mongo_engine_db = mongoengine.get_db("simple_conn")
    assert isinstance(mongo_engine_db, Database)
    assert isinstance(connection, MongoClient)
    assert mongo_engine_db.name == "flask_mongoengine_test_db"
    assert connection.HOST == "localhost"
    assert connection.PORT == 27017


@pytest.mark.parametrize(
    ("config_extension"),
    [
        {
            "MONGODB_SETTINGS": {
                "HOST": "mongodb://localhost:27017/flask_mongoengine_test_db"
            }
        },
        {
            "MONGODB_HOST": "mongodb://localhost:27017/flask_mongoengine_test_db",
            "MONGODB_PORT": 27017,
            "MONGODB_DB": "should_ignore_it",
        },
    ],
    ids=("Dict format", "Config variable format"),
)
def test_connection__should_parse_host_uri__if_host_formatted_as_uri(
    app, config_extension
):
    """Make sure a simple connection pass ALIAS setting variable."""
    db = MongoEngine()
    app.config.update(config_extension)

    # Verify no extension for Mongoengine yet created for app
    assert app.extensions == {}
    assert current_mongoengine_instance() is None

    # Create db connection. Should return None.
    assert db.init_app(app) is None

    # Verify db added to Flask extensions.
    assert current_mongoengine_instance() == db

    connection = mongoengine.get_connection()
    mongo_engine_db = mongoengine.get_db()
    assert isinstance(mongo_engine_db, Database)
    assert isinstance(connection, MongoClient)
    assert mongo_engine_db.name == "flask_mongoengine_test_db"
    assert connection.HOST == "localhost"
    assert connection.PORT == 27017


def should_parse_mongo_mock_uri__as_uri_and_as_settings(app, config_extension):
    import mongomock

    app.config.update(config_extension)

    db = MongoEngine()

    # Verify no extension for Mongoengine yet created for app
    assert app.extensions == {}
    assert current_mongoengine_instance() is None

    # Create db connection. Should return None.

    assert db.init_app(app) is None

    assert current_mongoengine_instance() == db
    if "ALIAS" in config_extension.get("MONGODB_SETTINGS", {}):
        connection = db.get_connection(config_extension["MONGODB_SETTINGS"]["ALIAS"])
        mongo_engine_db = db.get_db(config_extension["MONGODB_SETTINGS"]["ALIAS"])
    else:
        connection = db.get_connection()
        mongo_engine_db = db.get_db()
    assert isinstance(mongo_engine_db, mongomock.Database)
    assert isinstance(connection, get_mongomock_client())
    assert mongo_engine_db.name == "flask_mongoengine_test_db"
    assert connection.HOST == "localhost"
    assert connection.PORT == 27017


@pytest.mark.skipif(
    is_mongo_mock_not_installed() or not is_mongoengine_version_greater_than(0, 27, 0),
    reason="This test require mongomock not exist and mongoengine version greater than 0.27.0",
)
@pytest.mark.parametrize(
    ("config_extension"),
    [
        {
            "MONGODB_SETTINGS": {
                "HOST": "mongodb://localhost:27017/flask_mongoengine_test_db",
                "mongo_client_class": get_mongomock_client(),
            }
        },
        {
            "MONGODB_SETTINGS": {
                "ALIAS": "simple_conn",
                "HOST": "localhost",
                "PORT": 27017,
                "DB": "flask_mongoengine_test_db",
                "mongo_client_class": get_mongomock_client(),
            }
        },
        # {"MONGODB_HOST": "mongodb://localhost:27017/flask_mongoengine_test_db"},
    ],
    ids=("Dict format as URI", "Dict format as Param"),
)
def test_connection__should_parse_mongo_mock_uri__as_uri_and_as_settings_new(
    app, config_extension
):
    should_parse_mongo_mock_uri__as_uri_and_as_settings(app, config_extension)


@pytest.mark.skipif(
    is_mongo_mock_not_installed() or is_mongoengine_version_greater_than(0, 27, 0),
    reason="This test require mongomock not exist and mongoengine version less than 0.27.0",
)
@pytest.mark.parametrize(
    ("config_extension"),
    [
        {
            "MONGODB_SETTINGS": {
                "HOST": "mongomock://localhost:27017/flask_mongoengine_test_db"
            }
        },
        {
            "MONGODB_SETTINGS": {
                "ALIAS": "simple_conn",
                "HOST": "localhost",
                "PORT": 27017,
                "DB": "flask_mongoengine_test_db",
                "IS_MOCK": True,
            }
        },
        {"MONGODB_HOST": "mongomock://localhost:27017/flask_mongoengine_test_db"},
    ],
    ids=("Dict format as URI", "Dict format as Param", "Config variable format as URI"),
)
def test_connection__should_parse_mongo_mock_uri__as_uri_and_as_settings_old(
    app, config_extension
):
    """Make sure a simple connection pass ALIAS setting variable."""
    should_parse_mongo_mock_uri__as_uri_and_as_settings(app, config_extension)


@pytest.mark.parametrize(
    ("config_extension"),
    [
        {
            "MONGODB_SETTINGS": {
                "HOST": "postgre://localhost:27017/flask_mongoengine_test_db"
            }
        },
        {"MONGODB_HOST": "mysql://localhost:27017/flask_mongoengine_test_db"},
    ],
    ids=("Dict format as URI", "Config variable format as URI"),
)
def test_connection__should_raise__if_uri_not_properly_formatted(app, config_extension):
    """Make sure a simple connection pass ALIAS setting variable."""
    db = MongoEngine()
    app.config.update(config_extension)

    # Verify no extension for Mongoengine yet created for app
    assert app.extensions == {}
    assert current_mongoengine_instance() is None

    # Create db connection. Should return None.

    with pytest.raises(InvalidURI) as error:
        assert db.init_app(app) is None

    assert (
        str(error.value)
        == "Invalid URI scheme: URI must begin with 'mongodb://' or 'mongodb+srv://'"
    )


def test_connection__should_accept_host_as_list(app):
    """Make sure MONGODB_HOST can be a list hosts."""
    db = MongoEngine()
    app.config["MONGODB_SETTINGS"] = {
        "ALIAS": "host_list",
        "HOST": ["localhost:27017"],
        "DB": "flask_mongoengine_list_test_db",
    }
    db.init_app(app)

    connection = mongoengine.get_connection("host_list")
    mongo_engine_db = mongoengine.get_db("host_list")
    assert isinstance(mongo_engine_db, Database)
    assert isinstance(connection, MongoClient)
    assert mongo_engine_db.name == "flask_mongoengine_list_test_db"
    assert connection.HOST == "localhost"
    assert connection.PORT == 27017


def test_multiple_connections(app):
    """Make sure establishing multiple connections to a standalone
    MongoDB and switching between them works.
    """
    db = MongoEngine()
    app.config["MONGODB_SETTINGS"] = [
        {
            "ALIAS": "default",
            "DB": "flask_mongoengine_test_db_1",
            "HOST": "localhost",
            "PORT": 27017,
        },
        {
            "ALIAS": "alternative",
            "DB": "flask_mongoengine_test_db_2",
            "HOST": "localhost",
            "PORT": 27017,
        },
    ]

    class Todo(db.Document):
        title = db.StringField(max_length=60)

    db.init_app(app)
    # Drop default collection from init
    Todo.drop_collection()
    Todo.meta = {"db_alias": "alternative"}
    # Drop 'alternative' collection initiated early.
    Todo.drop_collection()

    # Make sure init correct and both databases are clean
    with switch_db(Todo, "default") as Todo:
        doc = Todo.objects().first()
        assert doc is None

    with switch_db(Todo, "alternative") as Todo:
        doc = Todo.objects().first()
        assert doc is None

    # Test saving a doc via the default connection
    with switch_db(Todo, "default") as Todo:
        todo = Todo()
        todo.text = "Sample"
        todo.title = "Testing"
        todo.done = True
        s_todo = todo.save()

        f_to = Todo.objects().first()
        assert s_todo.title == f_to.title

    # Make sure the doc still doesn't exist in the alternative db
    with switch_db(Todo, "alternative") as Todo:
        doc = Todo.objects().first()
        assert doc is None

    # Make sure switching back to the default connection shows the doc
    with switch_db(Todo, "default") as Todo:
        doc = Todo.objects().first()
        assert doc is not None

    assert list(db.connection.values())[0] == list(db.connection.values())[1]


def test_incorrect_value_with_mongodb_prefix__should_trigger_mongoengine_raise(app):
    db = MongoEngine()
    app.config["MONGODB_HOST"] = "mongodb://localhost:27017/flask_mongoengine_test_db"
    # Invalid host, should trigger exception if used
    app.config["MONGODB_TEST_HOST"] = "dummy://localhost:27017/test"
    with pytest.raises(ConnectionFailure):
        db.init_app(app)


def test_connection_kwargs(app):
    """Make sure additional connection kwargs work."""

    app.config["MONGODB_SETTINGS"] = {
        "ALIAS": "tz_aware_true",
        "DB": "flask_mongoengine_test_db",
        "TZ_AWARE": True,
        "READ_PREFERENCE": ReadPreference.SECONDARY,
        "MAXPOOLSIZE": 10,
    }
    db = MongoEngine(app)

    assert db.connection["tz_aware_true"].codec_options.tz_aware
    assert db.connection["tz_aware_true"].options.pool_options.max_pool_size == 10
    assert db.connection["tz_aware_true"].read_preference == ReadPreference.SECONDARY


def test_connection__should_use_own_config_of_each_app(app):
    """Same extension instance, initialized by several apps (application factory)."""
    db = MongoEngine()
    configs = {}
    for name in ("first", "second"):
        flask_app = Flask(name)
        flask_app.config["MONGODB_SETTINGS"] = {
            "ALIAS": f"{name}_alias",
            "DB": f"flask_mongoengine_{name}_test_db",
        }
        db.init_app(flask_app)
        with flask_app.app_context():
            configs[name] = list(db.connection)

    assert configs == {"first": ["first_alias"], "second": ["second_alias"]}


def test_connection__should_share_user_provided_config_between_apps(app):
    """Config passed to extension itself has priority over any application config."""
    config = {
        "MONGODB_SETTINGS": {"ALIAS": "shared", "DB": "flask_mongoengine_test_db"}
    }
    with pytest.warns(DeprecationWarning, match="Passing flat configuration"):
        db = MongoEngine(config=config)

    for name in ("first", "second"):
        flask_app = Flask(name)
        flask_app.config["MONGODB_SETTINGS"] = {"ALIAS": "ignored"}
        db.init_app(flask_app)
        with flask_app.app_context():
            assert list(db.connection) == ["shared"]


@pytest.mark.parametrize(
    ["setting", "value", "option"],
    [
        ("SERVERSELECTIONTIMEOUTMS", 1500, "server_selection_timeout"),
        ("serverSelectionTimeoutMS", 1500, "server_selection_timeout"),
        ("MONGODB_SERVERSELECTIONTIMEOUTMS", 1500, "server_selection_timeout"),
    ],
)
def test_connection__pymongo_options_are_not_case_sensitive(
    app, setting, value, option
):
    app.config["MONGODB_SETTINGS"] = {"DB": "flask_mongoengine_test_db", setting: value}
    db = MongoEngine(app)
    options = db.connection["default"].options
    assert getattr(options, option) == value / 1000


def test_connection__config_attribute_is_used(app):
    app.config["MONGODB_SETTINGS"] = {"ALIAS": "from_app"}
    db = MongoEngine()
    db.config = {
        "MONGODB_SETTINGS": {"ALIAS": "custom", "DB": "flask_mongoengine_test_db"}
    }
    db.init_app(app)

    assert list(db.connection) == ["custom"]
    assert db.config["MONGODB_SETTINGS"]["ALIAS"] == "custom"


def test_connection__config_attribute_set_by_subclass(app):
    class CustomMongoEngine(MongoEngine):
        def __init__(self):
            super().__init__()
            self.config = {"MONGODB_SETTINGS": {"ALIAS": "custom"}}

    app.config["MONGODB_SETTINGS"] = {"ALIAS": "from_app"}
    db = CustomMongoEngine()
    db.init_app(app)

    assert list(db.connection) == ["custom"]


def test_connection__config_attribute_is_app_config_by_default(app):
    app.config["MONGODB_SETTINGS"] = {"DB": "flask_mongoengine_test_db"}
    assert MongoEngine().config is None
    assert MongoEngine(app).config is app.config


@pytest.fixture
def create_app():
    """Application factory. Returns created application with given database name."""

    def _create_app(db: MongoEngine, name: str) -> Flask:
        flask_app = Flask(name)
        flask_app.config["MONGODB_SETTINGS"] = {"DB": name}
        db.init_app(flask_app)
        return flask_app

    yield _create_app
    mongoengine.connection.disconnect_all()


def test_connection__same_alias_with_other_settings__is_shared_with_warning(create_app):
    """Several apps of the same extension could always be created, even like this."""
    db = MongoEngine()
    first = create_app(db, "flask_mongoengine_test_db_1")
    with pytest.warns(RuntimeWarning, match="alias 'default' is already used") as log:
        second = create_app(db, "flask_mongoengine_test_db_2")

    # Warning points to the code that should be fixed
    files = [item.filename for item in log if item.category is RuntimeWarning]
    assert files == [__file__]
    with first.app_context():
        connection = db.connection["default"]
    with second.app_context():
        assert db.connection["default"] is connection
    assert mongoengine.get_db().name == "flask_mongoengine_test_db_1"


def test_connection__same_alias_after_disconnect(create_app):
    db = MongoEngine()
    create_app(db, "flask_mongoengine_test_db_1")
    mongoengine.disconnect()
    create_app(db, "flask_mongoengine_test_db_2")
    assert mongoengine.get_db().name == "flask_mongoengine_test_db_2"


def test_connection__same_alias_of_other_extension__is_an_error(create_app):
    create_app(MongoEngine(), "flask_mongoengine_test_db_1")
    with pytest.raises(ConnectionFailure, match="different connection with alias"):
        create_app(MongoEngine(), "flask_mongoengine_test_db_2")


class TestUuidRepresentation:
    """Incorrect one makes impossible to find documents by already stored UUIDs."""

    URI = "mongodb://localhost:27017/flask_mongoengine_test_db"

    @pytest.fixture
    def connect(self, app):
        def _connect(**settings):
            app.config["MONGODB_SETTINGS"] = settings
            return MongoEngine(app).connection["default"]

        return _connect

    @pytest.mark.parametrize(
        ["settings", "expected"],
        [
            ({"host": URI}, STANDARD),
            ({"host": f"{URI}?uuidRepresentation=standard"}, STANDARD),
            ({"host": f"{URI}?uuidRepresentation=pythonLegacy"}, PYTHON_LEGACY),
            ({"host": f"{URI}?retryWrites=true&uuidrepresentation=javaLegacy"}, 5),
            ({"host": [f"{URI}?uuidRepresentation=pythonLegacy"]}, PYTHON_LEGACY),
            ({"host": ["localhost"], "db": "flask_mongoengine_test_db"}, STANDARD),
            # Separate setting has priority
            (
                {
                    "host": f"{URI}?uuidRepresentation=pythonLegacy",
                    "UUIDREPRESENTATION": "standard",
                },
                STANDARD,
            ),
        ],
    )
    def test__uri_option_is_used(self, connect, settings, expected):
        """Stored data may become unavailable, so changed value is never silent."""
        with warnings.catch_warnings(record=True) as messages:
            warnings.simplefilter("always")
            client = connect(**settings)

        assert client.codec_options.uuid_representation == expected
        messages = [
            str(message.message)
            for message in messages
            if "uuidRepresentation" in str(message.message)
        ]
        assert len(messages) == (0 if expected == STANDARD else 1)

    def test__uri_option_is_used__warning(self, connect):
        uri = self.URI.replace("//", "//user:password@", 1)
        with pytest.warns(UserWarning, match="'pythonLegacy'") as messages:
            connect(host=f"{uri}?uuidRepresentation=pythonLegacy&connect=false")
        text = "".join(str(message.message) for message in messages)
        assert "password" not in text

    def test__same_separate_setting__no_warning(self, connect, recwarn):
        client = connect(
            host=f"{self.URI}?uuidRepresentation=pythonLegacy",
            uuidRepresentation="pythonLegacy",
        )
        assert client.codec_options.uuid_representation == PYTHON_LEGACY
        assert not [m for m in recwarn if "uuidRepresentation" in str(m.message)]

    def test__stored_documents_are_available(self, app, connect):
        value = uuid.uuid4()
        with MongoClient("localhost", 27017) as client:
            collection = client.get_database(
                "flask_mongoengine_test_db",
                codec_options=CodecOptions(uuid_representation=PYTHON_LEGACY),
            )["device"]
            collection.drop()
            collection.insert_one({"serial": value})

            with pytest.warns(UserWarning, match="uuidRepresentation"):
                connect(host=f"{self.URI}?uuidRepresentation=pythonLegacy")

            class Device(mongoengine.Document):
                serial = mongoengine.UUIDField()
                meta = {"collection": "device"}

            assert Device.objects.get(serial=value).serial == value
            collection.drop()


@pytest.mark.parametrize("container", [list, tuple])
def test_connection__several_settings_in_any_sequence(app, container):
    names = ["flask_mongoengine_test_db_1", "flask_mongoengine_test_db_2"]
    app.config["MONGODB_SETTINGS"] = container(
        {"db": name, "alias": alias} for name, alias in zip(names, ["default", "other"])
    )
    db = MongoEngine(app)
    assert set(db.connection) == {"default", "other"}
    assert [mongoengine.get_db(alias).name for alias in ("default", "other")] == names
