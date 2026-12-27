import copy
import random
import uuid
from datetime import datetime

import flask
import pytest
from bson import ObjectId
from werkzeug.exceptions import NotFound

from flask_mongoengine import KeysetPagination, ListFieldPagination, Pagination


@pytest.fixture(autouse=True)
def setup_endpoints(app, todo):
    Todo = todo
    for i in range(42):
        Todo(title=f"post: {i}").save()

    @app.route("/")
    def index():
        page = int(flask.request.form.get("page"))
        per_page = int(flask.request.form.get("per_page"))
        query_set = Todo.objects().paginate(page=page, per_page=per_page)
        return {
            "data": [_ for _ in query_set.items],
            "total": query_set.total,
            "has_next": query_set.has_next,
        }


def test_queryset_paginator_invalid(app, todo):
    Todo = todo
    with pytest.raises(NotFound):
        Pagination(iterable=Todo.objects, page=0, per_page=10)

    with pytest.raises(NotFound):
        Pagination(iterable=Todo.objects, page=6, per_page=10)

    with pytest.raises(NotFound):
        Pagination(iterable=Todo.objects, page=-1, per_page=10, first_page_index=0)


def test_per_page_validation(app, todo):
    """Test that per_page validation works for all pagination classes"""
    Todo = todo

    # Test Pagination with per_page=0
    with pytest.raises(ValueError, match="per_page must be a positive integer"):
        Pagination(iterable=Todo.objects, page=1, per_page=0)

    # Test Pagination with negative per_page
    with pytest.raises(ValueError, match="per_page must be a positive integer"):
        Pagination(iterable=Todo.objects, page=1, per_page=-5)

    # Test KeysetPagination with per_page=0
    with pytest.raises(ValueError, match="per_page must be a positive integer"):
        KeysetPagination(Todo.objects, per_page=0)

    # Test KeysetPagination with negative per_page
    with pytest.raises(ValueError, match="per_page must be a positive integer"):
        KeysetPagination(Todo.objects, per_page=-5)

    # Test ListFieldPagination with per_page=0
    comments = [f"comment: {i}" for i in range(10)]
    test_todo = Todo(title="test", comments=comments).save()

    with pytest.raises(ValueError, match="per_page must be a positive integer"):
        ListFieldPagination(Todo.objects, test_todo.id, "comments", 1, per_page=0)

    # Test ListFieldPagination with negative per_page
    with pytest.raises(ValueError, match="per_page must be a positive integer"):
        ListFieldPagination(Todo.objects, test_todo.id, "comments", 1, per_page=-5)


def test_queryset_paginator(app, todo):
    Todo = todo
    paginator = Pagination(Todo.objects, 1, 10)
    _test_paginator(paginator, 1)

    for page in range(1, 10):
        for index, todo in enumerate(
            Todo.objects.paginate(page=page, per_page=5).items
        ):
            assert todo.title == f"post: {(page-1) * 5 + index}"


def test_queryset_paginator_first_page_index(app, todo):
    Todo = todo
    paginator = Pagination(Todo.objects, 0, 10, first_page_index=0)
    _test_paginator(paginator, first_page_index=0)

    for page in range(0, 9):
        for index, todo in enumerate(
            Todo.objects.paginate(page=page, per_page=5, first_page_index=0).items
        ):
            assert todo.title == f"post: {(page) * 5 + index}"


def test_keyset_queryset_paginator(app, todo):
    Todo = todo

    last_field_value = None
    for page in range(1, 10):
        p = Todo.objects.paginate_by_keyset(
            per_page=5, field_filter_by="id", last_field_value=last_field_value
        )
        for index, todo in enumerate(p.items):
            assert todo.title == f"post: {(page-1) * 5 + index}"
        last_field_value = list(p.items)[-1].pk

    # Pagination
    paginator = KeysetPagination(Todo.objects, per_page=5, field_filter_by="id")
    for page_index, page in enumerate(paginator):
        for index, todo in enumerate(page.items):
            assert todo.title == f"post: {(page_index) * 5 + index}"

    # Pagination with prev function
    paginator_2 = KeysetPagination(Todo.objects, per_page=5, field_filter_by="id")
    a = copy.deepcopy(paginator_2.next().items)
    paginator_2.next()
    a2 = paginator_2.prev().items
    for index, item in enumerate(a2):
        assert a[4 - index].title == item.title


