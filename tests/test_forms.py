import datetime
import re

import bson
import flask
import pytest
from mongoengine import NotUniqueError, queryset_manager
from werkzeug.datastructures import MultiDict

try:
    from flask_mongoengine.wtf.orm import model_form
except ImportError:
    model_form = None
wtforms = pytest.importorskip("wtforms")
pytest.importorskip("flask_wtf")


def test_binaryfield(app, db):
    with app.test_request_context("/"):

        class Binary(db.Document):
            binary = db.BinaryField()

        BinaryForm = model_form(Binary)
        form = BinaryForm(MultiDict({"binary": "1"}))
        assert form.validate()
        form.save()


def test_choices_coerce(app, db):
    with app.test_request_context("/"):
        CHOICES = ((1, "blue"), (2, "red"))

        class MyChoices(db.Document):
            pill = db.IntField(choices=CHOICES)

        MyChoicesForm = model_form(MyChoices)
        form = MyChoicesForm(MultiDict({"pill": "1"}))
        assert form.validate()
        form.save()
        assert MyChoices.objects.first().pill == 1


def test_list_choices_coerce(app, db):
    with app.test_request_context("/"):
        CHOICES = ((1, "blue"), (2, "red"))

        class MyChoices(db.Document):
            pill = db.ListField(field=db.IntField(choices=CHOICES))

        MyChoicesForm = model_form(MyChoices)
        form = MyChoicesForm(MultiDict({"pill": "1"}))
        assert form.validate()
        form.save()
        assert MyChoices.objects.first().pill[0] == 1


def test_emailfield(app, db):
    with app.test_request_context("/"):

        class Email(db.Document):
            email = db.EmailField(required=False)

        EmailForm = model_form(Email)
        form = EmailForm(instance=Email())
        assert "None" not in f"{form.email}"
        assert form.validate()

        form = EmailForm(MultiDict({"email": ""}))
        assert "None" not in f"{form.email}"
        assert form.validate()

        class Email(db.Document):
            email = db.EmailField(required=True)

        EmailForm = model_form(Email)
        form = EmailForm(MultiDict({"email": ""}))
        assert "None" not in f"{form.email}"
        assert not form.validate()


def test_model_form(app, db):
    with app.test_request_context("/"):

        class BlogPost(db.Document):
            meta = {"allow_inheritance": True}
            title = db.StringField(required=True, max_length=200)
            posted = db.DateTimeField(default=datetime.datetime.now)
            tags = db.ListField(field=db.StringField())

        class TextPost(BlogPost):
            email = db.EmailField(required=False)
            lead_paragraph = db.StringField(max_length=200)
            content = db.StringField(required=True)

        class LinkPost(BlogPost):
            url = db.StringField(required=True, max_length=200)
            interest = db.DecimalField(required=True)

        # Create a text-based post
        TextPostForm = model_form(
            TextPost, field_args={"lead_paragraph": {"textarea": True}}
        )

        form = TextPostForm(
            MultiDict(
                {"title": "Using MongoEngine", "tags": ["mongodb", "mongoengine"]}
            )
        )

        assert not form.validate()

        form = TextPostForm(
            MultiDict(
                {
                    "title": "Using MongoEngine",
                    "content": "See the tutorial",
                    "tags": ["mongodb", "mongoengine"],
                }
            )
        )

        assert form.validate()
        form.save()

        assert form.title.type == "StringField"
        assert form.content.type == "TextAreaField"
        assert form.lead_paragraph.type == "TextAreaField"

        assert BlogPost.objects.first().title == "Using MongoEngine"
        assert BlogPost.objects.count() == 1

        form = TextPostForm(
            MultiDict(
                {
                    "title": "Using Flask-MongoEngine",
                    "content": "See the tutorial",
                    "tags": ["flask", "mongodb", "mongoengine"],
                }
            )
        )

        assert form.validate()
        form.save()
        assert BlogPost.objects.count() == 2

        post = BlogPost.objects(title="Using Flask-MongoEngine").get()

        form = TextPostForm(
            MultiDict(
                {
                    "title": "Using Flask-MongoEngine",
                    "content": "See the tutorial",
                    "tags-0": "flask",
                    "tags-1": "mongodb",
                    "tags-2": "mongoengine",
                    "tags-3": "flask-mongoengine",
                }
            ),
            instance=post,
        )
        assert form.validate()
        form.save()
        post = post.reload()

        assert post.tags == ["flask", "mongodb", "mongoengine", "flask-mongoengine"]

        # Create a link post
        LinkPostForm = model_form(LinkPost)

        form = LinkPostForm(
            MultiDict(
                {
                    "title": "Using Flask-MongoEngine",
                    "url": "http://flask-mongoengine.org",
                    "interest": "0",
                }
            )
        )
        form.validate()
        assert form.validate()


