"""Shared syntax tree, parser errors, and grammar for Zara parsers."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from collections.abc import Callable, Sequence
from typing import Protocol

from src.lexer import Lexer, Token, TokenType


@dataclass(frozen=True)
class SourceSpan:
    """Inclusive start and exclusive end source coordinates."""

    start_line: int
    start_column: int
    end_line: int
    end_column: int


@dataclass(frozen=True, kw_only=True)
class ASTNode:
    """Base type for nodes shared by both parsers, with optional source span."""

    span: SourceSpan | None = field(default=None, compare=False)


@dataclass(frozen=True)
class TypeRef(ASTNode):
    """A primitive, collection, or user-defined type."""

    name: str
    arguments: tuple[TypeRef, ...] = ()


class Statement(ASTNode):
    """Base type for executable declarations and statements."""


class Expression(ASTNode):
    """Base type for expression nodes."""


@dataclass(frozen=True)
class Program(ASTNode):
    """Top-level declarations and statements, in source order."""

    items: tuple[ASTNode, ...]


@dataclass(frozen=True)
class Parameter(ASTNode):
    name: str
    type_ref: TypeRef
    name_span: SourceSpan | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class VariableDeclaration(Statement):
    type_ref: TypeRef
    name: str
    initializer: Expression | None = None


@dataclass(frozen=True)
class FunctionDeclaration(Statement):
    return_type: TypeRef
    name: str
    parameters: tuple[Parameter, ...]
    body: Block


@dataclass(frozen=True)
class MethodDeclaration(ASTNode):
    return_type: TypeRef
    name: str
    parameters: tuple[Parameter, ...]
    body: Block


@dataclass(frozen=True)
class ClassDeclaration(Statement):
    name: str
    superclass: str | None
    members: tuple[VariableDeclaration | MethodDeclaration, ...]


@dataclass(frozen=True)
class Block(Statement):
    statements: tuple[Statement, ...]


@dataclass(frozen=True)
class Assignment(Statement):
    target: Expression
    value: Expression


@dataclass(frozen=True)
class ExpressionStatement(Statement):
    expression: Expression


@dataclass(frozen=True)
class ReturnStatement(Statement):
    value: Expression


@dataclass(frozen=True)
class IfStatement(Statement):
    condition: Expression
    then_branch: Block
    else_branch: Block | IfStatement | None


@dataclass(frozen=True)
class ForStatement(Statement):
    initializer: VariableDeclaration | Assignment | None
    condition: Expression | None
    update: Assignment | None
    body: Block


@dataclass(frozen=True)
class DoWhileStatement(Statement):
    body: Block
    condition: Expression


@dataclass(frozen=True)
class Identifier(Expression):
    name: str


@dataclass(frozen=True)
class Literal(Expression):
    value: int | float | str
    literal_type: str


@dataclass(frozen=True)
class BinaryExpression(Expression):
    operator: str
    left: Expression
    right: Expression
    operator_span: SourceSpan | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class UnaryExpression(Expression):
    operator: str
    operand: Expression


@dataclass(frozen=True)
class Attribute(Expression):
    owner: Expression
    name: str


@dataclass(frozen=True)
class Call(Expression):
    callee: Expression
    arguments: tuple[Expression, ...]


@dataclass(frozen=True)
class NewObject(Expression):
    class_name: str
    arguments: tuple[Expression, ...]


@dataclass(frozen=True)
class Index(Expression):
    owner: Expression
    index: Expression


class ParseError(Exception):
    """A syntax error at a one-based source location."""

    def __init__(
        self,
        message: str,
        token: Token | None = None,
        *,
        expected: tuple[str, ...] = (),
        eof_location: tuple[int, int] = (1, 1),
    ) -> None:
        self.message = message
        self.token = token
        self.expected = expected
        self.line, self.column = (
            (token.line, token.column) if token is not None else eof_location
        )
        actual = f" {token.lexeme!r}" if token is not None else " end of input"
        detail = f" at {self.line}:{self.column}: {message}; found{actual}"
        if expected:
            detail += f"; expected {', '.join(expected)}"
        super().__init__(detail)


class TokenParser(Protocol):
    def parse(self, tokens: Sequence[Token]) -> Program: ...


def run_parser_cli(
    parser_factory: Callable[[], TokenParser],
    description: str,
    argv: Sequence[str] | None = None,
    *,
    show_trace: bool = False,
) -> int:
    """Run a parser module against a UTF-8 Zara source file."""

    cli = argparse.ArgumentParser(description=description)
    cli.add_argument("source", type=Path, help="path to the Zara source file")
    args = cli.parse_args(argv)
    source = args.source.read_text(encoding="utf-8")
    tokens, lexical_errors = Lexer().tokenize(source)
    for error in lexical_errors:
        print(f"{error.line}:{error.column} lexical error: {error.message}")
    if lexical_errors:
        return 1

    parser = parser_factory()
    try:
        program = parser.parse(tokens)
    except ParseError as error:
        print(error)
        return 1
    print(program)
    if show_trace:
        trace = getattr(parser, "last_trace", None)
        if trace is None:
            raise RuntimeError("The selected parser does not expose a parse trace")
        for operation in trace:
            print(operation)
    return 0


def token_symbol(token: Token) -> str:
    """Map a lexer token to the terminal spelling used by the grammar."""

    if token.token_type in {TokenType.KEYWORD, TokenType.DATA_TYPE, TokenType.OPERATOR}:
        return token.lexeme
    if token.token_type is TokenType.PUNCTUATION:
        return token.lexeme
    return token.token_type.value


def decode_string_literal(lexeme: str) -> str:
    """Unescape the lexer rule that treats backslash as escaping one character."""

    content = lexeme[1:-1]
    result = []
    index = 0
    while index < len(content):
        if content[index] == "\\" and index + 1 < len(content):
            index += 1
        result.append(content[index])
        index += 1
    return "".join(result)


def is_assignment_target(expression: Expression) -> bool:
    """Return whether an expression is a variable or a field-access path."""

    return isinstance(expression, Identifier) or (
        isinstance(expression, Attribute) and is_assignment_target(expression.owner)
    ) or (
        isinstance(expression, Index) and is_assignment_target(expression.owner)
    )


@dataclass(frozen=True)
class Production:
    lhs: str
    rhs: tuple[str, ...]
    action: str


def _p(lhs: str, rhs: str, action: str) -> Production:
    return Production(lhs, tuple(rhs.split()) if rhs else (), action)


# This single production set drives the shift-reduce parser and documents the
# language accepted by both implementations. Recursive descent methods follow
# the same precedence and statement productions.
LR_PRODUCTIONS: tuple[Production, ...] = (
    _p("Program", "Items", "program"),
    _p("Items", "Items Item", "items_append"),
    _p("Items", "", "items_empty"),
    _p("Item", "ClassDecl", "pass"),
    _p("Item", "FunctionDecl", "pass"),
    _p("Item", "Statement", "pass"),
    _p("ClassDecl", "class IDENTIFIER Inheritance { Members }", "class_decl"),
    _p("Inheritance", "extends IDENTIFIER", "inheritance"),
    _p("Inheritance", "", "none"),
    _p("Members", "Members Member", "members_append"),
    _p("Members", "", "members_empty"),
    _p("Member", "VarDecl ;", "member_field"),
    _p("Member", "MethodDecl", "pass"),
    _p("MethodDecl", "method Type IDENTIFIER ( ParametersOpt ) Block", "method_decl"),
    _p("FunctionDecl", "function Type IDENTIFIER ( ParametersOpt ) Block", "function_decl"),
    _p("ParametersOpt", "Parameters", "pass"),
    _p("ParametersOpt", "", "items_empty"),
    _p("Parameters", "Parameters , Parameter", "items_append"),
    _p("Parameters", "Parameter", "items_single"),
    _p("Parameter", "Type IDENTIFIER", "parameter"),
    _p("Type", "Integer", "type_integer"),
    _p("Type", "Float", "type_float"),
    _p("Type", "String", "type_string"),
    _p("Type", "Array < Type >", "type_array"),
    _p("Type", "Stack < Type >", "type_stack"),
    _p("Type", "IDENTIFIER", "type_named"),
    _p("Statement", "VarDecl ;", "pass"),
    _p("Statement", "Assignment ;", "pass"),
    _p("Statement", "Expr ;", "expression_statement"),
    _p("Statement", "ReturnStmt", "pass"),
    _p("Statement", "IfStmt", "pass"),
    _p("Statement", "ForStmt", "pass"),
    _p("Statement", "DoWhileStmt", "pass"),
    _p("Statement", "Block", "pass"),
    _p("VarDecl", "Type IDENTIFIER Initializer", "var_decl"),
    _p("Initializer", "= Expr", "initializer"),
    _p("Initializer", "", "none"),
    _p("Assignment", "Postfix = Expr", "assignment"),
    _p("ReturnStmt", "return Expr ;", "return"),
    _p("IfStmt", "if ( Expr ) Block ElseOpt", "if"),
    _p("ElseOpt", "else Block", "else_block"),
    _p("ElseOpt", "else IfStmt", "else_if"),
    _p("ElseOpt", "", "none"),
    _p("ForStmt", "for ( ForInit ; ExprOpt ; AssignmentOpt ) Block", "for"),
    _p("ForInit", "VarDecl", "pass"),
    _p("ForInit", "Assignment", "pass"),
    _p("ForInit", "", "none"),
    _p("ExprOpt", "Expr", "pass"),
    _p("ExprOpt", "", "none"),
    _p("AssignmentOpt", "Assignment", "pass"),
    _p("AssignmentOpt", "", "none"),
    _p("DoWhileStmt", "do Block while ( Expr ) ;", "do_while"),
    _p("Block", "{ Statements }", "block"),
    _p("Statements", "Statements Statement", "items_append"),
    _p("Statements", "", "items_empty"),
    _p("Expr", "Equality", "pass"),
    _p("Equality", "Equality == Comparison", "binary_eq"),
    _p("Equality", "Comparison", "pass"),
    _p("Comparison", "Comparison > Additive", "binary_gt"),
    _p("Comparison", "Additive", "pass"),
    _p("Additive", "Additive - Multiplicative", "binary_minus"),
    _p("Additive", "Multiplicative", "pass"),
    _p("Multiplicative", "Multiplicative * Unary", "binary_times"),
    _p("Multiplicative", "Multiplicative / Unary", "binary_divide"),
    _p("Multiplicative", "Unary", "pass"),
    _p("Unary", "- Unary", "unary_minus"),
    _p("Unary", "Postfix", "pass"),
    _p("Postfix", "Postfix ( ArgumentsOpt )", "call"),
    _p("Postfix", "Postfix . IDENTIFIER", "attribute"),
    _p("Postfix", "Postfix [ Expr ]", "index"),
    _p("Postfix", "Primary", "pass"),
    _p("Primary", "IDENTIFIER", "identifier"),
    _p("Primary", "INTEGER_LITERAL", "literal_integer"),
    _p("Primary", "FLOAT_LITERAL", "literal_float"),
    _p("Primary", "STRING_LITERAL", "literal_string"),
    _p("Primary", "( Expr )", "parenthesized"),
    _p("Primary", "new IDENTIFIER ( ArgumentsOpt )", "new_object"),
    _p("ArgumentsOpt", "Arguments", "pass"),
    _p("ArgumentsOpt", "", "items_empty"),
    _p("Arguments", "Arguments , Expr", "items_append"),
    _p("Arguments", "Expr", "items_single"),
)


