"""
Useful form fields for use with the mongoengine.
"""

__all__ = [
    "ModelSelectField",
    "QuerySetSelectField",
]
from datetime import datetime
from decimal import Decimal, InvalidOperation
from types import SimpleNamespace
from typing import Callable, Optional, SupportsFloat

import wtforms
from flask import json
from mongoengine.errors import ValidationError as MongoValidationError
from mongoengine.queryset import DoesNotExist
from wtforms import fields as wtf_fields
from wtforms import validators as wtf_validators
from wtforms import widgets as wtf_widgets

try:
    # WTForms >= 3.3.0, where raw tuples are deprecated (removed in 3.4/4.0).
    from wtforms.fields.choices import Choice, SelectChoice
except ImportError:  # pragma: no cover
    Choice = None
    SelectChoice = None

# WTForms >= 3.1.0, where choices have `render_kw`. Version is checked only for already
# released WTForms, the format of the next ones may be any.
new_wtf_version = Choice is not None or (
    [int(number) for number in wtforms.__version__.split(".")[:2]] >= [3, 1]
)


if SelectChoice is not None:

    class _TupleChoice(tuple, SelectChoice):
        """
        :class:`wtforms.fields.SelectChoice`, that is still a tuple provided by user.

        Keeps working any code that expects ``(value, label)`` pairs in field choices,
        like ``{% for value, label in form.field.choices %}`` in templates.
        """

        def __new__(cls, value, label=None, render_kw=None, optgroup=None):
            items = (value, label) if render_kw is None else (value, label, render_kw)
            return super().__new__(cls, items)

        def __init__(self, value, label=None, render_kw=None, optgroup=None):
            SelectChoice.__init__(self, value, label, render_kw or {}, optgroup)


def _is_boolean_choice(choice) -> bool:
    """Check that value of the ``choice``, in any supported format, is boolean."""
    if isinstance(choice, (list, tuple)):
        choice = choice[0] if choice else None
    elif SelectChoice is not None and isinstance(choice, SelectChoice):
        choice = choice.value
    return isinstance(choice, bool)


def _is_string_supported(value: bool, coerce: Callable) -> bool:
    """Check that ``coerce`` returns the same for ``value`` and its text."""
    try:
        return coerce(str(value)) == coerce(value)
    except Exception:  # Any function defined by user
        return False


def _stringify_boolean_choices(choices: list, coerce: Callable) -> list:
    """
    Return ``choices`` with boolean values replaced by strings, if this is possible.

    WTForms before 3.3.0 renders `True` as ``<option value>`` and `False` as
    ``<option>``, so browser submits an empty string or a label instead of them.
    """
    stringified = []
    is_plain_value_changed = False
    for choice in choices:
        if _is_boolean_choice(choice):
            is_plain = isinstance(choice, bool)
            value, *other = (choice, str(choice)) if is_plain else choice
            if _is_string_supported(value, coerce):
                choice = (str(value), *other)
                is_plain_value_changed = is_plain_value_changed or is_plain
        stringified.append(choice)

    if is_plain_value_changed:
        # WTForms checks only the first choice, to find out the format of all of them.
        return [
            choice if isinstance(choice, (list, tuple)) else (choice, choice)
            for choice in stringified
        ]
    return stringified


def normalize_choices(choices, coerce: Callable = str):
    """
    Convert list-like ``choices`` to the format expected by installed WTForms version.

    Mongoengine allows ``choices`` to be any iterable of plain values, or of
    ``(value, label)`` pairs. WTForms before 3.3.0 accepted the same input, newer
    versions require :class:`wtforms.fields.SelectChoice` objects instead of pairs, and
    fail on plain values that are not strings.

    Pairs are still tuples after conversion, so they can be compared and unpacked.
    Strings, and callable, dictionary or `None` instead of a list, are not changed. Same
    for any value on WTForms before 3.3.0, except boolean ones.

    :param coerce: Function of the form field, that converts submitted value.
    """
    if choices is None or callable(choices) or isinstance(choices, dict):
        return choices

    if SelectChoice is None:
        return _stringify_boolean_choices(list(choices), coerce)

    normalized = []
    for choice in choices:
        if isinstance(choice, (SelectChoice, Choice, str)):
            normalized.append(choice)
        elif isinstance(choice, (list, tuple)):
            normalized.append(_TupleChoice(*choice))
        else:
            normalized.append(SelectChoice(value=choice, label=choice))
    return normalized


