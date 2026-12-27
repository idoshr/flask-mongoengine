from typing import Type, Union

import mongoengine
from flask_wtf import FlaskForm
from flask_wtf.form import _Auto, _is_submitted


class ModelForm(FlaskForm):
    """A WTForms mongoengine model form"""

    model_class: Type[Union[mongoengine.Document, mongoengine.DynamicDocument]]

    def __init__(self, formdata=_Auto, **kwargs):
        self.instance = kwargs.pop("instance", None) or kwargs.get("obj")
        # With `_Auto` Flask-WTF reads form data from current request, if form submitted.
        has_formdata = _is_submitted() if formdata is _Auto else formdata
        if self.instance and not has_formdata:
            kwargs["obj"] = self.instance
        self.formdata = formdata
        super(ModelForm, self).__init__(formdata, **kwargs)

    def save(self, commit=True, **kwargs):
        if not self.instance:
            self.instance = self.model_class()
        self.populate_obj(self.instance)

        if commit:
            self.instance.save(**kwargs)
        return self.instance