def test_paginate_plain_list():
    with pytest.raises(NotFound):
        Pagination(iterable=range(1, 42), page=0, per_page=10)

    with pytest.raises(NotFound):
        Pagination(iterable=range(1, 42), page=6, per_page=10)

    paginator = Pagination(range(1, 42), 1, 10)
    _test_paginator(paginator, 1)

    paginator = Pagination(range(1, 42), 0, 10, first_page_index=0)
    _test_paginator(paginator, 0)


def test_list_field_pagination(app, todo):
    Todo = todo

    comments = [f"comment: {i}" for i in range(42)]
    todo = Todo(
        title="todo has comments",
        comments=comments,
        comment_count=len(comments),
    ).save()

    # Check without providing a total
    paginator = ListFieldPagination(Todo.objects, todo.id, "comments", 1, 10)
    _test_paginator(paginator, 1)

    # Check first_page_index
    paginator = ListFieldPagination(
        Todo.objects, todo.id, "comments", 0, 10, first_page_index=0
    )
    _test_paginator(paginator, 0)

    # Check with providing a total (saves a query)
    paginator = ListFieldPagination(
        Todo.objects, todo.id, "comments", 1, 10, todo.comment_count
    )
    _test_paginator(paginator, 1)

    paginator = todo.paginate_field("comments", 1, 10)
    _test_paginator(paginator, 1)


def _test_paginator(paginator, first_page_index):
    assert 5 == paginator.pages

    pages_indexes = [*range(first_page_index, 5 + first_page_index)]
    assert pages_indexes == list(paginator.iter_pages())

    for i in pages_indexes:
        if i == first_page_index:
            assert not paginator.has_prev
            with pytest.raises(NotFound):
                paginator.prev()
        else:
            assert paginator.has_prev

        if i == pages_indexes[-1]:
            assert not paginator.has_next
            with pytest.raises(NotFound):
                paginator.next()
        else:
            assert paginator.has_next

        assert i == paginator.page
        assert i - 1 == paginator.prev_num
        assert i + 1 == paginator.next_num

        # Paginate to the next page
        if i < pages_indexes[-1]:
            paginator = paginator.next()


def test_flask_pagination(app, todo):
    client = app.test_client()
    response = client.get("/", data={"page": 0, "per_page": 10})
    assert response.status_code == 404

    response = client.get("/", data={"page": 6, "per_page": 10})
    assert response.status_code == 404


def test_flask_pagination_next(app, todo):
    client = app.test_client()
    has_next = True
    page = 1
    while has_next:
        response = client.get("/", data={"page": page, "per_page": 10})
        assert response.status_code == 200
        has_next = response.json["has_next"]
        page += 1


@pytest.mark.parametrize("field_name", ["_id", "id", "pk", "title"])
def test_keyset_pagination__visits_every_document_once(app, todo, field_name):
    """Last page is full here, so empty page after it is a mistake."""
    todo.objects(title__in=["post: 40", "post: 41"]).delete()
    paginator = KeysetPagination(todo.objects, per_page=10, field_filter_by=field_name)

    pages = [[item.title for item in page.items] for page in paginator]

    assert [len(page) for page in pages] == [10, 10, 10, 10]
    assert len({title for page in pages for title in page}) == 40


def test_keyset_pagination__paginate_by_keyset_with_database_field_name(app, todo):
    """Example from the documentation."""
    first = todo.objects.paginate_by_keyset(per_page=5, field_filter_by="_id")
    second = todo.objects.paginate_by_keyset(
        per_page=5, field_filter_by="_id", last_field_value=list(first.items)[-1].id
    )

    assert [item.title for item in first.items] == [f"post: {i}" for i in range(5)]
    assert [item.title for item in second.items] == [f"post: {i}" for i in range(5, 10)]


