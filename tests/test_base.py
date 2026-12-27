"""Tests for base MongoEngine class."""

import mongoengine
import pytest

from flask_mongoengine import MongoEngine, current_mongoengine_instance


def test_mongoengine_class__should_raise_type_error__if_config_not_dict():
    """MongoEngine will handle None values, but will pass anything else as app."""
    input_value = "Not dict type"
    with pytest.raises(TypeError) as error:
        MongoEngine(input_value)
    assert str(error.value) == "Invalid Flask application instance"


@pytest.mark.parametrize("input_value", [None, "Not dict type"])
def test_init_app__should_raise_type_error__if_config_not_dict(input_value):
    db = MongoEngine()
    with pytest.raises(TypeError) as error:
        db.init_app(input_value)
    assert str(error.value) == "Invalid Flask application instance"


@pytest.fixture
def settings(app):
    app.config["MONGODB_SETTINGS"] = {"db": "flask_mongoengine_test_db"}


@pytest.mark.usefixtures("settings")
def test_init_app__second_call_for_the_same_app_is_an_error(app):
    db = MongoEngine(app)
    with pytest.raises(ValueError, match="Extension already initialized"):
        db.init_app(app)


def test_init_app__passed_config_has_priority(app):
    db = MongoEngine(config={"MONGODB_DB": "flask_mongoengine_test_db_1"})
    db.init_app(app, config={"MONGODB_DB": "flask_mongoengine_test_db_2"})
    assert mongoengine.get_db().name == "flask_mongoengine_test_db_2"


@pytest.mark.parametrize("config", ["text", ["list"]])
def test_init_app__incorrect_config(app, config):
    with pytest.raises(TypeError, match="Config dictionary expected"):
        MongoEngine().init_app(app, config=config)


@pytest.mark.usefixtures("settings")
def test_current_mongoengine_instance__ignores_other_keys(app):
    app.extensions["mongoengine"] = {"other": "data"}
    db = MongoEngine(app)
    assert current_mongoengine_instance() is db


def test_mongoengine_class__provides_mongoengine_names():
    db = MongoEngine()
    assert db.EmbeddedDocument is mongoengine.EmbeddedDocument
    assert db.Q is mongoengine.Q
    with pytest.raises(AttributeError):
        db.unknown_name
