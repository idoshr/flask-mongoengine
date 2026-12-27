"""Integration tests for new WTForms generation in Flask-Mongoengine 2.0."""

import json
from datetime import datetime
from enum import Enum

import pytest
from bson.json_util import RELAXED_JSON_OPTIONS
from markupsafe import Markup
from werkzeug.datastructures import MultiDict

wtforms = pytest.importorskip("wtforms")
from wtforms import fields as wtf_fields  # noqa
from wtforms import widgets as wtf_widgets  # noqa

from flask_mongoengine.wtf import fields as mongo_fields  # noqa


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
        ("no", False),
        ("N", False),
        ("n", False),
        ("false", False),
        ("False", False),
        (False, False),
        ("yes", True),
        ("y", True),
        ("true", True),
        (True, True),
    ],
)
def test_coerce_boolean__return_correct_value(value, expected_value):
    assert mongo_fields.coerce_boolean(value) == expected_value


def test_coerce_boolean__raise_on_unexpected_value():
    with pytest.raises(ValueError) as error:
        mongo_fields.coerce_boolean("some")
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