def test_model_form_only(app, db):
    with app.test_request_context("/"):

        class BlogPost(db.Document):
            title = db.StringField(required=True, max_length=200)
            posted = db.DateTimeField(default=datetime.datetime.now)
            tags = db.ListField(field=db.StringField())

        BlogPost.drop_collection()

        BlogPostForm = model_form(BlogPost, only=["tags"])
        form = BlogPostForm()
        assert hasattr(form, "tags")
        assert not hasattr(form, "posted")

        BlogPostForm = model_form(BlogPost, exclude=["posted"])
        form = BlogPostForm()
        assert hasattr(form, "tags")
        assert not hasattr(form, "posted")


def test_model_form_with_custom_query_set(app, db):
    with app.test_request_context("/"):

        class Dog(db.Document):
            breed = db.StringField()

            @queryset_manager
            def large_objects(cls, queryset):
                return queryset(breed__in=["german sheppard", "wolfhound"])

        class DogOwner(db.Document):
            dog = db.ReferenceField(document_type=Dog)

        big_dogs = [Dog(breed="german sheppard"), Dog(breed="wolfhound")]
        dogs = [Dog(breed="poodle")] + big_dogs
        for dog in dogs:
            dog.save()

        BigDogForm = model_form(
            DogOwner, field_args={"dog": {"queryset": Dog.large_objects}}
        )

        form = BigDogForm(dog=big_dogs[0])
        assert form.validate()
        assert big_dogs == [d[1] for d in form.dog.iter_choices()]


def test_modelselectfield(app, db):
    with app.test_request_context("/"):

        class Dog(db.Document):
            name = db.StringField()

        class DogOwner(db.Document):
            dog = db.ReferenceField(document_type=Dog)

        DogOwnerForm = model_form(DogOwner, field_args={"dog": {"allow_blank": True}})

        dog = Dog(name="fido")
        dog.save()

        form = DogOwnerForm(dog=dog)
        assert form.validate()

        assert isinstance(form.dog.widget, wtforms.widgets.Select)
        assert not form.dog.widget.multiple

        # Validate the options - should contain a dog (selected) and a
        # blank option there should be an extra blank option.
        choices = list(form.dog)
        assert len(choices) == 2
        assert not choices[0].checked
        assert choices[0].data == "__None"
        assert choices[1].checked
        assert choices[1].data == dog.pk

        # Validate selecting one item
        form = DogOwnerForm(MultiDict({"dog": dog.id}))
        assert form.dog.data == dog

        # Validate selecting no item
        form = DogOwnerForm(MultiDict({"dog": "__None"}), dog=dog)
        assert form.dog.data is None


def test_modelselectfield_multiple(app, db):
    with app.test_request_context("/"):

        class Dog(db.Document):
            name = db.StringField()

        class DogOwner(db.Document):
            dogs = db.ListField(field=db.ReferenceField(document_type=Dog))

        DogOwnerForm = model_form(DogOwner, field_args={"dogs": {"allow_blank": True}})

        dogs = [Dog(name="fido"), Dog(name="rex")]
        for dog in dogs:
            dog.save()

        form = DogOwnerForm(dogs=dogs)
        assert form.validate()

        assert isinstance(form.dogs.widget, wtforms.widgets.Select)
        assert form.dogs.widget.multiple

        # Validate the options - both dogs should be selected and
        # there should be an extra blank option.
        choices = list(form.dogs)
        assert len(choices) == 3
        assert not choices[0].checked
        assert choices[0].data == "__None"
        assert choices[1].checked
        assert choices[1].data == dogs[0].pk
        assert choices[2].checked
        assert choices[2].data == dogs[1].pk

        # Validate selecting two items
        form = DogOwnerForm(MultiDict({"dogs": [dog.id for dog in dogs]}))
        assert form.dogs.data == dogs

        # Validate selecting none actually empties the list
        form = DogOwnerForm(MultiDict({"dogs": "__None"}), dogs=dogs)
        assert form.dogs.data is None


