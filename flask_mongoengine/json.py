"""Flask application JSON extension functions."""

import functools
import inspect
from functools import lru_cache

from bson import DBRef, ObjectId, json_util
from flask import Flask
from mongoengine.base import BaseDocument
from mongoengine.queryset.base import BaseQuerySet
from pymongo.command_cursor import CommandCursor
from werkzeug.utils import cached_property

# BaseQuerySet covers both QuerySet and QuerySetNoCache.
_MONGO_TYPES = (BaseDocument, BaseQuerySet, CommandCursor, DBRef, ObjectId)


@lru_cache(maxsize=1)
def use_json_provider() -> bool:
    """Split Flask before 2.2.0 and after, to use/not use JSON provider approach."""
    # Feature detection, as `flask.__version__` will be removed in Flask 3.2.
    return hasattr(Flask, "json_provider_class")


# noinspection PyProtectedMember
def _convert_mongo_objects(obj):
    """Convert objects, related to Mongo database to JSON."""
    converted = None
    if isinstance(obj, BaseDocument):
        converted = json_util._json_convert(obj.to_mongo())
    elif isinstance(obj, BaseQuerySet):
        converted = json_util._json_convert(obj.as_pymongo())
    elif isinstance(obj, CommandCursor):
        converted = json_util._json_convert(obj)
    elif isinstance(obj, DBRef):
        converted = obj.id
    elif isinstance(obj, ObjectId):
        converted = obj.__str__()
    return converted


def _make_encoder(superclass):
    """Extend Flask JSON Encoder 'default' method with support of Mongo objects."""
    import warnings

    warnings.warn(
        (
            "JSONEncoder/JSONDecoder are deprecated in Flask 2.2 and will be removed "
            "in Flask 2.3."
        ),
        DeprecationWarning,
        stacklevel=2,
    )

    class MongoEngineJSONEncoder(superclass):
        """
        A JSONEncoder which provides serialization of MongoEngine
        documents and queryset objects.
        """

        def default(self, obj):
            """Extend JSONEncoder default method, with Mongo objects."""
            if isinstance(obj, _MONGO_TYPES):
                return _convert_mongo_objects(obj)
            return super().default(obj)

    return MongoEngineJSONEncoder


def _extend_default(parent_default):
    """Extend 'default' function of Flask Provider with support of Mongo objects."""

    def default(obj):
        """Extend JSONProvider default function, with Mongo objects."""
        if isinstance(obj, _MONGO_TYPES):
            return _convert_mongo_objects(obj)
        return parent_default(obj)

    return default


def _update_json_provider(superclass):
    """Extend Flask Provider 'default' method with support of Mongo objects."""

    if isinstance(inspect.getattr_static(superclass, "default", None), staticmethod):

        class MongoEngineJSONProvider(superclass):
            """A JSON Provider update for Flask 2.2.0+"""

            # Parent method is not stored, as application may replace it later.
            default = staticmethod(_extend_default(lambda obj: superclass.default(obj)))

    else:
        # Flask calls `self.default`, so regular method is also correct there.
        class MongoEngineJSONProvider(superclass):
            """A JSON Provider update for Flask 2.2.0+"""

            def default(self, obj):
                """Extend JSONProvider default method, with Mongo objects."""
                if isinstance(obj, _MONGO_TYPES):
                    return _convert_mongo_objects(obj)
                return super().default(obj)

    return MongoEngineJSONProvider


def _create_json_provider(provider_class, app):
    """
    Return ``provider_class`` object, created in the same way as Flask does this.

    :returns: `None` if class requires more parameters, so only user can create it.
    """
    try:
        return provider_class(app)
    except TypeError:
        return None


def _get_user_settings(current, app, provider):
    """
    Return attributes of ``current`` provider, that should be set to the new one.

    These are attributes changed after creation of the object. All other ones are already
    set by ``__init__`` of the new ``provider``, and should not be replaced: any object
    stored there may use ``default`` method of the provider, that created it.
    """
    settings = {
        name: value
        for name, value in vars(current).items()
        # Not a setting, new provider should calculate its own value.
        if not isinstance(
            inspect.getattr_static(type(current), name, None),
            (functools.cached_property, cached_property),
        )
    }
    original = _create_json_provider(type(current), app)
    if original is None:
        return settings

    created, original = vars(provider), vars(original)
    return {
        name: value
        for name, value in settings.items()
        if name not in original
        or (
            value != original[name]
            # Otherwise value is unique for each provider, and cannot be compared.
            and (name not in created or created[name] == original[name])
        )
    }


def _override_json_provider(app):
    """
    Replace :attr:`app.json` with the same provider, that also supports Mongo objects.

    User can configure provider in several ways, all of them should be respected:
    replace :attr:`app.json_provider_class`, replace :attr:`app.json`, or set
    attributes of the existing one, like ``app.json.sort_keys = False``.
    """
    current = app.json
    if type(current) is type(app).json_provider_class:
        # Created by Flask itself, before user was able to replace the class.
        provider_class = _update_json_provider(app.json_provider_class)
    else:
        provider_class = _update_json_provider(type(current))

    provider = _create_json_provider(provider_class, app)
    if provider is None:
        provider = provider_class.__new__(provider_class)

    vars(provider).update(_get_user_settings(current, app, provider))
    if "default" in vars(provider):
        provider.default = _extend_default(provider.default)

    app.json_provider_class = type(provider)
    app.json = provider

    # Jinja environment keeps function of the provider, that was used on its creation.
    if "jinja_env" in vars(app):
        policies = app.jinja_env.policies
        if policies.get("json.dumps_function") == current.dumps:
            policies["json.dumps_function"] = provider.dumps


# Compatibility code for Flask 2.2.0+ support
MongoEngineJSONEncoder = None
MongoEngineJSONProvider = None

if use_json_provider():
    from flask.json.provider import DefaultJSONProvider

    MongoEngineJSONProvider = _update_json_provider(DefaultJSONProvider)
else:
    from flask.json import JSONEncoder

    MongoEngineJSONEncoder = _make_encoder(JSONEncoder)
# End of compatibility code


def override_json_encoder(app):
    """
    A function to dynamically create a new MongoEngineJSONEncoder class
    based upon a custom base class.
    This function allows us to combine MongoEngine serialization with
    any changes to Flask's JSONEncoder which a user may have made
    prior to calling init_app.

    NOTE: This does not cover situations where users override
    an instance's json_encoder after calling init_app.
    """

    if use_json_provider():
        _override_json_provider(app)
    else:
        app.json_encoder = _make_encoder(app.json_encoder)
