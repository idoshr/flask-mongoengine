# Custom Json Encoder

flask-mongoengine have option to add custom encoder for flask
By this way you can handle encoding special object

Examples:

```python
from bson import Decimal128
from flask_mongoengine.json import MongoEngineJSONProvider


class CustomJSONEncoder(MongoEngineJSONProvider):
    @staticmethod
    def default(obj):
        if isinstance(obj, set):
            return list(obj)
        if isinstance(obj, Decimal128):
            return str(obj)
        return MongoEngineJSONProvider.default(obj)


# Tell your flask app to use your customised JSON encoder


app.json_provider_class = CustomJSONEncoder
app.json = app.json_provider_class(app)

```

Provider should be configured before `MongoEngine.init_app()`. Any other way, supported by
Flask, can be used too. For example, support of mongo objects is added to already existing
provider, and all its settings are kept:

```python
app.json.sort_keys = False
db = MongoEngine(app)
```

For this, a new provider is created with the application as the only argument, and
attributes changed by you are copied to it. If the class of your provider requires more
arguments, all attributes are copied, and its `__init__` method is not called.
