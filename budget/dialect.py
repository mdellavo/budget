"""Small helpers that keep SQL portable between SQLite and PostgreSQL."""

from typing import Any

from sqlalchemy import literal_column
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.functions import FunctionElement
from sqlalchemy.types import String

# strftime directives used by the app, mapped to PostgreSQL to_char patterns.
_PG_FORMATS = {"%Y": "YYYY", "%m": "MM", "%d": "DD"}


class format_date(FunctionElement):
    """Format a date column as text, e.g. ``format_date("%Y-%m", Transaction.date)``.

    Compiles to ``strftime`` on SQLite and ``to_char`` on PostgreSQL.
    Supports the ``%Y``, ``%m`` and ``%d`` directives.
    """

    type = String()
    inherit_cache = True
    name = "format_date"

    def __init__(self, fmt: str, column: Any) -> None:
        self.fmt = fmt
        # The format is a second clause so it is part of the statement cache key.
        super().__init__(column, literal_column(_quote(fmt)))


@compiles(format_date)
def _format_date_sqlite(element: format_date, compiler: Any, **kw: Any) -> str:
    column = compiler.process(element.clauses.clauses[0], **kw)
    return f"strftime({_quote(element.fmt)}, {column})"


@compiles(format_date, "postgresql")
def _format_date_pg(element: format_date, compiler: Any, **kw: Any) -> str:
    pg_fmt = element.fmt
    for directive, pattern in _PG_FORMATS.items():
        pg_fmt = pg_fmt.replace(directive, pattern)
    if "%" in pg_fmt:
        raise ValueError(f"Unsupported date format for PostgreSQL: {element.fmt}")
    column = compiler.process(element.clauses.clauses[0], **kw)
    return f"to_char({column}, {_quote(pg_fmt)})"


def _quote(value: str) -> str:
    # Inlined rather than bound, so identical expressions in SELECT and
    # GROUP BY compile to identical SQL (PostgreSQL requires this).
    return "'" + value.replace("'", "''") + "'"


def upsert_insert(db: AsyncSession, table: Any) -> Any:
    """Return a dialect-specific INSERT that supports ``on_conflict_do_*``."""
    if db.get_bind().dialect.name == "postgresql":
        return postgresql.insert(table)
    return sqlite.insert(table)
