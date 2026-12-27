"""Testing independency from WTForms."""

import subprocess
import sys

import pytest

try:
    import flask_wtf  # noqa
    import wtforms

    wtforms_not_installed = False
except ImportError:
    wtforms = None
    wtforms_not_installed = True


class TestImportProtection:
    def test__when_wtforms_available__import_use_its_data(self):
        from flask_mongoengine import db_fields

        assert db_fields is not None

    def test__core_class_imported_without_error(self):
        from flask_mongoengine import MongoEngine

        db = MongoEngine()
        assert db is not None

    @pytest.mark.skipif(condition=wtforms_not_installed, reason="No WTF CI/CD chain")
    def test__wtf_required_decorator__when_wtf_installed(self):
        from flask_mongoengine.decorators import wtf_required

        @wtf_required
        def foo(a, b=None):
            """Temp function."""
            return a + b

        assert foo(1, 1) == 2

    def test__wtf_required_decorator__when_wtf_not_installed(self, caplog, monkeypatch):
        monkeypatch.setattr("flask_mongoengine.decorators.wtf_installed", False)
        from flask_mongoengine.decorators import wtf_required

        @wtf_required
        def foo(a, b=None):
            """Temp function."""
            return a + b

        x = foo(1, 1)
        assert x is None
        assert caplog.messages[0] == "WTForms not installed. Function 'foo' aborted."


class TestModelDefinitionWithoutWTForms:
    """Forms are optional, so any model should work without them."""

    @pytest.fixture(autouse=True)
    def no_wtforms(self, monkeypatch):
        monkeypatch.setattr("flask_mongoengine.decorators.wtf_installed", False)
        monkeypatch.setattr("flask_mongoengine.db_fields.custom_fields", None)

    @pytest.mark.parametrize("option", ["password", "textarea"])
    def test__deprecated_string_options(self, option):
        from flask_mongoengine import db_fields

        with pytest.warns(DeprecationWarning, match=f"Passing '{option}'"):
            field = db_fields.StringField(max_length=5, **{option: True})
        assert field._wtf_field_class is None
        field.validate("text")

    def test__string_field_class(self):
        from flask_mongoengine import db_fields

        field = db_fields.StringField(max_length=5)
        assert field.wtf_field_class is db_fields.StringField.DEFAULT_WTF_FIELD

    @pytest.mark.parametrize(
        "field_type", ["DictField", "StringField", "DecimalField", "DateTimeField"]
    )
    def test__generated_options(self, field_type, caplog):
        from flask_mongoengine import db_fields

        assert getattr(db_fields, field_type)().wtf_generated_options is None
        assert "Function 'wtf_generated_options' aborted" in caplog.text


def test__forms_are_not_available_without_flask_wtf():
    """WTForms can be installed by another package, but this is not enough."""
    code = (
        "import sys\n"
        "sys.modules['flask_wtf'] = None\n"
        "import flask_mongoengine, logging\n"
        "logging.basicConfig(stream=sys.stdout)\n"
        "db = flask_mongoengine.MongoEngine()\n"
        "class Note(db.Document):\n"
        "    text = db.StringField(max_length=5)\n"
        "assert Note.to_wtf_form() is None\n"
        "assert Note(text='a').validate() is None\n"
    )
    process = subprocess.run(
        [sys.executable, "-W", "ignore", "-c", code], stdout=subprocess.PIPE
    )
    assert process.returncode == 0
    assert b"Function 'to_wtf_form' aborted" in process.stdout