def test_keyset_pagination__back_and_forth(app, todo):
    def titles():
        return sorted(int(item.title.split()[-1]) for item in paginator.items)

    paginator = KeysetPagination(todo.objects, per_page=5)
    assert (paginator.page, titles()) == (0, [0, 1, 2, 3, 4])
    paginator.next()
    paginator.next()
    assert (paginator.page, titles()) == (2, [10, 11, 12, 13, 14])
    paginator.prev()
    assert (paginator.page, titles()) == (1, [5, 6, 7, 8, 9])
    paginator.prev()
    assert (paginator.page, titles()) == (0, [0, 1, 2, 3, 4])
    paginator.next()
    assert (paginator.page, titles()) == (1, [5, 6, 7, 8, 9])

    # There is nothing before the first page, but it is still possible to return.
    paginator.prev()
    paginator.prev()
    paginator.prev()
    assert titles() == []
    paginator.next()
    assert (paginator.page, titles()) == (0, [0, 1, 2, 3, 4])


def test_keyset_pagination__incorrect_direction(app, todo):
    paginator = KeysetPagination(todo.objects, per_page=5)
    with pytest.raises(ValueError, match="direction must be"):
        paginator.get_page(todo.objects, 5, direction="sideways")


def test_pagination__max_depth_is_kept_between_pages(app, todo):
    paginator = todo.objects.paginate(page=1, per_page=5, max_depth=2)
    assert paginator.max_depth == 2
    assert paginator.next().max_depth == 2
    assert paginator.next().prev().max_depth == 2


def test_pagination__no_cache_queryset(app, todo):
    paginator = Pagination(todo.objects.no_cache(), page=1, per_page=5)
    assert paginator.total == 42
    assert [i.title for i in paginator.next().items] == [
        f"post: {i}" for i in range(5, 10)
    ]


@pytest.mark.parametrize(
    ["first_page_index", "page", "expected"],
    [
        (1, 10, [1, 2, None, 8, 9, 10, 11, 12, 13, 14, 15, None, 19, 20]),
        (0, 9, [0, 1, None, 7, 8, 9, 10, 11, 12, 13, 14, None, 18, 19]),
    ],
)
def test_iter_pages__same_edges_for_any_first_page_index(
    first_page_index, page, expected
):
    paginator = Pagination(range(200), page, 10, first_page_index=first_page_index)
    assert list(paginator.iter_pages()) == expected


def test_list_field_pagination__unknown_document(app, todo):
    with pytest.raises(NotFound):
        ListFieldPagination(todo.objects, ObjectId(), "comments", 1, 10)


@pytest.mark.parametrize("field_name", ["_id", "id", "pk", "title", "text"])
def test_keyset_pagination__as_pymongo(app, db, field_name):
    """Documents are dictionaries with database names of fields in this case."""

    class Note(db.Document):
        title = db.StringField()
        text = db.StringField(db_field="t")

    for i in range(12):
        Note(title=f"{i:02}", text=f"{i:02}").save()

    paginator = KeysetPagination(
        Note.objects.as_pymongo(), per_page=5, field_filter_by=field_name
    )
    pages = [[item["title"] for item in page.items] for page in paginator]

    assert [len(page) for page in pages] == [5, 5, 2]
    assert sum(pages, []) == [f"{i:02}" for i in range(12)]
    assert [item["title"] for item in paginator.prev().items] == pages[1][::-1]


