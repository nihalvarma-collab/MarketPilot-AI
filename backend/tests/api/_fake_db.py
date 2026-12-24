"""Minimal transactional in-memory AsyncSession double for offline FastAPI tests.

Supports real SQLAlchemy ORM ``Select`` (with ``JOIN``, ``WHERE``, ``ORDER BY``,
``LIMIT``), ``Update``, ``flush()`` unique checks, ``commit()``, and ``rollback()``.
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy.sql.dml import Update
from sqlalchemy.sql.elements import (
    BinaryExpression,
    BooleanClauseList,
    Null,
    UnaryExpression,
)
from sqlalchemy.sql.selectable import Join, Select


def _get_attr(obj: Any, col: Any) -> Any:
    return getattr(obj, col.key)


def _eval_expr(obj_map: dict[str, Any], expr: Any) -> bool:
    if expr is None:
        return True
    if isinstance(expr, BooleanClauseList):
        op_name = expr.operator.__name__
        results = [_eval_expr(obj_map, clause) for clause in expr.clauses]
        return all(results) if op_name == "and_" else any(results)
    if isinstance(expr, BinaryExpression):
        left_col = expr.left
        left_table = left_col.table.name
        left_obj = obj_map.get(left_table)
        if left_obj is None:
            return False
        left_val = _get_attr(left_obj, left_col)

        right = expr.right
        if isinstance(right, Null):
            right_val = None
        elif hasattr(right, "table") and hasattr(right, "key"):
            right_obj = obj_map.get(right.table.name)
            right_val = _get_attr(right_obj, right) if right_obj is not None else None
        else:
            right_val = getattr(right, "value", right)

        op_name = expr.operator.__name__
        if op_name in ("is_", "is"):
            return left_val is right_val
        if op_name in ("is_not", "isnot"):
            return left_val is not right_val
        if op_name in ("eq",):
            return bool(left_val == right_val)
        if op_name in ("ne",):
            return bool(left_val != right_val)
        if op_name in ("lt",):
            return bool(left_val < right_val)
        if op_name in ("le",):
            return bool(left_val <= right_val)
        if op_name in ("gt",):
            return bool(left_val > right_val)
        if op_name in ("ge",):
            return bool(left_val >= right_val)
        raise NotImplementedError(f"Unsupported binary operator: {op_name}")
    if isinstance(expr, UnaryExpression):
        return _eval_expr(obj_map, expr.element)
    raise NotImplementedError(f"Unsupported SQL expression: {type(expr).__name__}")


def _extract_tables(from_clause: Any, acc: list[tuple[str, Any | None]]) -> None:
    if isinstance(from_clause, Join):
        _extract_tables(from_clause.left, acc)
        _extract_tables(from_clause.right, acc)
    else:
        acc.append((from_clause.name, None))


def _sort_key_val(val: Any) -> Any:
    if val is None:
        return (1, "")
    return (0, val)


class _MemResult:
    def __init__(self, rows: list[Any], rowcount: int = 0) -> None:
        self._rows = rows
        self.rowcount = rowcount

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalar_one(self) -> Any:
        if len(self._rows) != 1:
            raise AssertionError(f"Expected 1 scalar row, got {len(self._rows)}")
        return self._rows[0]

    def scalars(self) -> _MemResult:
        return self

    def all(self) -> list[Any]:
        return list(self._rows)


class InMemoryDatabase:
    """Shared committed store backing multiple transactional ``InMemorySession`` instances."""

    def __init__(self) -> None:
        self.tables: dict[str, list[Any]] = {}

    def session_factory(self) -> InMemorySession:
        return InMemorySession(self)

    def all_rows(self, table_name: str) -> list[Any]:
        return list(self.tables.get(table_name, []))


def _snapshot_rows(tables: dict[str, list[Any]]) -> dict[str, list[dict[str, Any]]]:
    return {
        tbl: [
            {col.key: getattr(row, col.key, None) for col in row.__table__.columns}
            for row in rows
        ]
        for tbl, rows in tables.items()
    }


class InMemorySession:
    """AsyncSession test double with commit/rollback snapshot isolation."""

    def __init__(self, db: InMemoryDatabase) -> None:
        self._db = db
        self._working: dict[str, list[Any]] = copy.deepcopy(db.tables)
        self._baseline = _snapshot_rows(self._working)
        self._pending: list[Any] = []
        self._dirty_snapshot: bool = False
        self._closed: bool = False

    async def __aenter__(self) -> InMemorySession:
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self._closed = True

    def add(self, obj: Any) -> None:
        self._pending.append(obj)
        self._dirty_snapshot = True

    def _apply_defaults(self, obj: Any) -> None:
        now = datetime.now(tz=UTC)
        table = obj.__table__
        for col in table.columns:
            if getattr(obj, col.key, None) is None:
                if col.key == "id":
                    setattr(obj, col.key, uuid4())
                elif col.key in ("created_at", "updated_at", "recorded_at"):
                    setattr(obj, col.key, now)
                elif col.default is not None and getattr(col.default, "is_scalar", False):
                    setattr(obj, col.key, col.default.arg)
                elif col.server_default is not None and col.key == "total_cost_usd":
                    setattr(obj, col.key, Decimal("0.000000"))

    async def flush(self) -> None:
        for obj in list(self._pending):
            self._apply_defaults(obj)
            tbl = obj.__tablename__
            rows = self._working.setdefault(tbl, [])
            if obj not in rows:
                rows.append(obj)
        self._pending.clear()
        self._dirty_snapshot = True

    async def commit(self) -> None:
        has_attr_mutation = _snapshot_rows(self._working) != self._baseline
        if not self._dirty_snapshot and not self._pending and not has_attr_mutation:
            self._working = copy.deepcopy(self._db.tables)
            self._baseline = _snapshot_rows(self._working)
            return
        await self.flush()
        self._db.tables = copy.deepcopy(self._working)
        self._baseline = _snapshot_rows(self._working)
        self._dirty_snapshot = False

    async def rollback(self) -> None:
        self._working = copy.deepcopy(self._db.tables)
        self._baseline = _snapshot_rows(self._working)
        self._pending.clear()
        self._dirty_snapshot = False

    def _collect_joined_rows(self, stmt: Select[Any]) -> list[dict[str, Any]]:
        froms = stmt.get_final_froms()
        if not froms:
            return []
        table_specs: list[tuple[str, Any | None]] = []
        for f in froms:
            _extract_tables(f, table_specs)
        join_clauses: list[Any] = []
        for f in froms:
            cur = f
            while isinstance(cur, Join):
                if cur.onclause is not None:
                    join_clauses.append(cur.onclause)
                cur = cur.left

        combos: list[dict[str, Any]] = [{}]
        for tbl_name, _ in table_specs:
            next_combos: list[dict[str, Any]] = []
            for base in combos:
                for row in self._working.get(tbl_name, []):
                    merged = {**base, tbl_name: row}
                    next_combos.append(merged)
            combos = next_combos

        matched: list[dict[str, Any]] = []
        for combo in combos:
            if all(_eval_expr(combo, jc) for jc in join_clauses) and all(
                _eval_expr(combo, crit) for crit in stmt._where_criteria
            ):
                matched.append(combo)
        return matched

    async def execute(self, stmt: Any) -> _MemResult:
        if isinstance(stmt, Select):
            # Support simple health check SELECT 1
            if str(stmt) == "SELECT 1":
                return _MemResult([1], rowcount=1)
            matched = self._collect_joined_rows(stmt)
            primary_table = stmt.column_descriptions[0]["entity"].__tablename__
            rows = [m[primary_table] for m in matched]

            # Apply ORDER BY (single or multiple clauses)
            for order_clause in reversed(stmt._order_by_clauses):
                reverse = False
                col_expr = order_clause
                if isinstance(order_clause, UnaryExpression):
                    if getattr(order_clause.modifier, "__name__", "") == "desc_op":
                        reverse = True
                    col_expr = order_clause.element
                if hasattr(col_expr, "key"):
                    rows.sort(
                        key=lambda r, c=col_expr: _sort_key_val(_get_attr(r, c)),
                        reverse=reverse,
                    )

            limit = stmt._limit_clause
            if limit is not None:
                lim_val = getattr(limit, "value", limit)
                if isinstance(lim_val, int):
                    rows = rows[:lim_val]
            return _MemResult(rows, rowcount=len(rows))

        if isinstance(stmt, Update):
            tbl_name = stmt.table.name
            count = 0
            for row in self._working.get(tbl_name, []):
                if all(_eval_expr({tbl_name: row}, crit) for crit in stmt._where_criteria):
                    for col, val in stmt._values.items():
                        raw_val = None if isinstance(val, Null) else getattr(val, "value", val)
                        setattr(row, col.name, raw_val)
                    count += 1
            self._dirty_snapshot = True
            return _MemResult([], rowcount=count)

        if str(stmt).strip().upper() == "SELECT 1":
            return _MemResult([1], rowcount=1)

        raise NotImplementedError(
            f"Unsupported statement in InMemorySession: {type(stmt).__name__}"
        )
