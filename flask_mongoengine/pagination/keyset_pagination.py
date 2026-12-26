from mongoengine.queryset.base import BaseQuerySet

from flask_mongoengine.pagination.abc_pagination import ABCPagination


class KeysetPagination(ABCPagination):
    def __init__(
        self,
        iterable,
        per_page: int,
        field_filter_by: str = "_id",
        last_field_value=None,
    ):
        """
        :param iterable: iterable object .
        :param per_page: Required number of documents per page.
        :param field_filter_by: Name of the field used for ordering and as the key to
            find the next page. Values of this field should be unique.
        :param last_field_value: Value of :attr:`field_filter_by` in the last document
            of the previous page. First page is returned if not provided.
        """
        if per_page <= 0:
            raise ValueError("per_page must be a positive integer")

        self.get_page(iterable, per_page, field_filter_by, last_field_value)

    def get_page(
        self,
        iterable,
        per_page: int,
        field_filter_by: str = "_id",
        last_field_value=None,
        direction="forward",
    ):
        if direction not in ("forward", "backward"):
            raise ValueError("direction must be 'forward' or 'backward'")

        if last_field_value is None:
            self.page = 0
        elif direction == "backward":
            self.page = max(getattr(self, "page", 0) - 1, 0)
        else:
            self.page = getattr(self, "page", 0) + 1

        self.iterable = iterable
        self.field_filter_by = field_filter_by
        self.per_page = per_page
        self._direction = direction

        if isinstance(self.iterable, BaseQuerySet):
            self.total = iterable.count()
            field_name = self._get_field_name()
            if direction == "forward":
                op, order_by = "gt", field_name
            else:
                op, order_by = "lt", f"-{field_name}"

            queryset = self.iterable
            if last_field_value is not None:
                queryset = queryset.filter(**{f"{field_name}__{op}": last_field_value})
            self.items = queryset.order_by(order_by).limit(self.per_page)

    def _get_field_name(self) -> str:
        """Translate database name of the field, like ``_id``, to the document one."""
        # noinspection PyProtectedMember
        return self.iterable._document._reverse_db_field_map.get(
            self.field_filter_by, self.field_filter_by
        )

    def _get_edge_values(self) -> tuple:
        """
        Return lowest and highest values of :attr:`field_filter_by` on current page.

        Both values are `None`, when there are no documents on the page.
        """
        documents = list(self.items)
        if not documents:
            return None, None

        field_name = self._get_field_name()
        first = getattr(documents[0], field_name)
        last = getattr(documents[-1], field_name)
        # Documents are in descending order after prev() call.
        return (first, last) if self._direction == "forward" else (last, first)

    def _get_clean_iterable(self):
        """Return paginated object without limits, that can be set by other calls."""
        assert (
            self.iterable is not None
        ), "an object is required for this method to work"
        if isinstance(self.iterable, BaseQuerySet):
            self.iterable._skip = None
            self.iterable._limit = None
        return self.iterable

    def prev(self, error_out=False):
        """
        Switch to the previous page and return itself.

        Documents of the previous page are returned in descending order.
        """
        iterable = self._get_clean_iterable()
        lowest, _ = self._get_edge_values()
        if lowest is None and self._direction == "backward":
            # Already before the first page, there is nowhere to go.
            return self

        self.get_page(
            iterable,
            self.per_page,
            self.field_filter_by,
            last_field_value=lowest,
            direction="backward",
        )

        return self

    def next(self, error_out=False):
        """
        Switch to the next page and return itself.

        :raises StopIteration: If current page is the last one.
        """
        iterable = self._get_clean_iterable()
        # count() ignores limit, so this is an amount of documents up to the last page.
        if self._direction == "forward" and self.items.count() <= self.per_page:
            raise StopIteration

        _, highest = self._get_edge_values()
        self.get_page(
            iterable, self.per_page, self.field_filter_by, last_field_value=highest
        )
        return self

    def __iter__(self):
        return self

    def __next__(self):
        if getattr(self, "first_page_read", False):
            return self.next()
        else:
            self.first_page_read = True
            return self