def normalize_choices_options(options: dict) -> dict:
    """
    Return select field ``options`` with ``choices`` and ``coerce``, that work together.

    :class:`bool` is not able to convert submitted value of boolean choice, because
    ``bool("False")`` is `True`. It is replaced by :func:`coerce_boolean`.
    """
    choices, coerce = options["choices"], options.get("coerce", str)
    if not (choices is None or callable(choices) or isinstance(choices, dict)):
        choices = list(choices)
        if coerce is bool and any(_is_boolean_choice(choice) for choice in choices):
            options = {**options, "coerce": coerce_boolean}
            coerce = coerce_boolean

    return {**options, "choices": normalize_choices(choices, coerce)}


def _make_choice(value, label, selected, render_kw):
    """Build :func:`iter_choices` item in format expected by installed WTForms."""
    if Choice is not None:
        return Choice(value, label, selected, render_kw)
    if new_wtf_version:
        return value, label, selected, render_kw
    return value, label, selected


class TextNumberRange(wtf_validators.NumberRange):
    """
    :class:`wtforms.validators.NumberRange` for form fields, that keep number as a text.

    Original validator raises :class:`TypeError` on data of, for example,
    :class:`wtforms.fields.HiddenField`. Data that is not a number is ignored.
    """

    def __call__(self, form, field):
        if isinstance(field.data, str):
            try:
                number = Decimal(field.data)
            except InvalidOperation:
                return
            field = SimpleNamespace(data=number, gettext=field.gettext)
        elif field.data is not None and not isinstance(field.data, SupportsFloat):
            return

        super().__call__(form, field)


def normalize_number_range(field_class, validators):
    """
    Return ``validators`` that can be used with data of the given form ``field_class``.

    :class:`wtforms.validators.NumberRange` is replaced by :class:`TextNumberRange`,
    if ``field_class`` is not one of the WTForms number fields.
    """
    number_fields = (
        wtf_fields.IntegerField,
        wtf_fields.DecimalField,
        wtf_fields.FloatField,
    )
    if isinstance(field_class, type) and issubclass(field_class, number_fields):
        return validators

    return [
        (
            TextNumberRange(validator.min, validator.max, validator.message)
            if type(validator) is wtf_validators.NumberRange
            else validator
        )
        for validator in validators or []
    ]


def coerce_boolean(value: Optional[str]) -> Optional[bool]:
    """Transform SelectField boolean value from string and in reverse direction."""
    try:
        value = value.lower()
    except AttributeError:
        pass

    # Numbers: BooleanField accepts them in choices, as `1 == True` and `0 == False`.
    if value is None or value in {"", "none", "null"}:
        return None
    elif value in {False, "0", "no", "n", "false"}:
        return False
    elif value in {True, "1", "yes", "y", "true"}:
        return True
    else:
        raise ValueError("Unexpected string value.")