def test_keyset_pagination__field_name_same_as_database_name_of_another(app, db):
    class Renamed(db.Document):
        a = db.StringField(db_field="b")
        b = db.StringField(db_field="c")

    for i in range(4):
        Renamed(a=str(3 - i), b=str(i)).save()

    for queryset in (Renamed.objects, Renamed.objects.no_cache()):
        paginator = KeysetPagination(queryset, per_page=2, field_filter_by="b")
        pages = [[item.b for item in page.items] for page in paginator]
        assert pages == [["0", "1"], ["2", "3"]]

    paginator = KeysetPagination(
        Renamed.objects.as_pymongo(), per_page=2, field_filter_by="b"
    )
    pages = [[item["c"] for item in page.items] for page in paginator]
    assert pages == [["0", "1"], ["2", "3"]]


class TestKeysetPaginationEmptyKeys:
    """MongoDB returns documents without a value first, they are never "greater"."""

    FIELDS = ["IntField", "StringField", "DateTimeField", "DecimalField", "UUIDField"]

    @staticmethod
    def value(field_class, number):
        return {
            "IntField": number,
            "StringField": f"{number:02}",
            "DateTimeField": datetime(2026, 1, 1 + number),
            "DecimalField": number,
            "UUIDField": uuid.UUID(int=number),
        }[field_class]

    @pytest.fixture
    def create(self, app, db):
        def _create(empty, filled, field_class="IntField"):
            class Item(db.Document):
                number = db.IntField()
                rank = getattr(db, field_class)(db_field="r")

            Item.drop_collection()
            for i in range(empty):
                Item(number=-1 - i).save()
            for i in range(filled):
                Item(number=i, rank=self.value(field_class, i)).save()
            return Item

        return _create

    @staticmethod
    def numbers(paginator):
        return [item.number for item in paginator.items]

    @pytest.mark.parametrize("field_class", FIELDS)
    def test__one_document(self, create, field_class):
        Item = create(empty=1, filled=6, field_class=field_class)
        paginator = KeysetPagination(Item.objects, 3, field_filter_by="rank")
        assert [self.numbers(page) for page in paginator] == [
            [-1, 0, 1],
            [2, 3, 4],
            [5],
        ]

    @pytest.mark.parametrize("field_class", FIELDS)
    def test__page_only_with_empty_keys(self, create, field_class):
        Item = create(empty=2, filled=3, field_class=field_class)
        paginator = KeysetPagination(Item.objects, 2, field_filter_by="rank")
        assert len(self.numbers(paginator)) == 2
        assert (paginator.next().page, self.numbers(paginator)) == (1, [0, 1])
        assert (paginator.next().page, self.numbers(paginator)) == (2, [2])
        with pytest.raises(StopIteration):
            paginator.next()

    def test__nothing_before_the_first_page(self, create):
        Item = create(empty=1, filled=12)
        paginator = KeysetPagination(Item.objects, 5, field_filter_by="rank")
        assert self.numbers(paginator.prev()) == []
        assert self.numbers(paginator.prev()) == []
        assert self.numbers(paginator.next()) == [-1, 0, 1, 2, 3]
        assert self.numbers(paginator.next()) == [4, 5, 6, 7, 8]

    @pytest.mark.parametrize("as_pymongo", [True, False])
    def test__too_many_documents(self, create, as_pymongo):
        """There is no way to continue, but this should not be an endless loop."""
        Item = create(empty=7, filled=3)
        queryset = Item.objects.as_pymongo() if as_pymongo else Item.objects
        paginator = KeysetPagination(queryset, 5, field_filter_by="rank")
        with pytest.raises(ValueError, match="Cannot paginate by field 'rank'"):
            for _ in paginator:
                pass

    def test__key_is_not_loaded(self, create):
        Item = create(empty=0, filled=7)
        queryset = Item.objects.only("number")
        paginator = KeysetPagination(queryset, 5, field_filter_by="rank")
        with pytest.raises(ValueError, match="Cannot paginate by field 'rank'"):
            paginator.next()


def test_pagination__subclass_without_max_depth(app, todo):
    class CustomPagination(Pagination):
        def __init__(self, iterable, page, per_page, first_page_index=1):
            super().__init__(
                iterable, page, per_page, first_page_index=first_page_index
            )

    paginator = CustomPagination(todo.objects, 1, 5).next()
    assert isinstance(paginator, CustomPagination)
    assert paginator.page == 2
    assert paginator.prev().page == 1


