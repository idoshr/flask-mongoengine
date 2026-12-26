"""Tests for project wide decorators."""

import re

import pytest

from flask_mongoengine.decorators import orm_deprecated


def test__orm_deprecated():
    @orm_deprecated
    def func(a, b):
        """Function example."""
        return a + b

    message = (
        "ORM module and function 'func' are deprecated and will be removed in version 3.0.0. "
        "Please switch to form generation from full model nesting. "
        "Support and bugfixes are not available for stalled code. "
        "Please read: "
    )
    with pytest.warns(DeprecationWarning, match=re.escape(message)):
        assert func(1, 1) == 2