# noinspection PyAttributeOutsideInit,PyAbstractClass
class QuerySetSelectField(wtf_fields.SelectFieldBase):
    """
    Given a QuerySet either at initialization or inside a view, will display a
    select drop-down field of choices. The `data` property actually will
    store/keep an ORM model instance, not the ID. Submitting a choice which is
    not in the queryset will result in a validation error.

    Specifying `label_attr` in the constructor will use that property of the
    model instance for display in the list, else the model object's `__str__`
    or `__unicode__` will be used.

    If `allow_blank` is set to `True`, then a blank choice will be added to the
    top of the list. Selecting this choice will result in the `data` property
    being `None`.  The label for the blank choice can be set by specifying the
    `blank_text` parameter.
    """

    widget = wtf_widgets.Select()

    # Something was selected, but it does not exist in the queryset. Without this
    # flag it looks the same as a blank choice, because data is `None` in both cases.
    _is_unknown_choice = False

    def __init__(
        self,
        label="",
        validators=None,
        queryset=None,
        label_attr="",
        allow_blank=False,
        blank_text="---",
        label_modifier=None,
        **kwargs,
    ):
        """Init docstring placeholder."""

        super(QuerySetSelectField, self).__init__(label, validators, **kwargs)
        self.label_attr = label_attr
        self.allow_blank = allow_blank
        self.blank_text = blank_text
        self.label_modifier = label_modifier
        # Queryset caches its results, and the same object is used by all instances of
        # the form. Without a copy, changes in the database will not be ever visible.
        self.queryset = queryset if queryset is None else queryset.clone()

    def iter_choices(self):
        """
        Provides data for choice widget rendering. Must return a sequence or
        iterable of (value, label, selected) tuples.
        """
        if self.allow_blank:
            yield _make_choice("__None", self.blank_text, self.data is None, {})

        if self.queryset is None:
            return

        self.queryset.rewind()
        for obj in self.queryset:
            label = (
                self.label_modifier(obj)
                if self.label_modifier
                else (self.label_attr and getattr(obj, self.label_attr) or obj)
            )

            if isinstance(self.data, list):
                selected = obj in self.data
            else:
                selected = self._is_selected(obj)
            # Not `self.render_kw`, these are attributes of the <select> itself.
            yield _make_choice(obj.pk, label, selected, {})

    def process_formdata(self, valuelist):
        """
        Process data received over the wire from a form.

        This will be called during form construction with data supplied
        through the `formdata` argument.

        :param valuelist: A list of strings to process.
        """
        self._is_unknown_choice = False
        if not valuelist or valuelist[0] == "__None" or self.queryset is None:
            self.data = None
            return

        try:
            obj = self.queryset.get(pk=valuelist[0])
            self.data = obj
        except (DoesNotExist, MongoValidationError, ValueError):
            # MongoValidationError, ValueError: submitted value cannot be a primary key
            # at all.
            self.data = None
            self._is_unknown_choice = valuelist[0] != ""

    def pre_validate(self, form):
        """
        Field-level validation. Runs before any other validators.

        :param form: The form the field belongs to.
        """
        if self._is_unknown_choice:
            # StopValidation: other validators should not accept this as a blank value.
            raise wtf_validators.StopValidation(self.gettext("Not a valid choice"))

        if (not self.allow_blank or self.data is not None) and not self.data:
            raise wtf_validators.ValidationError(self.gettext("Not a valid choice"))

    def _is_selected(self, item):
        return item == self.data


# noinspection PyAttributeOutsideInit,PyAbstractClass
class QuerySetSelectMultipleField(QuerySetSelectField):
    """Same as :class:`QuerySetSelectField` but with multiselect options."""

    widget = wtf_widgets.Select(multiple=True)

    def __init__(
        self,
        label="",
        validators=None,
        queryset=None,
        label_attr="",
        allow_blank=False,
        blank_text="---",
        **kwargs,
    ):
        super(QuerySetSelectMultipleField, self).__init__(
            label, validators, queryset, label_attr, allow_blank, blank_text, **kwargs
        )

    def process_formdata(self, valuelist):
        """
        Process data received over the wire from a form.

        This will be called during form construction with data supplied
        through the `formdata` argument.

        :param valuelist: A list of strings to process.
        """

        self._is_unknown_choice = False
        if not valuelist or valuelist[0] == "__None" or self.queryset is None:
            self.data = None
            return

        valuelist = [value for value in valuelist if value != ""]
        self.queryset.rewind()
        try:
            self.data = list(self.queryset(pk__in=valuelist)) or None
        except (MongoValidationError, ValueError):
            # At least one of submitted values cannot be a primary key at all.
            self.data = None
            self._is_unknown_choice = True
            return

        document_class = self.queryset._document
        pk_field = document_class._fields[document_class._meta["id_field"]]
        # Database values: python value of a reference may be a document, or DBRef.
        submitted = {str(pk_field.to_mongo(value)) for value in valuelist}
        self._is_unknown_choice = not submitted.issubset(
            str(pk_field.to_mongo(document.pk)) for document in self.data or []
        )

    def _is_selected(self, item):
        return item in self.data if self.data else False


