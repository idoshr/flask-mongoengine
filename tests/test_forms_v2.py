"""Integration tests for new WTForms generation in Flask-Mongoengine 2.0."""

import json
import re
import subprocess
import sys
import uuid
from datetime import datetime
from decimal import Decimal
from enum import Enum

import pytest
from bson import ObjectId
from bson.json_util import RELAXED_JSON_OPTIONS
from markupsafe import Markup
from werkzeug.datastructures import MultiDict

wtforms = pytest.importorskip("wtforms")
pytest.importorskip("flask_wtf")
from flask_wtf import FlaskForm  # noqa
from wtforms import fields as wtf_fields  # noqa
from wtforms import widgets as wtf_widgets  # noqa

from flask_mongoengine.wtf import fields as mongo_fields  # noqa
from flask_mongoengine.wtf import model_form  # noqa


@pytest.fixture()
def local_app(app):
    """Helper fixture to minimize code indentation."""
    with app.test_request_context("/"):
        yield app


@pytest.mark.parametrize(
    ["value", "expected_value"],
    [
        ("", None),
        ("none", None),
        ("nOne", None),
        ("None", None),
        ("null", None),
        (None, None),
        (0, False),
        ("0", False),
        ("no", False),
        ("N", False),
        ("n", False),
        ("false", False),
        ("False", False),
        (False, False),
        (1, True),
        ("1", True),
        ("yes", True),
        ("y", True),
        ("true", True),
        (True, True),
    ],
)
def test_coerce_boolean__return_correct_value(value, expected_value):
    assert mongo_fields.coerce_boolean(value) == expected_value


@pytest.mark.parametrize("value", ["some", "2", 2, -1])
def test_coerce_boolean__raise_on_unexpected_value(value):
    with pytest.raises(ValueError) as error:
        mongo_fields.coerce_boolean(value)
    assert str(error.value) == "Unexpected string value."


def test__full_document_form__does_not_create_any_unexpected_data_in_database(db):
    """
    Test to ensure that we are following own promise in documentation, read:
    https://flask-mongoengine-3.readthedocs.io/en/latest/migration_to_v2.html#empty-fields-are-not-created-in-database
    """

    class NumberEnum(Enum):
        one = 1
        two = 2

    class Todo(db.Document):
        """Test model for AllFieldsModel."""

        string = db.StringField()

    class Embedded(db.EmbeddedDocument):
        """Test embedded for AllFieldsModel."""

        string = db.StringField()

    class AllFieldsModel(db.Document):
        """Meaningless Document with all field types."""

        binary_field = db.BinaryField()
        boolean_field = db.BooleanField()
        date_field = db.DateField()
        date_time_field = db.DateTimeField()
        decimal_field = db.DecimalField()
        dict_field = db.DictField()
        email_field = db.EmailField()
        embedded_document_field = db.EmbeddedDocumentField(document_type=Embedded)
        file_field = db.FileField()
        float_field = db.FloatField()
        int_field = db.IntField()
        list_field = db.ListField(field=db.StringField())
        reference_field = db.ReferenceField(document_type=Todo)
        sorted_list_field = db.SortedListField(field=db.StringField())
        string_field = db.StringField()
        url_field = db.URLField()
        cached_reference_field = db.CachedReferenceField(document_type=Todo)
        complex_date_time_field = db.ComplexDateTimeField()
        dynamic_field = db.DynamicField()
        embedded_document_list_field = db.EmbeddedDocumentListField(
            document_type=Embedded
        )
        enum_field = db.EnumField(enum=NumberEnum)
        generic_embedded_document_field = db.GenericEmbeddedDocumentField()
        generic_lazy_reference_field = db.GenericLazyReferenceField()
        geo_json_base_field = db.GeoJsonBaseField()
        geo_point_field = db.GeoPointField()
        image_field = db.ImageField()
        lazy_reference_field = db.LazyReferenceField(document_type=Todo)
        line_string_field = db.LineStringField()
        long_field = db.LongField()
        map_field = db.MapField(field=db.StringField())
        multi_line_string_field = db.MultiLineStringField()
        multi_point_field = db.MultiPointField()
        multi_polygon_field = db.MultiPolygonField()
        point_field = db.PointField()
        polygon_field = db.PolygonField()
        sequence_field = db.SequenceField()
        uuid_field = db.UUIDField()
        generic_reference_field = db.GenericReferenceField(document_type=Todo)
        object_id_field = db.ObjectIdField()

    AllFieldsModelForm = AllFieldsModel.to_wtf_form()
    form = AllFieldsModelForm(
        MultiDict(
            {
                "binary_field": "",
                "boolean_field": "",
                "date_field": "",
                "date_time_field": "",
                "decimal_field": "",
                "dict_field": "",
                "email_field": "",
                "embedded_document_field": "",
                "file_field": "",
                "float_field": "",
                "int_field": "",
                "list_field": "",
                "reference_field": "",
                "sorted_list_field": "",
                "string_field": "",
                "url_field": "",
                "cached_reference_field": "",
                "complex_date_time_field": "",
                "dynamic_field": "",
                "embedded_document_list_field": "",
                "enum_field": "",
                "generic_embedded_document_field": "",
                "generic_lazy_reference_field": "",
                "geo_json_base_field": "",
                "geo_point_field": "",
                "image_field": "",
                "lazy_reference_field": "",
                "line_string_field": "",
                "long_field": "",
                "map_field": "",
                "multi_line_string_field": "",
                "multi_point_field": "",
                "multi_polygon_field": "",
                "point_field": "",
                "polygon_field": "",
                "sequence_field": "",
                "uuid_field": "",
                "generic_reference_field": "",
                "object_id_field": "",
            }
        )
    )
    assert form.validate()
    form.save()

    obj = AllFieldsModel.objects.get(id=form.instance.pk)
    object_dict = json.loads(obj.to_json(json_options=RELAXED_JSON_OPTIONS))
    object_dict.pop("_id")

    assert object_dict == {
        "dict_field": {},
        "list_field": [],
        "sorted_list_field": [],
        "embedded_document_list_field": [],
        "map_field": {},
        "sequence_field": 1,
    }


