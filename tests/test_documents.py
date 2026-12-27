"""Tests for extended queryset and document methods."""

import pytest
from bson import ObjectId
from mongoengine.errors import DoesNotExist, MultipleObjectsReturned
from werkzeug.exceptions import NotFound

from flask_mongoengine import documents


@pytest.fixture
def counter(db):
    class Counter(db.Document):
        name = db.StringField(primary_key=True)
        value = db.IntField()
        history = db.ListField(field=db.IntField(), db_field="log")

    Counter(name="empty", value=0, history=[]).save()
    Counter(name="full", value=5, history=[1, 2, 3, 4, 5]).save()
    return Counter


class TestGetOr404:
    def test__get_or_404__return_document(self, counter):
        assert counter.objects.get_or_404(name="full").value == 5
        assert counter.objects(value=0).get_or_404().name == "empty"

    def test__get_or_404__abort_if_not_found(self, counter):
        with pytest.raises(NotFound):
            counter.objects.get_or_404(name="unknown")

    def test__get_or_404__use_provided_message(self, counter):
        with pytest.raises(NotFound) as error:
            counter.objects.get_or_404(name="unknown", _message_404="No such counter")
        assert error.value.description == "No such counter"

    def test__get_or_404__does_not_hide_several_documents(self, counter):
        with pytest.raises(MultipleObjectsReturned):
            counter.objects.get_or_404()

    def test__first_or_404__return_document(self, counter):
        assert counter.objects.order_by("-value").first_or_404().name == "full"

    def test__first_or_404__abort_if_not_found(self, counter):
        with pytest.raises(NotFound) as error:
            counter.objects(name="unknown").first_or_404(_message_404="Nothing here")
        assert error.value.description == "Nothing here"

    @pytest.mark.parametrize(
        ["field_name", "expected"], [("value", 0), ("history", []), ("name", "empty")]
    )
    def test__first_or_404__falsy_value_is_not_an_error(
        self, counter, field_name, expected
    ):
        queryset = counter.objects(name="empty").scalar(field_name)
        assert queryset.first_or_404() == expected


class TestPaginateField:
    """Primary key is not always named ``id``."""

    def test__queryset__custom_primary_key(self, counter):
        page = counter.objects.paginate_field("history", "full", page=1, per_page=2)
        assert list(page.items) == [1, 2]
        assert page.total == 5
        assert page.pages == 3
        assert list(page.next().items) == [3, 4]
        assert list(page.next().next().items) == [5]
        assert not page.next().next().has_next

    def test__queryset__unknown_document(self, counter):
        with pytest.raises(DoesNotExist):
            counter.objects.paginate_field("history", "unknown", page=1, per_page=2)

    def test__document__custom_primary_key(self, counter):
        document = counter.objects.get(name="full")
        page = document.paginate_field("history", page=3, per_page=2)
        assert list(page.items) == [5]
        assert list(page.prev().items) == [3, 4]
        with pytest.raises(NotFound):
            page.next()

    def test__total_from_count_field(self, db):
        """Amount can be precalculated and stored in the document."""

        class Post(db.Document):
            tags = db.ListField(field=db.StringField())
            tags_count = db.IntField()

        post = Post(tags=["a", "b", "c"], tags_count=30).save()
        assert post.paginate_field("tags", 1, 2).total == 30
        assert Post.objects.paginate_field("tags", post.pk, 1, 2).total == 30
        assert post.paginate_field("tags", 1, 2, total=4).total == 4


class TestFormFieldsNames:
    @pytest.fixture
    def Person(self, db):
        class Person(db.Document):
            first = db.StringField()
            last = db.StringField()
            age = db.IntField()

        return Person

    @pytest.mark.parametrize("container", [list, tuple, set, iter])
    def test__exclude__any_iterable(self, Person, container):
        names = Person._get_fields_names(None, container(["first", "last"]))
        assert list(names) == ["id", "age"]

    @pytest.mark.parametrize("container", [list, tuple, iter])
    def test__only__order_is_kept_and_unknown_names_are_ignored(
        self, Person, container
    ):
        names = Person._get_fields_names(container(["age", "wrong", "first"]), None)
        assert list(names) == ["age", "first"]

    def test__only__has_priority_over_exclude(self, Person):
        assert Person._get_fields_names(["age"], ["age"]) == ["age"]


@pytest.mark.parametrize(
    "base", [documents.EmbeddedDocument, documents.DynamicEmbeddedDocument]
)
def test_embedded_document__to_wtf_form(app, db, base):
    pytest.importorskip("flask_wtf")

    class Address(base):
        city = db.StringField(required=True)

    with app.test_request_context("/", method="POST", data={"city": "Haifa"}):
        form = Address.to_wtf_form()()
        assert form.validate()
        assert form.save(commit=False).city == "Haifa"


def test_to_wtf_form__aborted_without_wtforms(db, monkeypatch, caplog):
    monkeypatch.setattr("flask_mongoengine.decorators.wtf_installed", False)

    class Person(db.Document):
        name = db.StringField()

    assert Person.to_wtf_form() is None
    assert "Function 'to_wtf_form' aborted" in caplog.text


def test_objects__unknown_id(todo):
    with pytest.raises(NotFound):
        todo.objects.get_or_404(pk=ObjectId())