def test_modelselectfield_multiple_initalvalue_None(app, db):
    with app.test_request_context("/"):

        class Dog(db.Document):
            name = db.StringField()

        class DogOwner(db.Document):
            dogs = db.ListField(field=db.ReferenceField(document_type=Dog))

        DogOwnerForm = model_form(DogOwner)

        dogs = [Dog(name="fido"), Dog(name="rex")]
        for dog in dogs:
            dog.save()

        form = DogOwnerForm(dogs=None)
        assert form.validate()

        assert isinstance(form.dogs.widget, wtforms.widgets.Select)
        assert form.dogs.widget.multiple

        # Validate if both dogs are selected
        choices = list(form.dogs)
        assert len(choices) == 2
        assert not choices[0].checked
        assert not choices[1].checked


def test_modelradiofield(app, db):
    with app.test_request_context("/"):
        choices = [("male", "Male"), ("female", "Female"), ("other", "Other")]

        class Poll(db.Document):
            answer = db.StringField(choices=choices)

        PollForm = model_form(Poll, field_args={"answer": {"radio": True}})

        form = PollForm(answer=None)
        assert form.validate()

        assert form.answer.type == "RadioField"
        assert form.answer.choices == choices
        # Radio buttons are rendered in the same order and with the same labels
        assert [(option.data, option.label.text) for option in form.answer] == choices


def test_filefield(app, db):
    with app.test_request_context("/"):

        class FileUpload(db.Document):
            file = db.FileField()

        FileUploadForm = model_form(FileUpload)

        form = FileUploadForm(file=None)

        assert isinstance(form.file.widget, wtforms.widgets.FileInput)


def test_passwordfield(app, db):
    with app.test_request_context("/"):

        class User(db.Document):
            password = db.StringField()

        UserForm = model_form(User, field_args={"password": {"password": True}})
        form = UserForm(password="12345")
        assert isinstance(form.password.widget, wtforms.widgets.PasswordInput)


def test_unique_with(app, db):
    with app.test_request_context("/"):

        class Item(db.Document):
            owner_id = db.ObjectIdField(required=True)
            owner_item_id = db.StringField(required=True, unique_with="owner_id")

        Item.drop_collection()

        object_id = bson.ObjectId()
        Item(owner_id=object_id, owner_item_id="1").save()

        with pytest.raises(NotUniqueError):
            Item(owner_id=object_id, owner_item_id="1").save()

        assert 1 == Item.objects.count()


def test_sub_field_args(app, db):
    with app.test_request_context("/"):

        class TestModel(db.Document):
            lst = db.ListField(field=db.StringField())

        field_args = {
            "lst": {
                "label": "Custom Label",
                "field_args": {
                    "widget": wtforms.widgets.HiddenInput(),
                    "label": "Hidden Input",
                },
            }
        }
        CustomForm = model_form(TestModel, field_args=field_args)

        custom_form = CustomForm(obj=TestModel(lst=["Foo"]))
        list_label = flask.render_template_string(
            "{{ custom_form.lst.label }}", custom_form=custom_form
        )
        assert "Custom Label" in list_label
        assert "Hidden Input" not in list_label

        sub_label = flask.render_template_string(
            "{{ custom_form.lst }}", custom_form=custom_form
        )
        assert "Hidden Input" in sub_label