class TestEmptyStringIsNoneMixin:
    """Special mixin to ignore empty strings **before** parent class processing."""

    class ParentClass:
        """MRO parent."""

        def __init__(self):
            self.data = True

        def process_formdata(self, valuelist):
            """Status changer"""
            assert valuelist != ""
            self.data = False

    class FakeClass(mongo_fields.EmptyStringIsNoneMixin, ParentClass):
        """Just MRO setter."""

        pass

    @pytest.mark.parametrize("value", ["", None, [], {}, (), "", ("",), [""]])
    def test__process_formdata__does_not_call_parent_method_if_value_is_empty(
        self, value
    ):
        obj = self.FakeClass()
        assert obj.data is True
        obj.process_formdata(value)
        assert obj.data is None

    @pytest.mark.parametrize("value", [[None], [1], (1,), (" ",), [" "]])
    def test__process_formdata__does_call_parent_method_if_value_is_not_empty(
        self, value
    ):
        obj = self.FakeClass()
        assert obj.data is True
        obj.process_formdata(value)
        assert obj.data is False


class TestMongoDictField:
    def test_mongo_dict_field_mro_not_changed(self):
        field_mro = list(mongo_fields.MongoDictField.__mro__[:5])
        assert field_mro == [
            mongo_fields.MongoDictField,
            mongo_fields.MongoTextAreaField,
            mongo_fields.EmptyStringIsNoneMixin,
            wtf_fields.TextAreaField,
            wtf_fields.StringField,
        ]

    def test_mongo_dict_field_default_dict_in_form_object(self, db):
        class DefaultDictModel(db.Document):
            """Should populate form with {}."""

            dict_field = db.DictField()

        DefaultDictForm = DefaultDictModel.to_wtf_form()

        form = DefaultDictForm()

        assert str(form.dict_field) == Markup(
            '<textarea id="dict_field" name="dict_field">\r\n{}</textarea>'
        )
        assert form.dict_field.data == {}  # This is mongoengine default
        assert form.dict_field.null is False

        assert form.validate()
        form.save()

        obj = DefaultDictModel.objects.get(id=form.instance.pk)
        object_dict = json.loads(obj.to_json(json_options=RELAXED_JSON_OPTIONS))
        object_dict.pop("_id")

        assert object_dict == {"dict_field": {}}

    @pytest.mark.parametrize(
        ["null", "expected_obj"],
        [
            (True, {"placeholder_string": "1", "null_dict_field": None}),
            (False, {"placeholder_string": "1"}),
        ],
    )
    def test_mongo_dict_field_default_null_dict_in_form_object(
        self, db, null, expected_obj
    ):
        class DefaultDictModel(db.Document):
            """Should populate form with empty form."""

            placeholder_string = db.StringField(default="1")
            null_dict_field = db.DictField(default=None, null=null)

        DefaultDictForm = DefaultDictModel.to_wtf_form()

        form = DefaultDictForm()

        assert str(form.null_dict_field) == Markup(
            '<textarea id="null_dict_field" name="null_dict_field">\r\n</textarea>'
        )
        assert form.null_dict_field.data is None

        assert form.validate()
        form.save()

        obj = DefaultDictModel.objects.get(id=form.instance.pk)
        object_dict = json.loads(obj.to_json(json_options=RELAXED_JSON_OPTIONS))
        object_dict.pop("_id")

        assert object_dict == expected_obj

    def test__parse_json_data__raise_error_when_input_is_incorrect_json(self, db):
        class DictModel(db.Document):
            """Should populate form with empty form."""

            dict_field = db.DictField()

        FormClass = DictModel.to_wtf_form()
        form = FormClass(MultiDict({"dict_field": "foobar"}))
        assert not form.validate()
        assert "Cannot load data" in form.errors["dict_field"][0]

    def test__ensure_data_is_dict__raise_error_when_input_is_a_list(self, db):
        class DictModel(db.Document):
            """Should populate form with empty form."""

            dict_field = db.DictField()

        FormClass = DictModel.to_wtf_form()
        form = FormClass(MultiDict({"dict_field": "[]"}))
        assert not form.validate()
        assert form.errors == {
            "dict_field": ["Not a valid dictionary (list input detected)."]
        }


class TestMongoEmailField:
    def test_email_field_mro_not_changed(self):
        field_mro = list(mongo_fields.MongoEmailField.__mro__[:4])
        assert field_mro == [
            mongo_fields.MongoEmailField,
            mongo_fields.EmptyStringIsNoneMixin,
            wtf_fields.EmailField,
            wtf_fields.StringField,
        ]


class TestMongoFloatField:
    def test_ensure_widget_not_accidentally_replaced(self):
        field = mongo_fields.MongoFloatField
        assert isinstance(field.widget, wtf_widgets.NumberInput)


class TestMongoHiddenField:
    def test_hidden_field_mro_not_changed(self):
        field_mro = list(mongo_fields.MongoHiddenField.__mro__[:4])
        assert field_mro == [
            mongo_fields.MongoHiddenField,
            mongo_fields.EmptyStringIsNoneMixin,
            wtf_fields.HiddenField,
            wtf_fields.StringField,
        ]


