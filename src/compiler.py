"""Small command-line pipeline: lexer, parser, semantic pass, and SDT."""

from __future__ import annotations

import argparse
from pathlib import Path
from collections.abc import Sequence

from src.lexer import Lexer
from src.parser_common import ParseError, Program
from src.parser_recursive_descent import RecursiveDescentParser
from src.semantic_analysis import Diagnostic, SemanticAnalyzer
from src.sdt import Translator, format_instructions


def compile_source(source: str) -> tuple[Program | None, tuple[Diagnostic, ...], str | None]:
    tokens, lexical_errors = Lexer().tokenize(source)
    for error in lexical_errors:
        print(f"{error.line}:{error.column} LEX: {error.message}")
    if lexical_errors:
        return None, (), None
    print("TOKENS:")
    for token in tokens:
        print(f"{token.line}:{token.column} {token.token_type.value} {token.lexeme!r}")
    try:
        tree = RecursiveDescentParser().parse(tokens)
    except ParseError as error:
        print(error)
        return None, (), None
    diagnostics = SemanticAnalyzer().analyze(tree)
    print("SEMANTIC CHECK:")
    for diagnostic in diagnostics:
        print(diagnostic)
    if diagnostics:
        print(f"Rejected: {len(diagnostics)} semantic error(s)")
        return tree, diagnostics, None
    print("No semantic errors")
    instructions = Translator().translate(tree, diagnostics)
    return tree, diagnostics, format_instructions(instructions)


def main(argv: Sequence[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="Compile a Zara source file through Week 6 SDT")
    cli.add_argument("source", type=Path)
    args = cli.parse_args(argv)
    source = args.source.read_text(encoding="utf-8")
    tree, diagnostics, output = compile_source(source)
    if tree is None:
        return 1
    print("AST:")
    print(tree)
    if diagnostics:
        return 1
    print("TAC:")
    print(output or "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