def test_modelselectfield_multiple_selected_elements_must_be_retained(app, db):
    with app.test_request_context("/"):

        class Dog(db.Document):
            name = db.StringField()

            def __unicode__(self):
                return self.name

        class DogOwner(db.Document):
            dogs = db.ListField(field=db.ReferenceField(document_type=Dog))

        DogOwnerForm = model_form(DogOwner)

        fido = Dog(name="fido").save()
        Dog(name="rex").save()

        dogOwner = DogOwner(dogs=[fido])
        form = DogOwnerForm(obj=dogOwner)
        html = form.dogs()

        m = re.search("<option selected .+?>(.*?)</option>", html)

        # Should have one selected option
        assert m is not None
        assert "fido" == m.group(1)


def test_model_form_help_text(app, db):
    with app.test_request_context("/"):

        class BlogPost(db.Document):
            title = db.StringField(
                required=True,
                help_text="Some imaginative title to set the world on fire",
            )

        post = BlogPost(title="hello world").save()

        BlogPostForm = model_form(BlogPost)
        form = BlogPostForm(instance=post)

        assert (
            form.title.description == "Some imaginative title to set the world on fire"
        )


def test_shared_field_args(app, db):
    with app.test_request_context("/"):

        class BlogPost(db.Document):
            title = db.StringField(required=True)
            content = db.StringField(required=False)

        shared_field_args = {
            "title": {"validators": [wtforms.validators.Regexp("test")]}
        }

        TitleOnlyForm = model_form(
            BlogPost, field_args=shared_field_args, exclude=["content"]
        )
        BlogPostForm = model_form(BlogPost, field_args=shared_field_args)

        # ensure shared field_args don't create duplicate validators
        title_only_form = TitleOnlyForm()
        assert len(title_only_form.title.validators) == 2

        blog_post_form = BlogPostForm()
        assert len(blog_post_form.title.validators) == 2


def test_embedded_model_form(app, db):
    with app.test_request_context("/"):

        class Content(db.EmbeddedDocument):
            text = db.StringField()
            lang = db.StringField(max_length=3)

        class Post(db.Document):
            title = db.StringField(max_length=120, required=True)
            tags = db.ListField(field=db.StringField(max_length=30))
            content = db.EmbeddedDocumentField(document_type="Content")

        PostForm = model_form(Post)
        form = PostForm()
        assert "content-text" in "%s" % form.content.text


def test_form_label_modifier(app, db):
    with app.test_request_context("/"):

        class FoodItem(db.Document):
            title = db.StringField()

        class FoodStore(db.Document):
            title = db.StringField(max_length=120, required=True)
            food_items = db.ListField(field=db.ReferenceField(document_type=FoodItem))

            def food_items_label_modifier(obj):
                return obj.title

        fruit_names = ["banana", "apple", "pear"]

        food_items = [FoodItem(title=name).save() for name in fruit_names]

        FoodStore(title="John's fruits", food_items=food_items).save()

        FoodStoreForm = model_form(FoodStore)
        form = FoodStoreForm()

        assert [obj.label.text for obj in form.food_items] == fruit_names


def test_csrf_token(app, db):
    # fixes MongoEngine/flask-mongoengine#436
    app.config["WTF_CSRF_ENABLED"] = True
    with app.test_request_context("/"):

        class DummyCSRF(wtforms.csrf.core.CSRF):
            def generate_csrf_token(self, csrf_token_field):
                return "dummytoken"

        class MyModel(db.Document):
            pass

        form = model_form(MyModel)(
            MultiDict({"csrf_token": "dummytoken"}), meta={"csrf_class": DummyCSRF}
        )
        assert "csrf_token" in form
        assert form.validate()
        form.save()


@pytest.mark.parametrize("submitted", ["not-an-object-id", "5f0c1c2b9d3e4f0011223344"])
def test_modelselectfield__unknown_id_is_validation_error(app, db, submitted):
    """Any user can submit any value, this should not be an unhandled exception."""

    class Dog(db.Document):
        name = db.StringField()

    class DogOwner(db.Document):
        dog = db.ReferenceField(document_type=Dog)
        dogs = db.ListField(field=db.ReferenceField(document_type=Dog))

    Dog(name="fido").save()
    with app.test_request_context("/"):
        form = model_form(DogOwner)(MultiDict({"dog": submitted, "dogs": submitted}))
        assert not form.validate()
        assert set(form.errors) == {"dog", "dogs"}