class TestMongoPasswordField:
    def test_password_field_mro_not_changed(self):
        field_mro = list(mongo_fields.MongoPasswordField.__mro__[:4])
        assert field_mro == [
            mongo_fields.MongoPasswordField,
            mongo_fields.EmptyStringIsNoneMixin,
            wtf_fields.PasswordField,
            wtf_fields.StringField,
        ]


class TestMongoSearchField:
    def test_search_field_mro_not_changed(self):
        field_mro = list(mongo_fields.MongoSearchField.__mro__[:4])
        assert field_mro == [
            mongo_fields.MongoSearchField,
            mongo_fields.EmptyStringIsNoneMixin,
            wtf_fields.SearchField,
            wtf_fields.StringField,
        ]


class TestMongoStringField:
    def test__parent__process_formdata__method_included_in_mro_chain(self, db, mocker):
        """Test to protect from accidental incorrect __init__ method overwrite."""
        base_init_spy = mocker.spy(wtf_fields.StringField, "process_formdata")
        mixin_init_spy = mocker.spy(
            mongo_fields.EmptyStringIsNoneMixin, "process_formdata"
        )

        class DocumentModel(db.Document):
            """Test DB model."""

            string_field = db.StringField()

        DocumentForm = DocumentModel.to_wtf_form()
        form = DocumentForm(formdata=MultiDict({"string_field": "1"}))
        assert form.validate()
        obj = form.save()
        mixin_init_spy.assert_called_once()
        base_init_spy.assert_called_once()
        assert obj.string_field == "1"

    def test_string_field_mro_not_changed(self):
        field_mro = list(mongo_fields.MongoStringField.__mro__[:3])
        assert field_mro == [
            mongo_fields.MongoStringField,
            mongo_fields.EmptyStringIsNoneMixin,
            wtf_fields.StringField,
        ]


class TestMongoTelField:
    def test_tel_field_mro_not_changed(self):
        field_mro = list(mongo_fields.MongoTelField.__mro__[:4])
        assert field_mro == [
            mongo_fields.MongoTelField,
            mongo_fields.EmptyStringIsNoneMixin,
            wtf_fields.TelField,
            wtf_fields.StringField,
        ]


class TestMongoTextAreaField:
    def test_text_area_field_mro_not_changed(self):
        field_mro = list(mongo_fields.MongoTextAreaField.__mro__[:4])
        assert field_mro == [
            mongo_fields.MongoTextAreaField,
            mongo_fields.EmptyStringIsNoneMixin,
            wtf_fields.TextAreaField,
            wtf_fields.StringField,
        ]


class TestMongoURLField:
    def test_url_field_mro_not_changed(self):
        field_mro = list(mongo_fields.MongoURLField.__mro__[:4])
        assert field_mro == [
            mongo_fields.MongoURLField,
            mongo_fields.EmptyStringIsNoneMixin,
            wtf_fields.URLField,
            wtf_fields.StringField,
        ]


class TestChoices:
    """Mongoengine allows more choices formats than WTForms, all should work."""

    @pytest.mark.parametrize(
        "choices",
        [
            [1, 2],
            (1, 2),
            [(1, 1), (2, 2)],
            ((1, "1"), (2, "2")),
            [[1, "1"], [2, "2"]],
        ],
    )
    def test__number_choices(self, local_app, db, choices):
        class Pill(db.Document):
            number = db.IntField(choices=choices)

        PillForm = Pill.to_wtf_form()
        form = PillForm(MultiDict({"number": "2"}))

        assert form.validate()
        assert form.save().number == 2
        assert form.number() == (
            '<select id="number" name="number">'
            '<option value="1">1</option>'
            '<option selected value="2">2</option>'
            "</select>"
        )
        assert not PillForm(MultiDict({"number": "3"})).validate()

    def test__choices_from_wtf_options(self, local_app, db):
        """Example from the documentation."""

        class Answer(db.Document):
            agree = db.BooleanField(
                wtf_options={"choices": [("", "Not selected"), ("yes", "Positive")]}
            )

        form = Answer.to_wtf_form()(MultiDict({"agree": "yes"}))

        assert form.validate()
        assert form.agree.data is True
        assert '<option value="">Not selected</option>' in form.agree()
        assert '<option selected value="yes">Positive</option>' in form.agree()

    @pytest.mark.parametrize("field_name", ["kind", "flag"])
    def test__pairs_can_be_used_as_tuples(self, local_app, db, field_name):
        """Templates and custom widgets use choices as ``(value, label)`` pairs."""
        pairs = [("yes", "Positive"), ("no", "Negative")]

        class Model(db.Document):
            kind = db.StringField(choices=pairs)
            flag = db.BooleanField(wtf_options={"choices": pairs})

        with local_app.test_request_context("/"):
            choices = Model.to_wtf_form()()[field_name].choices

        assert choices == pairs
        assert [f"{value}={label}" for value, label in choices] == [
            "yes=Positive",
            "no=Negative",
        ]
        assert dict(choices) == dict(pairs)
        assert choices[0][1] == "Positive"

    def test__string_choices_are_not_changed(self, local_app, db):
        class Model(db.Document):
            kind = db.StringField(choices=["a", "b"])

        with local_app.test_request_context("/"):
            form = Model.to_wtf_form()(kind="b")
            assert form.kind.choices == ["a", "b"]
            assert '<option selected value="b">b</option>' in form.kind()
            assert form.validate()

    def test__render_kw_in_choices(self, local_app, db):
        class Model(db.Document):
            kind = db.StringField(choices=["a", "b"])

        options = {"kind": {"choices": [("a", "A", {"class": "red"}), ("b", "B")]}}
        with local_app.test_request_context("/"):
            FormClass = Model.to_wtf_form(fields_kwargs=options)
            if not mongo_fields.new_wtf_version:  # pragma: no cover
                pytest.skip("Not supported by installed WTForms")
            assert '<option class="red" value="a">A</option>' in FormClass().kind()

    def test__normalize_choices__keep_values_supported_by_all_versions(self):
        def get_choices():
            return ["a"]

        assert mongo_fields.normalize_choices(None) is None
        assert mongo_fields.normalize_choices(get_choices) is get_choices
        assert mongo_fields.normalize_choices({"a": "b"}) == {"a": "b"}