class TestPaginationSameAsSlices:
    """Any pagination should return the same as slices of a regular sorted list."""

    @pytest.fixture(params=range(12))
    def rnd(self, request):
        """Different, but always the same for each test run, random values."""
        return random.Random(request.param)

    @pytest.fixture
    def Number(self, db):
        class Number(db.Document):
            value = db.IntField(db_field="v")
            values = db.ListField(field=db.IntField())

        return Number

    @pytest.fixture
    def values(self, rnd, Number):
        values = rnd.sample(range(100), rnd.randint(0, 12))
        if values:
            Number.objects.insert([Number(value=value) for value in values])
        return sorted(values)

    def test__keyset__random_walk(self, rnd, Number, values):
        """Go in any direction, change it at any moment."""
        per_page = rnd.randint(1, 5)
        start, end, is_forward = 0, min(per_page, len(values)), True
        page = Number.objects.paginate_by_keyset(
            per_page=per_page, field_filter_by=rnd.choice(["value", "v"])
        )
        assert page.total == len(values)
        assert page.pages == len(range(0, len(values), per_page))

        for _ in range(12):
            expected = values[start:end]
            items = [item.value for item in page.items]
            assert items == (expected if is_forward else expected[::-1])

            if rnd.random() < 0.6:
                if is_forward and end >= len(values):
                    with pytest.raises(StopIteration):
                        page.next()
                    continue
                page.next()
                start, end, is_forward = end, min(end + per_page, len(values)), True
            else:
                page.prev()
                start, end, is_forward = max(start - per_page, 0), start, False
                if start == end:  # Nothing before the first page
                    assert list(page.items) == []
                    break

    def test__pages(self, app, rnd, Number, values):
        per_page, first_index = rnd.randint(1, 5), rnd.choice([0, 1])
        document = Number(value=1000, values=values).save()
        options = {"per_page": per_page, "first_page_index": first_index}
        pages_amount = len(range(0, len(values), per_page))

        def get_pages(number):
            queryset = Number.objects(value__lt=1000).order_by("value")
            yield Pagination(values, number, **options)
            yield queryset.paginate(number, **options)
            yield Number.objects.paginate_field(
                "values", document.pk, number, **options
            )

        for number in range(first_index, first_index + max(pages_amount, 1)):
            offset = (number - first_index) * per_page
            for page in get_pages(number):
                items = [getattr(item, "value", item) for item in page.items]
                assert items == values[offset : offset + per_page]
                assert page.total == len(values)
                assert page.pages == pages_amount
                assert page.has_prev == (number > first_index)
                assert page.has_next == (offset + per_page < len(values))
                numbers = [num for num in page.iter_pages() if num is not None]
                assert set(numbers) <= set(range(first_index, page.pages + first_index))
                assert numbers == sorted(set(numbers))

        if pages_amount:
            for page in get_pages(first_index + pages_amount - 1):
                with pytest.raises(NotFound):
                    page.next()


@pytest.mark.parametrize(
    ["edges", "expected"],
    [
        ({}, [1, 2, None, 8, 9, 10, 11, 12, 13, 14, 15, None, 19, 20]),
        ({"right_edge": 0}, [1, 2, None, 8, 9, 10, 11, 12, 13, 14, 15, None]),
        ({"left_edge": 0}, [None, 8, 9, 10, 11, 12, 13, 14, 15, None, 19, 20]),
        (
            {"left_edge": 1, "left_current": 0, "right_current": 0, "right_edge": 1},
            [1, None, 10, None, 20],
        ),
        ({"left_current": 20, "right_current": 20}, list(range(1, 21))),
    ],
)
def test_iter_pages__edges(edges, expected):
    page = Pagination(range(20), page=10, per_page=1)
    assert list(page.iter_pages(**edges)) == expected
