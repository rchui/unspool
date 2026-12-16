"""Dialect-agnostic parameter binding styles."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from typing_extensions import override


class ParamStyle(str, Enum):
    """Parameter placeholder and collection conventions used during rendering."""

    QMARK = "qmark"
    NUMERIC = "numeric"
    NAMED = "named"
    FORMAT = "format"
    PYFORMAT = "pyformat"
    DOLLAR_NUMERIC = "dollar_numeric"
    DOLLAR_NAMED = "dollar_named"

    @override
    def __str__(self) -> str:
        return self.value


NamedParamStyle = Literal[ParamStyle.NAMED, ParamStyle.PYFORMAT, ParamStyle.DOLLAR_NAMED]
PositionalParamStyle = Literal[
    ParamStyle.QMARK,
    ParamStyle.NUMERIC,
    ParamStyle.FORMAT,
    ParamStyle.DOLLAR_NUMERIC,
]