class TestDateTimeFormats:
    @pytest.mark.parametrize(
        "submitted",
        [
            "2026-01-02T10:00",  # Browsers omit zero seconds
            "2026-01-02T10:00:00",
            "2026-01-02T10:00:00.000",
            "2026-01-02 10:00:00",
        ],
    )
    def test__browser_formats_accepted(self, local_app, db, submitted):
        class Event(db.Document):
            at = db.DateTimeField()
            complex_at = db.ComplexDateTimeField()

        form = Event.to_wtf_form()(
            MultiDict({"at": submitted, "complex_at": submitted})
        )

        assert form.validate(), form.errors
        assert form.at.data == form.complex_at.data == datetime(2026, 1, 2, 10)

    def test__date_time_text_field__microseconds(self, local_app, db):
        """Example from the documentation."""

        class Event(db.Document):
            at = db.ComplexDateTimeField(
                wtf_field_class=mongo_fields.DateTimeTextField,
                wtf_options={"format": "%Y-%m-%d %H:%M:%S.%f"},
            )

        form = Event.to_wtf_form()(MultiDict({"at": "2026-01-02 10:00:00.123456"}))

        assert form.validate(), form.errors
        assert form.at.data.microsecond == 123456
        assert 'type="datetime"' in form.at()


class TestModelForm:
    @pytest.fixture()
    def note(self, db):
        class Note(db.Document):
            title = db.StringField()

        return Note(title="old").save()

    def test__instance__used_to_fill_not_submitted_form(self, app, note):
        with app.test_request_context("/"):
            assert type(note).to_wtf_form()(instance=note).title.data == "old"

    def test__instance__updated_by_submitted_form(self, app, note):
        with app.test_request_context("/", method="POST", data={"title": "new"}):
            form = type(note).to_wtf_form()(instance=note)
            assert form.validate_on_submit()
            form.save()

        assert [n.title for n in type(note).objects] == ["new"]

    def test__fields_kwargs__are_not_modified(self, local_app, note):
        fields_kwargs = {"title": {"wtf_field_class": wtf_fields.HiddenField}}
        for _ in range(2):
            form = type(note).to_wtf_form(fields_kwargs=fields_kwargs)()
            assert type(form.title) is wtf_fields.HiddenField


class TestNumberLimits:
    """Form field class can be replaced with the one that keeps number as a text."""

    @pytest.fixture(params=["HiddenField", "StringField", "MongoHiddenField"])
    def text_field_class(self, request):
        return getattr(wtf_fields, request.param, None) or getattr(
            mongo_fields, request.param
        )

    @pytest.mark.parametrize("number_class", ["IntField", "FloatField", "DecimalField"])
    @pytest.mark.parametrize(
        ("limits", "submitted", "is_valid"),
        [
            ({"min_value": 0}, "5", True),
            ({"min_value": 0}, "0", True),
            ({"min_value": 0}, "-1", False),
            ({"max_value": 0}, "1", False),
            ({"min_value": 1, "max_value": 10}, "7", True),
            ({"min_value": 1, "max_value": 10}, "11", False),
            ({"min_value": 0}, "", True),
            ({"min_value": 0}, "not a number", True),
        ],
    )
    def test__text_form_field(
        self, local_app, db, text_field_class, number_class, limits, submitted, is_valid
    ):
        class Item(db.Document):
            amount = getattr(db, number_class)(**limits)

        ItemForm = Item.to_wtf_form(
            fields_kwargs={"amount": {"wtf_field_class": text_field_class}}
        )
        with local_app.test_request_context("/"):
            form = ItemForm(MultiDict({"amount": submitted}))
            assert form.validate() is is_valid
            assert form.amount.data == (submitted or form.amount.data)

    def test__data_is_not_a_number(self, local_app, db):
        class ListField(wtf_fields.StringField):
            def process_formdata(self, valuelist):
                self.data = valuelist

        class Item(db.Document):
            amount = db.IntField(min_value=0)

        ItemForm = Item.to_wtf_form(
            fields_kwargs={"amount": {"wtf_field_class": ListField}}
        )
        with local_app.test_request_context("/"):
            assert ItemForm(MultiDict({"amount": "1"})).validate()

    def test__number_form_field_keeps_original_validator(self, local_app, db):
        class Item(db.Document):
            amount = db.IntField(min_value=0)

        with local_app.test_request_context("/"):
            form = Item.to_wtf_form()(MultiDict({"amount": "-1"}))
            validators = [type(validator) for validator in form.amount.validators]
            assert wtforms.validators.NumberRange in validators
            assert not form.validate()

    def test__user_validators_are_not_modified(self, local_app, db):
        validators = [wtforms.validators.NumberRange(min=3)]

        class Item(db.Document):
            amount = db.IntField()

        with local_app.test_request_context("/"):
            form = Item.to_wtf_form(
                fields_kwargs={
                    "amount": {
                        "wtf_field_class": wtf_fields.HiddenField,
                        "validators": validators,
                    }
                }
            )(MultiDict({"amount": "2"}))
            assert not form.validate()
            assert form.amount.errors == ["Number must be at least 3."]
        assert type(validators[0]) is wtforms.validators.NumberRange


