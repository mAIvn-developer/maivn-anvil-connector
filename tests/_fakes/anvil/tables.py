from __future__ import annotations

import itertools
from typing import Any


class _Row:
    def __init__(self, data: dict[str, Any]) -> None:
        self._data = data

    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self._data[key] = value

    def update(self, **values: Any) -> None:
        self._data.update(values)

    def delete(self) -> None:
        _Table._deleted.append(self)  # noqa: SLF001


class query:
    @staticmethod
    def greater_than(value: Any):
        return lambda actual: actual > value

    @staticmethod
    def less_than(value: Any):
        return lambda actual: actual < value


class _Table:
    _deleted: list[_Row] = []

    def __init__(self) -> None:
        self._rows: list[_Row] = []
        self._ids = itertools.count(1)

    def add_row(self, **data: Any) -> _Row:
        data.setdefault("_id", next(self._ids))
        row = _Row(data)
        self._rows.append(row)
        return row

    def get(self, **filters: Any) -> _Row | None:
        rows = self.search(**filters)
        if len(rows) > 1:
            raise ValueError("Multiple matches")
        return rows[0] if rows else None

    def search(self, *args: Any, **filters: Any) -> list[_Row]:
        rows = []
        for row in self._rows:
            if row in _Table._deleted:  # noqa: SLF001
                continue
            if all(
                v(row._data.get(k)) if callable(v) else row._data.get(k) == v
                for k, v in filters.items()
            ):
                rows.append(row)
        for order in reversed(args):
            column = order["__order_by__"]
            rows.sort(key=lambda row, col=column: row[col], reverse=not order["ascending"])
        return rows


class _AppTables:
    def __init__(self) -> None:
        self._tables: dict[str, _Table] = {}

    def __getattr__(self, name: str) -> _Table:
        if name.startswith("_"):
            raise AttributeError(name)
        return self._tables.setdefault(name, _Table())


app_tables = _AppTables()


def order_by(name: str, ascending: bool = True) -> dict[str, Any]:
    return {"__order_by__": name, "ascending": ascending}


def reset() -> None:
    app_tables._tables.clear()  # noqa: SLF001
    _Table._deleted.clear()  # noqa: SLF001