def test_datetimefield__is_text_input_with_any_format(app, db):
    class Event(db.Document):
        at = db.DateTimeField()

    with app.test_request_context("/"):
        form = model_form(Event)(MultiDict({"at": "2026-01-02 03:04:05"}))
        assert form.validate()
        assert form.at.data == datetime.datetime(2026, 1, 2, 3, 4, 5)
        assert 'type="datetime"' in form.at()
        assert 'value="2026-01-02 03:04:05"' in form.at()

        form = model_form(Event, field_args={"at": {"format": "%d/%m/%Y"}})(
            MultiDict({"at": "02/01/2026"})
        )
        assert form.validate()
        assert form.at.data == datetime.datetime(2026, 1, 2)


def test_numbers__zero_is_valid_limit(app, db):
    class Stock(db.Document):
        amount = db.IntField(min_value=0)

    with app.test_request_context("/"):
        StockForm = model_form(Stock)
        assert StockForm(MultiDict({"amount": "0"})).validate()
        assert not StockForm(MultiDict({"amount": "-1"})).validate()


class TestUnknownChoice:
    """Only an empty value is a blank choice, anything else should not clear data."""

    @pytest.fixture
    def owner(self, db):
        class Dog(db.Document):
            name = db.StringField()

        class DogOwner(db.Document):
            dog = db.ReferenceField(document_type=Dog)
            dogs = db.ListField(field=db.ReferenceField(document_type=Dog))

        dogs = [Dog(name="fido").save(), Dog(name="rex").save()]
        return DogOwner(dog=dogs[0], dogs=dogs).save()

    @pytest.fixture
    def OwnerForm(self, app, owner):
        blank = {"allow_blank": True}
        with app.test_request_context("/"):
            yield model_form(type(owner), field_args={"dog": blank, "dogs": blank})

    @pytest.mark.parametrize("unknown", ["garbage", " ", "5f0c1c2b9d3e4f0011223344"])
    def test__error_if_blank_allowed(self, owner, OwnerForm, unknown):
        form = OwnerForm(MultiDict({"dog": unknown, "dogs": unknown}), instance=owner)
        assert not form.validate()
        assert form.errors == {
            "dog": ["Not a valid choice"],
            "dogs": ["Not a valid choice"],
        }

    @pytest.mark.parametrize("position", [0, 1])
    def test__multiple__one_incorrect_id(self, owner, OwnerForm, position):
        submitted = [str(owner.dogs[0].id)]
        submitted.insert(position, "garbage")
        form = OwnerForm(MultiDict({"dogs": submitted}), instance=owner)
        assert not form.validate()
        assert set(form.errors) == {"dogs"}

    @pytest.mark.parametrize("position", [0, 1])
    def test__multiple__one_unknown_id(self, owner, OwnerForm, position):
        """Correct, but already deleted document. Known one is still selected."""
        dog = owner.dogs[0]
        submitted = [str(dog.id)]
        submitted.insert(position, "5f0c1c2b9d3e4f0011223344")
        form = OwnerForm(MultiDict({"dogs": submitted}), instance=owner)
        assert not form.validate()
        assert form.errors == {"dogs": ["Not a valid choice"]}
        assert form.dogs.data == [dog]

    def test__multiple__same_id_in_different_formats(self, owner, OwnerForm):
        dog_id = str(owner.dogs[0].id)
        form = OwnerForm(MultiDict({"dogs": [dog_id, dog_id.upper(), ""]}))
        assert form.validate()
        assert form.dogs.data == [owner.dogs[0]]

    def test__multiple__error_is_not_cleared_by_optional_validator(
        self, owner, OwnerForm
    ):
        form = OwnerForm(MultiDict({"dogs": ["", "garbage"]}), instance=owner)
        assert not form.validate()

    def test__multiple__empty_queryset(self, owner, OwnerForm):
        submitted = str(owner.dogs[0].id)
        type(owner.dog).drop_collection()
        form = OwnerForm(MultiDict({"dogs": submitted}), instance=owner)
        assert not form.validate()

    @pytest.mark.parametrize("blank", ["", "__None"])
    def test__blank_value_clears_data(self, owner, OwnerForm, blank):
        form = OwnerForm(MultiDict({"dog": blank, "dogs": blank}), instance=owner)
        assert form.validate()
        assert form.dog.data is None
        assert form.dogs.data is None

    def test__error_does_not_affect_next_processing(self, owner, OwnerForm):
        form = OwnerForm(MultiDict({"dog": "garbage", "dogs": "garbage"}))
        assert not form.validate()
        dog_id = str(owner.dog.id)
        form.process(MultiDict({"dog": dog_id, "dogs": dog_id}))
        assert form.validate()
        assert form.dog.data == owner.dog
        assert form.dogs.data == [owner.dog]

    def test__not_an_integer_primary_key(self, app, db):
        class Room(db.Document):
            number = db.IntField(primary_key=True)

        class Guest(db.Document):
            room = db.ReferenceField(document_type=Room)

        Room(number=1).save()
        with app.test_request_context("/"):
            GuestForm = model_form(Guest, field_args={"room": {"allow_blank": True}})
            form = GuestForm(MultiDict({"room": "first"}))
            assert not form.validate()
            assert form.errors == {"room": ["Not a valid choice"]}
            assert GuestForm(MultiDict({"room": "1"})).validate()

    def test__multiple__custom_primary_key(self, app, db):
        class Room(db.Document):
            number = db.IntField(primary_key=True)

        class Hotel(db.Document):
            rooms = db.ListField(field=db.ReferenceField(document_type=Room))

        rooms = [Room(number=number).save() for number in (1, 2, 3)]
        with app.test_request_context("/"):
            HotelForm = model_form(Hotel)
            form = HotelForm(MultiDict({"rooms": ["1", "03"]}))
            assert form.validate()
            assert form.rooms.data == [rooms[0], rooms[2]]
            assert not HotelForm(MultiDict({"rooms": ["1", "4"]})).validate()