class TestReplacedFormFieldClass:
    """Options generated for one form field class are not passed to another one."""

    @pytest.mark.parametrize(
        ["field_type", "submitted", "expected"],
        [
            ("DateTimeField", "2020-01-02 03:04:05", datetime(2020, 1, 2, 3, 4, 5)),
            ("DecimalField", "1.25", Decimal("1.25")),
            ("DictField", '{"a": 1}', {"a": 1}),
        ],
    )
    @pytest.mark.parametrize("by_form_argument", [True, False])
    def test__simple_text_field(
        self, local_app, db, field_type, submitted, expected, by_form_argument
    ):
        def from_json(value):
            return json.loads(value) if field_type == "DictField" else value

        class TextField(wtf_fields.StringField):
            """Does not have any special arguments."""

            def process_formdata(self, valuelist):
                self.data = from_json(valuelist[0]) if valuelist else None

        db_options = {} if by_form_argument else {"wtf_field_class": TextField}
        form_options = {"wtf_field_class": TextField} if by_form_argument else {}

        class Record(db.Document):
            value = getattr(db, field_type)(**db_options)

        RecordForm = Record.to_wtf_form(fields_kwargs={"value": form_options})
        form = RecordForm(MultiDict({"value": submitted}))
        assert type(form.value) is TextField
        assert form.validate(), form.errors
        form.save()
        assert Record.objects.get().value == expected

    @pytest.mark.parametrize(
        ["field_type", "choice"],
        [
            ("DateTimeField", datetime(2020, 1, 2)),
            ("DecimalField", Decimal("1.5")),
        ],
    )
    def test__select_field(self, local_app, db, field_type, choice):
        options = {"choices": [choice], "wtf_choices_coerce": type(choice)}
        if isinstance(choice, datetime):
            options["wtf_choices_coerce"] = lambda value: (
                value
                if isinstance(value, datetime)
                else datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
            )

        class Record(db.Document):
            value = getattr(db, field_type)(**options)

        form = Record.to_wtf_form()(MultiDict({"value": str(choice)}))
        assert isinstance(form.value, wtf_fields.SelectField)
        assert form.validate(), form.errors
        form.save()
        assert Record.objects.get().value == choice

    def test__user_option_is_never_removed(self, local_app, db):
        """Otherwise it is not possible to notice the mistake."""

        class Record(db.Document):
            value = db.DateTimeField(
                wtf_field_class=wtf_fields.StringField, wtf_options={"format": "%Y"}
            )

        with pytest.raises(TypeError, match="format"):
            Record.to_wtf_form()()

    def test__class_with_any_arguments_receives_generated_options(self, local_app, db):
        class AnyArgumentsField(wtf_fields.StringField):
            def __init__(self, **kwargs):
                self.date_format = kwargs.pop("format")
                super().__init__(**kwargs)

        class Record(db.Document):
            value = db.DateTimeField(wtf_field_class=AnyArgumentsField)

        form = Record.to_wtf_form()()
        assert form.value.date_format[0] == "%Y-%m-%d %H:%M:%S"


class TestDecimalPlaces:
    """Value should not be silently rounded by an edit form."""

    @staticmethod
    def _render(db, value=Decimal("3.14159"), **options):
        class Record(db.Document):
            value = db.DecimalField(**options)

        return Record.to_wtf_form()(None, obj=Record(value=value)).value._value()

    @pytest.mark.parametrize(
        ["precision", "expected"], [(1, "3.1"), (2, "3.14"), (5, "3.14159")]
    )
    def test__same_as_precision(self, local_app, db, precision, expected):
        assert self._render(db, precision=precision) == expected

    def test__set_by_user(self, local_app, db):
        options = {"precision": 5, "wtf_options": {"places": 3}}
        assert self._render(db, **options) == "3.142"

    def test__set_by_user_class(self, local_app, db):
        class RoundedField(wtf_fields.DecimalField):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, places=1, **kwargs)

        assert self._render(db, precision=5, wtf_field_class=RoundedField) == "3.1"

    def test__not_used_with_locale(self, local_app, db, mocker):
        """WTForms does not allow to set both options."""
        mocker.patch.object(
            wtf_fields.DecimalField, "_init_babel", create=True, return_value=None
        )
        field = db.DecimalField(precision=5, wtf_options={"use_locale": True})
        assert "places" not in field.to_wtf_field().kwargs
        assert field.to_wtf_field().kwargs["use_locale"] is True