# noinspection PyAttributeOutsideInit,PyAbstractClass
class ModelSelectField(QuerySetSelectField):
    """
    Like a QuerySetSelectField, except takes a model class instead of a
    queryset and lists everything in it.
    """

    def __init__(self, label="", validators=None, model=None, **kwargs):
        if "queryset" not in kwargs:
            kwargs["queryset"] = model.objects
        super(ModelSelectField, self).__init__(label, validators, **kwargs)


# noinspection PyAttributeOutsideInit,PyAbstractClass
class ModelSelectMultipleField(QuerySetSelectMultipleField):
    """
    Allows multiple select
    """

    def __init__(self, label="", validators=None, model=None, **kwargs):
        if "queryset" not in kwargs:
            kwargs["queryset"] = model.objects
        super(ModelSelectMultipleField, self).__init__(label, validators, **kwargs)


# noinspection PyAttributeOutsideInit,PyAbstractClass
class JSONField(wtf_fields.TextAreaField):
    """Special version fo :class:`wtforms.fields.TextAreaField`."""

    def _value(self):
        # TODO: Investigate why raw mentioned.
        if self.raw_data:
            return self.raw_data[0]
        else:
            return self.data and json.dumps(self.data) or ""

    def process_formdata(self, valuelist):
        """
        Process data received over the wire from a form.

        This will be called during form construction with data supplied
        through the `formdata` argument.

        :param valuelist: A list of strings to process.
        """
        if valuelist:
            try:
                self.data = json.loads(valuelist[0])
            except ValueError as error:
                raise ValueError(self.gettext("Invalid JSON data.")) from error


class DictField(JSONField):
    """
    Special version fo :class:`JSONField` to be generated for
    :class:`flask_mongoengine.db_fields.DictField`.

    Used in generator before flask_mongoengine version 2.0
    """

    def process_formdata(self, valuelist):
        """
        Process data received over the wire from a form.

        This will be called during form construction with data supplied
        through the `formdata` argument.

        :param valuelist: A list of strings to process.
        """
        super(DictField, self).process_formdata(valuelist)
        if valuelist and not isinstance(self.data, dict):
            raise ValueError(self.gettext("Not a valid dictionary."))


# noinspection PyAttributeOutsideInit
class NoneStringField(wtf_fields.StringField):
    """
    Custom StringField that counts "" as None
    """

    def process_formdata(self, valuelist):
        """
        Process data received over the wire from a form.

        This will be called during form construction with data supplied
        through the `formdata` argument.

        :param valuelist: A list of strings to process.
        """
        if valuelist:
            self.data = valuelist[0]
        if self.data == "":
            self.data = None


# noinspection PyAttributeOutsideInit
class BinaryField(wtf_fields.TextAreaField):
    """
    Custom TextAreaField that converts its value with binary_type.
    """

    def _value(self):
        """Show the same text that was submitted, not a python bytes literal."""
        if isinstance(self.data, bytes):
            return self.data.decode("utf-8", errors="replace")
        return super()._value()

    def process_formdata(self, valuelist):
        """
        Process data received over the wire from a form.

        This will be called during form construction with data supplied
        through the `formdata` argument.

        :param valuelist: A list of strings to process.
        """
        if valuelist:
            self.data = bytes(valuelist[0], "utf-8")