@pytest.mark.parametrize("value", [True, False])
@pytest.mark.parametrize("radio", [True, False])
def test_boolean_choices(app, db, value, radio):
    """Any not empty string, "False" included, was saved as `True`."""

    class Switch(db.Document):
        is_on = db.BooleanField(choices=[(True, "On"), (False, "Off")])

    with app.test_request_context("/"):
        SwitchForm = model_form(Switch, field_args={"is_on": {"radio": radio}})
        form = SwitchForm(MultiDict({"is_on": str(value)}))
        assert form.validate()
        assert form.save().is_on is value
        assert f'value="{not value}"' in str(form.is_on())


@pytest.mark.parametrize("field_type", [None, "ObjectIdField", "PointField"])
def test_list_of_unsupported_values__is_skipped(app, db, field_type):
    """Such field is not a reason to fail for the whole form."""

    class Record(db.Document):
        title = db.StringField()
        values = db.ListField(field=field_type and getattr(db, field_type)())

    with app.test_request_context("/"):
        form = model_form(Record)(MultiDict({"title": "text"}))
        assert "values" not in form
        assert form.validate()
        assert form.save().title == "text"


def test_model_form_exclude__any_iterable(app, db):
    class Person(db.Document):
        first = db.StringField()
        last = db.StringField()
        age = db.IntField()

    with app.test_request_context("/"):
        for container in (list, tuple, set, iter):
            form = model_form(Person, exclude=container(["first", "last"]))()
            assert [field.name for field in form] == ["age"]


def test_model_fields__not_a_document():
    from flask_mongoengine.wtf.orm import model_fields

    with pytest.raises(TypeError, match="must be a mongoengine Document"):
        model_fields(dict)


def test_dict_field(app, db):
    class Record(db.Document):
        data = db.DictField()

    with app.test_request_context("/"):
        RecordForm = model_form(Record)
        assert RecordForm(MultiDict({"data": '{"a": 1}'})).save().data == {"a": 1}
        for submitted, error in (
            ("[1]", "Not a valid dictionary."),
            ("{", "Invalid JSON data."),
        ):
            form = RecordForm(MultiDict({"data": submitted}))
            assert not form.validate()
            assert form.errors == {"data": [error]}