class TestDateTimeMilliseconds:
    VALUE = datetime(2020, 1, 2, 3, 4, 5, 678912)

    def _render(self, db, form_data=None, **options):
        class Record(db.Document):
            value = db.DateTimeField(**options)

        form = Record.to_wtf_form()(form_data, obj=Record(value=self.VALUE))
        return form.value._value()

    @pytest.mark.parametrize(
        ["step", "expected"],
        [
            ("0.001", "2020-01-02 03:04:05.678"),
            (0.5, "2020-01-02 03:04:05.678"),
            ("any", "2020-01-02 03:04:05.678"),
            ("1", "2020-01-02 03:04:05"),
            (60, "2020-01-02 03:04:05"),
            ("wrong", "2020-01-02 03:04:05"),
            (None, "2020-01-02 03:04:05"),
        ],
    )
    def test__rendered_only_if_can_be_edited(self, local_app, db, step, expected):
        assert self._render(db, wtf_options={"render_kw": {"step": step}}) == expected

    @pytest.mark.parametrize(
        ["format", "expected"],
        [
            ("%Y-%m-%dT%H:%M", "2020-01-02T03:04"),
            # Milliseconds would not be accepted back
            ("%Y-%m-%dT%H:%M:%S", "2020-01-02T03:04:05"),
            (["%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"], "2020-01-02T03:04:05"),
            (["%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"], "2020-01-02T03:04:05.678"),
            ("%Y-%m-%dT%H:%M:%S.%f", "2020-01-02T03:04:05.678912"),
        ],
    )
    def test__user_format(self, local_app, db, format, expected):
        options = {"format": format, "render_kw": {"step": "0.001"}}
        assert self._render(db, wtf_options=options) == expected

    def test__no_render_kw(self, local_app, db):
        assert self._render(db, wtf_options={"render_kw": None}) == (
            "2020-01-02 03:04:05"
        )

    def test__submitted_value_is_not_changed(self, local_app, db):
        form_data = MultiDict({"value": "2020-01-02T03:04:05.1"})
        options = {"render_kw": {"step": "0.001"}}
        assert self._render(db, form_data, wtf_options=options) == form_data["value"]

    @pytest.mark.parametrize("field_class", ["DateTimeField", "ComplexDateTimeField"])
    @pytest.mark.parametrize(
        "format",
        [None, "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"],
    )
    def test__rendered_value_is_accepted(self, local_app, db, field_class, format):
        options = {"render_kw": {"step": "0.001"}}
        if format:
            options["format"] = format
        if field_class == "ComplexDateTimeField":
            del options["render_kw"]  # Already set by default

        class Record(db.Document):
            value = getattr(db, field_class)(wtf_options=options)

        RecordForm = Record.to_wtf_form()
        rendered = RecordForm(None, obj=Record(value=self.VALUE)).value._value()
        form = RecordForm(MultiDict({"value": rendered}))
        assert form.validate(), form.errors
        assert form.value.data.replace(microsecond=0) == self.VALUE.replace(
            microsecond=0
        )


class TestBooleanChoices:
    @pytest.mark.parametrize(
        "choices",
        [
            [True, False],
            [(True, "On"), (False, "Off")],
            ((False, "Off"), (True, "On")),
            [[True, "On"], [False, "Off"]],
        ],
    )
    @pytest.mark.parametrize("value", [True, False])
    def test__saved_as_boolean(self, local_app, db, choices, value):
        class Switch(db.Document):
            is_on = db.BooleanField(choices=choices)

        SwitchForm = Switch.to_wtf_form()
        form = SwitchForm(MultiDict({"is_on": str(value)}))
        assert form.validate(), form.errors
        assert form.is_on.data is value
        form.save()
        assert Switch.objects.get().is_on is value

        html = SwitchForm(None, obj=Switch.objects.get()).is_on()
        assert f'<option selected value="{value}">' in html
        assert f'<option value="{not value}">' in html

    def test__unknown_value(self, local_app, db):
        class Switch(db.Document):
            is_on = db.BooleanField(choices=[True, False])

        assert not Switch.to_wtf_form()(MultiDict({"is_on": "maybe"})).validate()

    @staticmethod
    def _get_options(html):
        """Return ``{label: (submitted value, is selected)}`` of rendered <select>."""
        return {
            label: (
                # Browser submits a label, if there is no value
                (
                    re.search('value="([^"]*)"', attributes)[1]
                    if "value=" in attributes
                    else label
                ),
                "selected" in attributes,
            )
            for attributes, label in re.findall("<option([^>]*)>([^<]*)<", html)
        }

    @pytest.fixture(params=["to_wtf_form", "model_form"])
    def make_form(self, request):
        if request.param == "to_wtf_form":
            return lambda model: model.to_wtf_form()

        def _make_form(model):
            with pytest.warns(DeprecationWarning):
                return model_form(model)

        return _make_form

    @pytest.mark.parametrize(
        ["choices", "labels"],
        [
            ([(1, "Yes"), (0, "No")], {"Yes": True, "No": False}),
            ([1, 0], {"1": True, "0": False}),
            ([None, True, False], {"None": None, "True": True, "False": False}),
            ([True, False, None], {"None": None, "True": True, "False": False}),
            (
                [(None, "?"), (True, "Yes"), (False, "No")],
                {"?": None, "Yes": True, "No": False},
            ),
        ],
    )
    def test__stored_value_is_selected_and_accepted(
        self, local_app, db, make_form, choices, labels
    ):
        class Switch(db.Document):
            is_on = db.BooleanField(choices=choices, null=True)

        SwitchForm = make_form(Switch)
        for selected, value in labels.items():
            if value is not None:  # Nothing is stored otherwise
                form = SwitchForm(None, obj=Switch(is_on=value))
                options = self._get_options(form.is_on())
                assert set(options) == set(labels)
                assert [k for k, v in options.items() if v[1]] == [selected]

            options = self._get_options(SwitchForm().is_on())
            form = SwitchForm(MultiDict({"is_on": options[selected][0]}))
            assert form.validate(), form.errors
            assert form.is_on.data is value

    @pytest.mark.parametrize("option", ["field", "wtf_options", "fields_kwargs"])
    @pytest.mark.parametrize("value", [True, False])
    def test__bool_as_coerce(self, local_app, db, option, value):
        """``bool("False")`` is `True`, so it cannot be used for submitted data."""
        choices = [(True, "On"), (False, "Off")]
        kwargs, fields_kwargs = {}, None
        if option == "field":
            kwargs = {"choices": choices, "wtf_choices_coerce": bool}
        elif option == "wtf_options":
            kwargs = {"wtf_options": {"choices": iter(choices), "coerce": bool}}
        else:
            fields_kwargs = {"is_on": {"choices": choices, "coerce": bool}}

        class Switch(db.Document):
            is_on = db.BooleanField(**kwargs)

        SwitchForm = Switch.to_wtf_form(fields_kwargs=fields_kwargs)
        options = self._get_options(SwitchForm(None, obj=Switch(is_on=value)).is_on())
        assert options["On"][1] is value
        assert options["Off"][1] is not value

        form = SwitchForm(MultiDict({"is_on": options["On" if value else "Off"][0]}))
        assert form.validate(), form.errors
        assert form.is_on.data is value

    @pytest.mark.skipif(
        mongo_fields.SelectChoice is None, reason="Requires WTForms 3.3 or newer"
    )
    def test__bool_as_coerce__choice_objects(self, local_app):
        class SwitchForm(FlaskForm):
            is_on = mongo_fields.MongoBooleanField(
                coerce=bool,
                choices=[
                    mongo_fields.SelectChoice(True, "On"),
                    mongo_fields.SelectChoice(False, "Off"),
                ],
            )

        options = self._get_options(SwitchForm(data={"is_on": False}).is_on())
        assert options == {"On": ("True", False), "Off": ("False", True)}
        form = SwitchForm(MultiDict({"is_on": "False"}))
        assert form.validate(), form.errors
        assert form.is_on.data is False

    def test__bool_as_coerce__without_boolean_choices(self, local_app, db):
        """Correct usage, should not be changed."""

        class Switch(db.Document):
            is_on = db.BooleanField(
                wtf_options={"choices": [("1", "On"), ("", "Off")], "coerce": bool}
            )

        SwitchForm = Switch.to_wtf_form()
        options = self._get_options(SwitchForm(None, obj=Switch(is_on=False)).is_on())
        assert options == {"On": ("1", False), "Off": ("", True)}
        assert SwitchForm(MultiDict({"is_on": ""})).is_on.data is False

    @pytest.mark.parametrize("coerce", [int, {True: 1, False: 0}.__getitem__])
    @pytest.mark.parametrize("value", [True, False])
    def test__coerce_without_support_of_strings(self, local_app, db, coerce, value):
        class Switch(db.Document):
            is_on = db.BooleanField(
                choices=[(True, "On"), (False, "Off")], wtf_choices_coerce=coerce
            )

        form = Switch.to_wtf_form()(None, obj=Switch(is_on=value))
        options = self._get_options(form.is_on())
        assert options["On"][1] is value
        assert options["Off"][1] is not value


