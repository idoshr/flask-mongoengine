"""
Edit form, that was opened and submitted without changes, should not change a document.

This is checked in the same way as browser does it: values are read from rendered HTML
and sent back, so rendering and parsing of every field type should match each other.
"""

from datetime import date, datetime
from decimal import Decimal
from html.parser import HTMLParser

import mongoengine
import pytest
from werkzeug.datastructures import MultiDict

wtforms = pytest.importorskip("wtforms")
pytest.importorskip("flask_wtf")

from flask_mongoengine.wtf import model_form  # noqa


class Browser(HTMLParser):
    """Collects form data from HTML by the rules of HTML standard."""

    def __init__(self, html):
        super().__init__()
        self.form_data = []
        self._textarea = None
        self._select = None
        self._options = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "input":
            is_toggle = attrs.get("type") in ("checkbox", "radio")
            if not is_toggle or "checked" in attrs:
                default = "on" if is_toggle else ""
                self.form_data.append((attrs["name"], attrs.get("value", default)))
        elif tag == "textarea":
            self._textarea = [attrs["name"], ""]
        elif tag == "select":
            self._select, self._options = attrs, []
        elif tag == "option":
            # Option without a value is submitted as its label, that is never expected.
            self._options.append((attrs["value"], "selected" in attrs))

    def handle_data(self, data):
        if self._textarea is not None:
            self._textarea[1] += data

    def handle_endtag(self, tag):
        if tag == "textarea":
            name, text = self._textarea
            # The first line break is ignored by browsers.
            text = text.replace("\r\n", "\n")
            self.form_data.append((name, text[1:] if text[:1] == "\n" else text))
            self._textarea = None
        elif tag == "select":
            selected = [value for value, is_selected in self._options if is_selected]
            if not selected and "multiple" not in self._select and self._options:
                selected = [self._options[0][0]]
            self.form_data += [(self._select["name"], value) for value in selected]
            self._select = None


def submit_unchanged(app, FormClass, document):
    """Open an edit form, submit it and return stored data before and after this."""
    collection = type(document).objects
    document = document.save()
    before = collection.as_pymongo().get(pk=document.pk)
    document = collection.get(pk=document.pk)

    with app.test_request_context("/"):
        html = "".join(str(field()) for field in FormClass(None, obj=document))
        form = FormClass(MultiDict(Browser(html).form_data), obj=document)
        assert form.validate(), form.errors
        form.save()

    return before, collection.as_pymongo().get(pk=document.pk)


COMMON_CASES = [
    ("StringField", {}, ["a", " spaces ", "two\nlines", "\nempty line", "<b>&amp;"]),
    ("StringField", {"max_length": 50}, ['"quotes"', "0", "ünïcode"]),
    ("StringField", {"max_length": 5, "choices": ["a", "b"]}, ["b"]),
    ("StringField", {"min_length": 1, "choices": [("a", "A"), ("b", "B")]}, ["b"]),
    ("IntField", {}, [0, -5, 2**40, None]),
    ("IntField", {"choices": [0, 1, 2]}, [0, 2]),
    ("FloatField", {}, [0.0, 0.1, 1e-7, 1e22, None]),
    ("FloatField", {"choices": [0.5, 1.5]}, [1.5]),
    ("DecimalField", {}, [Decimal("0"), Decimal("-3.1"), Decimal("200.45"), None]),
    ("DecimalField", {"precision": 4}, [Decimal("3.1415"), Decimal("0.0001")]),
    ("DecimalField", {"precision": 6, "force_string": True}, [Decimal("3.141592")]),
    ("DecimalField", {"choices": [Decimal("1.10"), Decimal("2.5")]}, [Decimal("2.5")]),
    ("BooleanField", {}, [True, False]),
    ("BooleanField", {"default": True}, [True, False]),
    ("BooleanField", {"choices": [(True, "Yes"), (False, "No")]}, [True, False]),
    ("BooleanField", {"choices": [False, True]}, [True, False]),
    ("DateField", {}, [date(2020, 1, 2), None]),
    ("DateTimeField", {}, [datetime(2020, 1, 2, 3, 4, 5), None]),
    ("DictField", {}, [{}, {"a": 1, "b": {"c": [1, None, "ü"]}}, {"f": 1.5}]),
    ("EmailField", {}, ["a@example.com", None]),
    ("URLField", {}, ["http://example.com/?a=1&b=2", None]),
]


@pytest.mark.parametrize(["field_type", "options", "values"], COMMON_CASES)
@pytest.mark.parametrize("generator", ["to_wtf_form", "model_form"])
def test_unchanged_form__keeps_document(
    app, db, generator, field_type, options, values
):
    class Record(db.Document):
        value = getattr(db, field_type)(**options)

    if generator == "to_wtf_form":
        RecordForm = Record.to_wtf_form()
    else:
        RecordForm = model_form(Record)

    for value in values:
        before, after = submit_unchanged(app, RecordForm, Record(value=value))
        assert after == before


@pytest.mark.parametrize(
    ["field_type", "wtf_options", "value"],
    [
        ("BooleanField", None, None),
        ("ComplexDateTimeField", None, datetime(2020, 1, 2, 3, 4, 5, 678000)),
        ("ComplexDateTimeField", None, datetime(2020, 1, 2, 3, 4, 5, 7000)),
        ("ComplexDateTimeField", None, datetime(2020, 1, 2, 3, 4, 5)),
        (
            "DateTimeField",
            {"render_kw": {"step": "0.001"}},
            datetime(2020, 1, 2, 3, 4, 5, 678000),
        ),
        (
            "DateTimeField",
            {"render_kw": {"step": "any"}},
            datetime(2020, 1, 2, 3, 4, 5, 678000),
        ),
    ],
)
def test_unchanged_form__keeps_document__new_generator_only(
    app, db, field_type, wtf_options, value
):
    class Record(db.Document):
        value = getattr(db, field_type)(wtf_options=wtf_options)

    before, after = submit_unchanged(app, Record.to_wtf_form(), Record(value=value))
    assert after == before


def test_unchanged_form__keeps_document__old_generator_only(app, db):
    """Lists, references and binary data are supported only by old generator."""

    class Tag(db.Document):
        name = db.StringField()

        def __str__(self):
            return self.name

    class Address(mongoengine.EmbeddedDocument):
        city = mongoengine.StringField(max_length=20)
        floors = mongoengine.ListField(mongoengine.IntField())

    class Record(db.Document):
        words = db.ListField(field=db.StringField())
        numbers = db.SortedListField(field=db.IntField())
        levels = db.ListField(field=db.IntField(choices=[1, 2, 3]))
        tag = db.ReferenceField(document_type=Tag)
        tags = db.ListField(field=db.ReferenceField(document_type=Tag))
        address = db.EmbeddedDocumentField(document_type=Address)
        binary = db.BinaryField()

    tags = [Tag(name=name).save() for name in ("first", "second", "third")]
    record = Record(
        words=["a", "b"],
        numbers=[1, 5, 7],
        levels=[1, 3],
        tag=tags[1],
        tags=tags[:2],
        address=Address(city="Haifa", floors=[2, 4]),
        binary="ünïcode".encode(),
    )
    before, after = submit_unchanged(app, model_form(Record), record)
    assert after == before
    assert after["tags"] == [tag.pk for tag in tags[:2]]