# noinspection PyUnresolvedReferences,PyAttributeOutsideInit
class EmptyStringIsNoneMixin:
    """
    Special mixin to ignore empty strings **before** parent class processing.

    Unlike old :class:`NoneStringField` we do it before parent class call, this allows
    us to reuse this mixin in many more cases without errors.
    """

    def process_formdata(self, valuelist):
        """
        Ignores empty string and calls parent :func:`process_formdata` if data present.

        :param valuelist: A list of strings to process.
        """
        if not valuelist or valuelist[0] == "":
            self.data = None
        else:
            super().process_formdata(valuelist)


class MongoBooleanField(wtf_fields.SelectField):
    """Mongo SelectField field for BooleanFields, that correctly coerce values."""

    def __init__(
        self,
        label=None,
        validators=None,
        coerce=None,
        choices=None,
        validate_choice=True,
        **kwargs,
    ):
        """
        Replaces defaults of :class:`wtforms.fields.SelectField` with for Boolean values.

        Fully compatible with :class:`wtforms.fields.SelectField` and have same parameters.


        """
        if coerce is None:
            coerce = coerce_boolean
        if choices is None:
            choices = [("", "---"), ("yes", "yes"), ("no", "no")]

        super().__init__(
            label=label,
            validators=validators,
            validate_choice=validate_choice,
            **normalize_choices_options({"choices": choices, "coerce": coerce}),
            **kwargs,
        )


class MongoEmailField(EmptyStringIsNoneMixin, wtf_fields.EmailField):
    """
    Regular :class:`wtforms.fields.EmailField`, that transform empty string to `None`.
    """

    pass


class MongoHiddenField(EmptyStringIsNoneMixin, wtf_fields.HiddenField):
    """
    Regular :class:`wtforms.fields.HiddenField`, that transform empty string to `None`.
    """

    pass


class MongoPasswordField(EmptyStringIsNoneMixin, wtf_fields.PasswordField):
    """
    Regular :class:`wtforms.fields.PasswordField`, that transform empty string to `None`.
    """

    pass


class MongoSearchField(EmptyStringIsNoneMixin, wtf_fields.SearchField):
    """
    Regular :class:`wtforms.fields.SearchField`, that transform empty string to `None`.
    """

    pass


class MongoStringField(EmptyStringIsNoneMixin, wtf_fields.StringField):
    """
    Regular :class:`wtforms.fields.StringField`, that transform empty string to `None`.
    """

    pass


class MongoTelField(EmptyStringIsNoneMixin, wtf_fields.TelField):
    """
    Regular :class:`wtforms.fields.TelField`, that transform empty string to `None`.
    """

    pass


class MongoTextAreaField(EmptyStringIsNoneMixin, wtf_fields.TextAreaField):
    """
    Regular :class:`wtforms.fields.TextAreaField`, that transform empty string to `None`.
    """

    pass


class MongoURLField(EmptyStringIsNoneMixin, wtf_fields.URLField):
    """
    Regular :class:`wtforms.fields.URLField`, that transform empty string to `None`.
    """

    pass


class MongoFloatField(wtf_fields.FloatField):
    """
    Regular :class:`wtforms.fields.FloatField`, with widget replaced to
    :class:`wtforms.widgets.NumberInput`.
    """

    widget = wtf_widgets.NumberInput(step="any")


class MongoDateTimeLocalField(wtf_fields.DateTimeLocalField):
    """
    Regular :class:`wtforms.fields.DateTimeLocalField`, that keeps milliseconds.

    Milliseconds are rendered only if user is able to edit them, i.e. ``step``
    attribute of the input is less than a second, and one of the field formats accepts
    them. More precise value is not supported by browsers.
    """

    def _is_milliseconds_required(self) -> bool:
        step = (self.render_kw or {}).get("step")
        try:
            return step == "any" or float(step) < 1
        except (TypeError, ValueError):
            return False

    def _is_accepted(self, value: str) -> bool:
        """Check that ``value`` can be submitted back."""
        for format in self.strptime_format:
            try:
                datetime.strptime(value, format)
                return True
            except ValueError:
                pass
        return False

    def _value(self):
        """Add milliseconds to stored data, but do not change submitted one."""
        value = super()._value()
        if (
            self.raw_data
            or not getattr(self.data, "microsecond", 0)
            or not self.format[0].endswith(":%S")
            or not self._is_milliseconds_required()
        ):
            return value
        precise_value = f"{value}.{self.data.microsecond // 1000:03d}"
        return precise_value if self._is_accepted(precise_value) else value


