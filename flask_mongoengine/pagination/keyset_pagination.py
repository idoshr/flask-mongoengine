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
            find the next page. Values of this field should be unique. It can be
            empty only in documents that fit on the first page, otherwise
            :func:`next` and :func:`prev` raise :class:`ValueError`.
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
            queryset = self.iterable
            if last_field_value is not None:
                op = "gt" if direction == "forward" else "lt"
                queryset = queryset.filter(
                    **{f"{self._get_field_name()}__{op}": last_field_value}
                )
            self._set_items(queryset)

    def _set_items(self, queryset):
        """Set documents of the current page from already filtered :attr:`queryset`."""
        self.total = self.iterable.count()
        order = "" if self._direction == "forward" else "-"
        self.items = queryset.order_by(f"{order}{self._get_field_name()}").limit(
            self.per_page
        )

    def _get_field_name(self) -> str:
        """Translate database name of the field, like ``_id``, to the document one."""
        document_class = self.iterable._document
        if self.field_filter_by in document_class._fields:
            # The same name may also be used as a database name of another field.
            return self.field_filter_by
        return document_class._reverse_db_field_map.get(
            self.field_filter_by, self.field_filter_by
        )

    def _get_db_field_name(self) -> str:
        """Name of the :attr:`field_filter_by` in the database."""
        document_class = self.iterable._document
        field_name = self._get_field_name()
        if field_name == "pk":
            field_name = document_class._meta["id_field"]
        return document_class._db_field_map.get(field_name, field_name)

    def _get_keys(self) -> list:
        """
        Return values of :attr:`field_filter_by` on current page in ascending order.

        Value is `None`, when document has no such value.
        """
        field_name = self._get_field_name()
        db_field_name = self._get_db_field_name()
        keys = [
            (
                document.get(db_field_name)  # Queryset with as_pymongo()
                if isinstance(document, dict)
                else getattr(document, field_name, None)
            )
            for document in self.items
        ]
        # Documents are in descending order after prev() call.
        return keys if self._direction == "forward" else keys[::-1]

    def _ensure_no_other_empty_keys(self, iterable, keys: list):
        """
        Raise if there are documents with empty key that are not on current page.

        MongoDB returns documents with empty key first, and there is nothing to
        distinguish them by, so such documents would be silently skipped.
        """
        empty = iterable.filter(__raw__={self._get_db_field_name(): None}).count()
        if empty != keys.count(None):
            raise ValueError(
                f"Cannot paginate by field '{self.field_filter_by}': it is not loaded, "
                "or has no value in more documents than fit on one page."
            )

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
        keys = self._get_keys()
        if not keys and self._direction == "backward":
            # Already before the first page, there is nowhere to go.
            return self

        if keys and keys[0] is None:
            # Documents with empty key are the first ones, so there is nothing before.
            self._ensure_no_other_empty_keys(iterable, keys)
            self._direction = "backward"
            self.page = 0
            self._set_items(iterable.filter(__raw__={"_id": {"$in": []}}))
            return self

        self.get_page(
            iterable,
            self.per_page,
            self.field_filter_by,
            last_field_value=keys[0] if keys else None,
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

        keys = self._get_keys()
        if keys and keys[-1] is None:
            # Nothing is "greater" than an empty value in MongoDB.
            self._ensure_no_other_empty_keys(iterable, keys)
            self._direction = "forward"
            self.page += 1
            self._set_items(
                iterable.filter(__raw__={self._get_db_field_name(): {"$ne": None}})
            )
            return self

        self.get_page(
            iterable,
            self.per_page,
            self.field_filter_by,
            last_field_value=keys[-1] if keys else None,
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
