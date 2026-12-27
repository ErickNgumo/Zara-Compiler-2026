"""Regular-expression based lexical analysis for the Week 2 Zara subset."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
import argparse
from pathlib import Path
from typing import Sequence


class TokenType(str, Enum):
    """Token categories required by the Week 2 assignment."""

    KEYWORD = "KEYWORD"
    DATA_TYPE = "DATA_TYPE"
    IDENTIFIER = "IDENTIFIER"
    INTEGER_LITERAL = "INTEGER_LITERAL"
    FLOAT_LITERAL = "FLOAT_LITERAL"
    STRING_LITERAL = "STRING_LITERAL"
    OPERATOR = "OPERATOR"
    PUNCTUATION = "PUNCTUATION"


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

    KEYWORDS = frozenset(
        {
            "if",
            "else",
            "do",
            "while",
            "for",
            "function",
            "method",
            "return",
            "class",
            "extends",
            "new",
        }
    )
    DATA_TYPES = frozenset({"Integer", "Float", "String", "Array", "Stack"})
    IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
    NUMBER = re.compile(r"(?:[0-9]+\.[0-9]+|[0-9]+)")
    OPERATORS = ("==", "=", "*", "/", "-", ">")
    PUNCTUATION = frozenset({"(", ")", "{", "}", "[", "]", ",", ";", ".", "<"})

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
                if char in "\r\n":
                    line += 1
                    column = 1
                    if char == "\r" and offset + 1 < len(source) and source[offset + 1] == "\n":
                        offset += 1
                else:
                    column += 1
                offset += 1
                continue

            if char == '"':
                start = offset
                start_column = column
                cursor = offset + 1
                while cursor < len(source) and source[cursor] not in "\r\n\"":
                    if source[cursor] == "\\" and cursor + 1 < len(source):
                        cursor += 2
                    else:
                        cursor += 1
                if cursor < len(source) and source[cursor] == '"':
                    cursor += 1
                    lexeme = source[start:cursor]
                    tokens.append(Token(TokenType.STRING_LITERAL, lexeme, line, start_column))
                    offset = cursor
                    column += len(lexeme)
                else:
                    errors.append(
                        LexicalError("Unterminated string literal", line, start_column)
                    )
                    offset = cursor
                    column += cursor - start
                continue

            operator = next(
                (candidate for candidate in self.OPERATORS if source.startswith(candidate, offset)),
                None,
            )
            if operator is not None:
                tokens.append(Token(TokenType.OPERATOR, operator, line, column))
                offset += len(operator)
                column += len(operator)
                continue

            if char in self.PUNCTUATION:
                tokens.append(Token(TokenType.PUNCTUATION, char, line, column))
                offset += 1
                column += 1
                continue

            if char.isdigit():
                match = self.NUMBER.match(source, offset)
                assert match is not None
                lexeme = match.group()
                end = match.end()
                if end < len(source) and (source[end].isalnum() or source[end] in "_."):
                    malformed_end = end + 1
                    while malformed_end < len(source) and (
                        source[malformed_end].isalnum() or source[malformed_end] in "_."
                    ):
                        malformed_end += 1
                    malformed = source[offset:malformed_end]
                    errors.append(
                        LexicalError(f"Malformed numeric literal {malformed!r}", line, column)
                    )
                    offset = malformed_end
                    column += len(malformed)
                    continue
                token_type = (
                    TokenType.FLOAT_LITERAL if "." in lexeme else TokenType.INTEGER_LITERAL
                )
                tokens.append(Token(token_type, lexeme, line, column))
                offset = end
                column += len(lexeme)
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


def main(argv: Sequence[str] | None = None) -> int:
    """Print tokens and lexical errors for a UTF-8 source file."""

    parser = argparse.ArgumentParser(description="Tokenize a Week 2 Zara source file")
    parser.add_argument("source", type=Path, help="path to the Zara source file")
    args = parser.parse_args(argv)
    source = args.source.read_text(encoding="utf-8")
    tokens, errors = Lexer().tokenize(source)

    for token in tokens:
        print(f"{token.line}:{token.column} {token.token_type.value} {token.lexeme!r}")
    for error in errors:
        print(f"{error.line}:{error.column} lexical error: {error.message}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