def test__normalize_choices__one_time_iterator():
    choices = mongo_fields.normalize_choices(iter([(1, "one"), (2, "two")]))
    assert [tuple(choice) for choice in choices] == [(1, "one"), (2, "two")]


class TestStringChoicesWithLength:
    @pytest.mark.parametrize("limit", ["min_length", "max_length"])
    def test__select_field_is_used(self, local_app, db, limit):
        class Color(db.Document):
            name = db.StringField(choices=["red", "blue"], **{limit: 4})

        ColorForm = Color.to_wtf_form()
        assert type(ColorForm().name) is wtf_fields.SelectField
        valid, by_length = ("blue", "red") if limit == "min_length" else ("red", None)
        assert ColorForm(MultiDict({"name": valid})).validate()
        assert not ColorForm(MultiDict({"name": "green"})).validate()
        if by_length:
            assert not ColorForm(MultiDict({"name": by_length})).validate()


class TestSelectFieldQueryset:
    @pytest.fixture
    def Tag(self, db):
        class Tag(db.Document):
            name = db.StringField()

        Tag(name="first").save()
        return Tag

    @pytest.fixture(
        params=[
            mongo_fields.QuerySetSelectField,
            mongo_fields.QuerySetSelectMultipleField,
        ]
    )
    def TagForm(self, request, local_app, Tag):
        class TagForm(FlaskForm):
            tag = request.param(
                queryset=Tag.objects,
                label_attr="name",
                allow_blank=True,
                render_kw={"class": "wide", "onchange": "send()"},
            )

        return TagForm

    def test__new_documents_are_visible(self, Tag, TagForm):
        """Queryset is created once, but the form is used by many requests."""
        assert ">first</option>" in TagForm().tag()
        Tag.objects.update(set__name="renamed")
        Tag(name="second").save()

        html = TagForm().tag()
        assert ">renamed</option>" in html
        assert ">second</option>" in html
        assert ">first</option>" not in html

    def test__html_attributes_are_not_copied_to_options(self, TagForm):
        html = TagForm().tag()
        assert html.count('onchange="send()"') == 1
        assert html.count('class="wide"') == 1
        assert html.count("<option") == 2

    def test__queryset_can_be_set_later(self, local_app, Tag):
        class TagForm(FlaskForm):
            tag = mongo_fields.QuerySetSelectField()

        tag = Tag.objects.get()
        form = TagForm(MultiDict({"tag": str(tag.pk)}))
        assert form.tag() == '<select id="tag" name="tag"></select>'
        assert not form.validate()

        form.tag.queryset = Tag.objects
        form.process(MultiDict({"tag": str(tag.pk)}))
        assert form.validate()
        assert form.tag.data == tag

    @pytest.mark.parametrize(
        "field_class",
        [mongo_fields.ModelSelectField, mongo_fields.ModelSelectMultipleField],
    )
    def test__model_is_not_required_with_queryset(self, local_app, Tag, field_class):
        class TagForm(FlaskForm):
            tag = field_class(queryset=Tag.objects(name="first"), label_attr="name")

        assert ">first</option>" in TagForm().tag()


