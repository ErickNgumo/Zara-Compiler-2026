"""Regular-expression based lexical analysis for the Week 2 Zara subset."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re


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


class Lexer:
    """Scan the token categories explicitly named for Week 2 in the PDF."""

    KEYWORDS = frozenset({"if", "else", "do", "while", "for", "function", "method"})
    DATA_TYPES = frozenset({"Integer", "Float", "String", "Array", "Stack"})
    IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

    def tokenize(self, source: str) -> tuple[list[Token], list[LexicalError]]:
        """Return recognized tokens and recoverable errors for *source*."""

        tokens: list[Token] = []
        errors: list[LexicalError] = []
        offset = 0
        line = 1
        column = 1

        while offset < len(source):
            char = source[offset]
            if char.isspace():
                if char == "\n":
                    line += 1
                    column = 1
                else:
                    column += 1
                offset += 1
                continue

            match = self.IDENTIFIER.match(source, offset)
            if match:
                lexeme = match.group()
                token_type = (
                    TokenType.KEYWORD
                    if lexeme in self.KEYWORDS
                    else TokenType.DATA_TYPE
                    if lexeme in self.DATA_TYPES
                    else TokenType.IDENTIFIER
                )
                tokens.append(Token(token_type, lexeme, line, column))
                width = len(lexeme)
                offset += width
                column += width
                continue

            errors.append(LexicalError(f"Unsupported character {char!r}", line, column))
            offset += 1
            column += 1

        return tokens, errors
