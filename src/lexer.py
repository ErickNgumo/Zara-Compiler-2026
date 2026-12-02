"""Regular-expression based lexical analysis for the Week 2 Zara subset."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class TokenType(str, Enum):
    """Token categories required by the Week 2 assignment."""

    KEYWORD = "KEYWORD"
    DATA_TYPE = "DATA_TYPE"
    IDENTIFIER = "IDENTIFIER"
    INTEGER_LITERAL = "INTEGER_LITERAL"
    FLOAT_LITERAL = "FLOAT_LITERAL"
    STRING_LITERAL = "STRING_LITERAL"
    OPERATOR = "OPERATOR"


@dataclass(frozen=True)
class Token:
    """A recognized lexeme and its one-based source location."""

    token_type: TokenType
    lexeme: str
    line: int
    column: int


@dataclass(frozen=True)
class LexicalError:
    """A recoverable lexical error with its one-based source location."""

    message: str
    line: int
    column: int