class TestSelectMultipleFieldPrimaryKey:
    """Submitted text should be compared with any type of the primary key."""

    @pytest.fixture(params=["object_id", "int", "string", "uuid", "ref", "dbref"])
    def Item(self, request, db):
        class User(db.Document):
            name = db.StringField()

            def __str__(self):
                return str(self.pk)

        fields = {
            "object_id": lambda: db.ObjectIdField(primary_key=True, default=ObjectId),
            "int": lambda: db.IntField(primary_key=True),
            "string": lambda: db.StringField(primary_key=True),
            "uuid": lambda: db.UUIDField(primary_key=True, default=uuid.uuid4),
            "ref": lambda: db.ReferenceField(document_type=User, primary_key=True),
            "dbref": lambda: db.ReferenceField(
                document_type=User, primary_key=True, dbref=True
            ),
        }
        values = {
            "int": lambda number: number,
            "string": lambda number: f"key {number}",
            "ref": lambda number: User(name=str(number)).save(),
            "dbref": lambda number: User(name=str(number)).save(),
        }

        class Item(db.Document):
            key = fields[request.param]()

        make_value = values.get(request.param)
        for number in range(3):
            Item(**({"key": make_value(number)} if make_value else {})).save(
                force_insert=True
            )
        return Item

    def test__validation(self, local_app, Item):
        class ItemForm(FlaskForm):
            items = mongo_fields.QuerySetSelectMultipleField(
                queryset=Item.objects, label_modifier=lambda item: "label"
            )

        keys = re.findall('value="([^"]+)"', ItemForm().items())
        assert len(set(keys)) == 3

        form = ItemForm(MultiDict([("items", key) for key in keys[:2]]))
        assert form.validate(), form.errors
        assert {str(item.pk) for item in form.items.data} == set(keys[:2])

        Item.objects(pk=keys[0]).delete()
        assert not ItemForm(MultiDict([("items", key) for key in keys[:2]])).validate()
        assert ItemForm(MultiDict({"items": keys[1]})).validate()


@pytest.mark.skipif(sys.version_info < (3, 14), reason="Annotations are evaluated")
class TestAnnotationsWithUnknownNames:
    """Names may be imported only for type checkers, see PEP 649."""

    def test__custom_field_class(self, local_app, db):
        class AnnotatedField(wtf_fields.StringField):
            def __init__(
                self, label=None, validators: Unknown = None, **kwargs  # noqa: F821
            ):
                super().__init__(label, validators, **kwargs)

        class AnnotatedDateField(wtf_fields.DateField):
            def __init__(self, *args: Unknown.name | None, **kwargs):  # noqa: F821
                super().__init__(*args, **kwargs)

        class Record(db.Document):
            text = db.StringField(wtf_field_class=AnnotatedField)
            date = db.DateField(wtf_field_class=AnnotatedDateField)
            number = db.DecimalField(wtf_field_class=AnnotatedField)

        form = Record.to_wtf_form()(text="value")
        assert 'value="value"' in form.text()
        assert type(form.date) is AnnotatedDateField
        assert type(form.number) is AnnotatedField


class TestTextFields:
    """Form fields, that keep structured data as a text."""

    def test__json_field(self, local_app):
        class JSONForm(FlaskForm):
            content = mongo_fields.JSONField()

        assert JSONForm().content._value() == ""
        form = JSONForm(data={"content": [1, 2]})
        assert json.loads(form.content._value()) == [1, 2]

        form = JSONForm(MultiDict({"content": "[1, 2"}))
        assert not form.validate()
        assert form.errors == {"content": ["Invalid JSON data."]}
        assert form.content._value() == "[1, 2"

        form = JSONForm(MultiDict({"content": "[1, 2]"}))
        assert form.validate()
        assert form.content.data == [1, 2]

    @pytest.mark.parametrize(
        ["submitted", "expected"], [("", None), ("text", "text"), (" ", " ")]
    )
    def test__none_string_field(self, local_app, submitted, expected):
        class TextForm(FlaskForm):
            text = mongo_fields.NoneStringField()

        assert TextForm(MultiDict({"text": submitted})).text.data == expected
        assert TextForm(MultiDict({"other": "1"})).text.data is None

    @pytest.mark.parametrize(
        ["data", "expected"],
        [(None, ""), (b"", ""), ("ünï".encode(), "ünï"), (b"\xff", "\ufffd")],
    )
    def test__binary_field(self, local_app, data, expected):
        class BinaryForm(FlaskForm):
            content = mongo_fields.BinaryField()

        assert BinaryForm(data={"content": data}).content._value() == expected


@pytest.mark.skipif(mongo_fields.Choice is None, reason="Requires WTForms 3.3 or newer")
def test__wtforms_version_is_not_parsed_for_new_releases():
    """Version of the next WTForms may be in any format, or not available at all."""
    code = (
        "import wtforms\n"
        "del wtforms.__version__\n"
        "import flask_mongoengine.wtf.fields as fields\n"
        "assert fields.new_wtf_version\n"
    )
    subprocess.run([sys.executable, "-W", "ignore", "-c", code], check=True)