class _DateTimeTextInput(wtf_widgets.DateTimeLocalInput):
    """Renders the same HTML as :class:`wtforms.widgets.DateTimeInput`."""

    input_type = "datetime"


class DateTimeTextField(wtf_fields.DateTimeLocalField):
    """
    Drop-in replacement for :class:`wtforms.fields.DateTimeField`.

    Original class is deprecated in WTForms 3.3 and will be removed in WTForms 3.4.
    This one keeps its behaviour: browsers show it as regular text input, so any
    date and time :attr:`format` can be used, microseconds included.
    """

    widget = _DateTimeTextInput()

    def __init__(
        self, label=None, validators=None, format="%Y-%m-%d %H:%M:%S", **kwargs
    ):
        """Same parameters and defaults as :class:`wtforms.fields.DateTimeField`."""
        super().__init__(label, validators, format=format, **kwargs)


class MongoDictField(MongoTextAreaField):
    """Form field to handle JSON in :class:`~flask_mongoengine.db_fields.DictField`."""

    def __init__(
        self,
        json_encoder: Optional[Callable] = None,
        json_encoder_kwargs: Optional[dict] = None,
        json_decoder: Optional[Callable] = None,
        json_decoder_kwargs: Optional[dict] = None,
        null: Optional[bool] = None,
        *args,
        **kwargs,
    ):
        """
        Special WTForms field for :class:`~flask_mongoengine.db_fields.DictField`

        Configuration available with providing :attr:`wtf_options` on
        :class:`~flask_mongoengine.db_fields.DictField` initialization.

        :param json_encoder: Any function, capable to transform dict to string, by
            default :func:`json.dumps`
        :param json_encoder_kwargs: Any dictionary with parameters to
            :func:`json_encoder`, by default: `{"indent":4}`
        :param json_decoder: Any function, capable to transform string to dict, by
            default :func:`json.loads`
        :param json_decoder_kwargs: Any dictionary with parameters to
            :func:`json_decoder`, by default: `{}`
        """

        self.json_encoder = json_encoder or json.dumps
        self.json_encoder_kwargs = json_encoder_kwargs or {"indent": 4}
        self.json_decoder = json_decoder or json.loads
        self.json_decoder_kwargs = json_decoder_kwargs or {}
        self.data = None
        self.null = null
        super().__init__(*args, **kwargs)
        try:
            self._default = self.default()
        except TypeError:
            self._default = self.default
        if isinstance(self._default, dict):
            self._default = self.json_encoder(self._default, **self.json_encoder_kwargs)

    def _parse_json_data(self):
        """Tries to load JSON data with python internal JSON library."""
        try:
            self.data = self.json_decoder(self.data, **self.json_decoder_kwargs)
        except ValueError as error:
            raise wtf_validators.ValidationError(
                self.gettext(f"Cannot load data: {error}")
            ) from error

    def _ensure_data_is_dict(self):
        """Ensures that saved data is dict, not a list or other valid parsed JSON."""
        if not isinstance(self.data, dict):
            raise wtf_validators.ValidationError(
                self.gettext("Not a valid dictionary (list input detected).")
            )

    def process_formdata(self, valuelist):
        """Process text form data to dictionary or raise JSONDecodeError."""
        super().process_formdata(valuelist)
        if self.data is not None:
            self._parse_json_data()
            self._ensure_data_is_dict()

    def _value(self):
        """Show existing data as pretty-formatted, or show raw data/empty dict."""
        if self.data is not None:
            return (
                self.json_encoder(self.data, **self.json_encoder_kwargs)
                if isinstance(self.data, dict)
                else self.data
            )
        return self._default if self._default is not None and not self.null else ""
