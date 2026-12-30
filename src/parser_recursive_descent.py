"""Recursive descent parser for the shared Zara grammar."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from src.lexer import Token, TokenType
from src.parser_common import (
    Assignment,
    Attribute,
    BinaryExpression,
    Block,
    Call,
    ClassDeclaration,
    DoWhileStatement,
    Expression,
    ExpressionStatement,
    ForStatement,
    FunctionDeclaration,
    Identifier,
    Index,
    IfStatement,
    Literal,
    MethodDeclaration,
    NewObject,
    Parameter,
    ParseError,
    Program,
    ReturnStatement,
    Statement,
    SourceSpan,
    TypeRef,
    UnaryExpression,
    VariableDeclaration,
    decode_string_literal,
    is_assignment_target,
    token_symbol,
)


class RecursiveDescentParser:
    """Parse Zara tokens into the common syntax tree."""

    def __init__(self) -> None:
        self._tokens: Sequence[Token] = ()
        self._index = 0

    def parse(self, tokens: Sequence[Token]) -> Program:
        """Parse a complete token sequence, raising :class:`ParseError` on failure."""

        self._tokens = tokens
        self._index = 0
        items = []
        while self._current() is not None:
            if self._at("class"):
                items.append(self._parse_class())
            elif self._at("function"):
                items.append(self._parse_function())
            else:
                items.append(self._parse_statement())
        return self._mark(Program(tuple(items)), 0)

    def _current(self) -> Token | None:
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def _peek(self, distance: int = 1) -> Token | None:
        index = self._index + distance
        if index < len(self._tokens):
            return self._tokens[index]
        return None

    def _at(self, symbol: str) -> bool:
        token = self._current()
        return token is not None and token_symbol(token) == symbol

    def _advance(self) -> Token:
        token = self._current()
        if token is None:
            self._raise("Unexpected end of input")
        self._index += 1
        return token

    def _match(self, symbol: str) -> bool:
        if self._at(symbol):
            self._advance()
            return True
        return False

    def _expect(self, symbol: str) -> Token:
        if not self._at(symbol):
            self._raise(f"Expected {symbol!r}", (symbol,))
        return self._advance()

    def _expect_identifier(self) -> Token:
        token = self._current()
        if token is None or token.token_type is not TokenType.IDENTIFIER:
            self._raise("Expected an identifier", ("IDENTIFIER",))
        return self._advance()

    def _mark(self, node, start: int, end: int | None = None):
        """Attach the source range covered by tokens [start, end)."""
        stop = self._index if end is None else end
        if start >= stop:
            return node
        first, last = self._tokens[start], self._tokens[stop - 1]
        return replace(node, span=SourceSpan(
            first.line, first.column, last.line, last.column + len(last.lexeme)
        ))

    def _raise(self, message: str, expected: tuple[str, ...] = ()) -> None:
        token = self._current()
        if token is None:
            if self._tokens:
                last = self._tokens[-1]
                eof = (last.line, last.column + len(last.lexeme))
            else:
                eof = (1, 1)
            raise ParseError(message, expected=expected, eof_location=eof)
        raise ParseError(message, token, expected=expected)

    def _is_variable_declaration(self) -> bool:
        token = self._current()
        if token is None:
            return False
        if token.token_type is TokenType.DATA_TYPE:
            return True
        return (
            token.token_type is TokenType.IDENTIFIER
            and self._peek() is not None
            and self._peek().token_type is TokenType.IDENTIFIER
        )

    def _parse_type(self) -> TypeRef:
        start = self._index
        token = self._current()
        if token is None:
            self._raise("Expected a type")
        symbol = token_symbol(token)
        if token.token_type is TokenType.DATA_TYPE:
            self._advance()
            if symbol in {"Array", "Stack"}:
                self._expect("<")
                argument = self._parse_type()
                self._expect(">")
                return self._mark(TypeRef(symbol, (argument,)), start)
            return self._mark(TypeRef(symbol), start)
        if token.token_type is TokenType.IDENTIFIER:
            self._advance()
            return self._mark(TypeRef(token.lexeme), start)
        self._raise("Expected a type", ("Integer", "Float", "String", "Array", "Stack", "IDENTIFIER"))

    def _parse_variable_declaration(self) -> VariableDeclaration:
        start = self._index
        type_ref = self._parse_type()
        name = self._expect_identifier().lexeme
        initializer = self._parse_expression() if self._match("=") else None
        return self._mark(VariableDeclaration(type_ref, name, initializer), start)

    def _parse_class(self) -> ClassDeclaration:
        start = self._index
        self._expect("class")
        name = self._expect_identifier().lexeme
        superclass = None
        if self._match("extends"):
            superclass = self._expect_identifier().lexeme
        self._expect("{")
        members: list[VariableDeclaration | MethodDeclaration] = []
        while not self._at("}"):
            if self._current() is None:
                self._raise("Expected '}' to close class body", ("}",))
            if self._at("method"):
                members.append(self._parse_method())
            else:
                members.append(self._parse_variable_declaration())
                self._expect(";")
        self._expect("}")
        return self._mark(ClassDeclaration(name, superclass, tuple(members)), start)

    def _parse_function(self) -> FunctionDeclaration:
        start = self._index
        self._expect("function")
        return_type = self._parse_type()
        name = self._expect_identifier().lexeme
        parameters = self._parse_parameters()
        body = self._parse_block()
        return self._mark(FunctionDeclaration(return_type, name, parameters, body), start)

    def _parse_method(self) -> MethodDeclaration:
        start = self._index
        self._expect("method")
        return_type = self._parse_type()
        name = self._expect_identifier().lexeme
        parameters = self._parse_parameters()
        body = self._parse_block()
        return self._mark(MethodDeclaration(return_type, name, parameters, body), start)

    def _parse_parameters(self) -> tuple[Parameter, ...]:
        self._expect("(")
        parameters = []
        if not self._at(")"):
            while True:
                start = self._index
                type_ref = self._parse_type()
                name_token = self._expect_identifier()
                parameters.append(replace(
                    self._mark(Parameter(name_token.lexeme, type_ref), start),
                    name_span=_token_span(name_token),
                ))
                if not self._match(","):
                    break
        self._expect(")")
        return tuple(parameters)

    def _parse_block(self) -> Block:
        start = self._index
        self._expect("{")
        statements = []
        while not self._at("}"):
            if self._current() is None:
                self._raise("Expected '}' to close block", ("}",))
            statements.append(self._parse_statement())
        self._expect("}")
        return self._mark(Block(tuple(statements)), start)

    def _parse_statement(self) -> Statement:
        start = self._index
        if self._is_variable_declaration():
            declaration = self._parse_variable_declaration()
            self._expect(";")
            return self._mark(declaration, start)
        if self._at("{"):
            return self._parse_block()
        if self._at("if"):
            return self._parse_if()
        if self._at("for"):
            return self._parse_for()
        if self._at("do"):
            return self._parse_do_while()
        if self._at("return"):
            self._advance()
            value = self._parse_expression()
            self._expect(";")
            return self._mark(ReturnStatement(value), start)

        expression = self._parse_expression()
        if self._match("="):
            if not is_assignment_target(expression):
                self._raise("Assignment target must be a variable or field")
            value = self._parse_expression()
            self._expect(";")
            return self._mark(Assignment(expression, value), start)
        self._expect(";")
        return self._mark(ExpressionStatement(expression), start)

    def _parse_if(self) -> IfStatement:
        start = self._index
        self._expect("if")
        self._expect("(")
        condition = self._parse_expression()
        self._expect(")")
        then_branch = self._parse_block()
        else_branch: Block | IfStatement | None = None
        if self._match("else"):
            else_branch = self._parse_if() if self._at("if") else self._parse_block()
        return self._mark(IfStatement(condition, then_branch, else_branch), start)

    def _parse_for(self) -> ForStatement:
        start = self._index
        self._expect("for")
        self._expect("(")
        initializer: VariableDeclaration | Assignment | None = None
        if not self._at(";"):
            if self._is_variable_declaration():
                initializer = self._parse_variable_declaration()
            else:
                initializer = self._parse_assignment()
        self._expect(";")
        condition = None if self._at(";") else self._parse_expression()
        self._expect(";")
        update = None if self._at(")") else self._parse_assignment()
        self._expect(")")
        return self._mark(ForStatement(initializer, condition, update, self._parse_block()), start)

    def _parse_assignment(self) -> Assignment:
        start = self._index
        target = self._parse_postfix()
        if not is_assignment_target(target):
            self._raise("Assignment target must be a variable or field")
        self._expect("=")
        return self._mark(Assignment(target, self._parse_expression()), start)

    def _parse_do_while(self) -> DoWhileStatement:
        start = self._index
        self._expect("do")
        body = self._parse_block()
        self._expect("while")
        self._expect("(")
        condition = self._parse_expression()
        self._expect(")")
        self._expect(";")
        return self._mark(DoWhileStatement(body, condition), start)

    def _parse_expression(self) -> Expression:
        return self._parse_equality()

    def _parse_equality(self) -> Expression:
        expression = self._parse_comparison()
        while self._at("=="):
            operator = self._advance()
            right = self._parse_comparison()
            expression = replace(BinaryExpression("==", expression, right,
                                                  operator_span=_token_span(operator)),
                                 span=_joined_span(expression, right))
        return expression

    def _parse_comparison(self) -> Expression:
        expression = self._parse_additive()
        while self._at(">"):
            operator = self._advance()
            right = self._parse_additive()
            expression = replace(BinaryExpression(">", expression, right,
                                                  operator_span=_token_span(operator)),
                                 span=_joined_span(expression, right))
        return expression

    def _parse_additive(self) -> Expression:
        expression = self._parse_multiplicative()
        while self._at("-"):
            operator = self._advance()
            right = self._parse_multiplicative()
            expression = replace(BinaryExpression("-", expression, right,
                                                  operator_span=_token_span(operator)),
                                 span=_joined_span(expression, right))
        return expression

    def _parse_multiplicative(self) -> Expression:
        expression = self._parse_unary()
        while self._at("*") or self._at("/"):
            operator = self._advance()
            right = self._parse_unary()
            expression = replace(BinaryExpression(operator.lexeme, expression, right,
                                                  operator_span=_token_span(operator)),
                                 span=_joined_span(expression, right))
        return expression

    def _parse_unary(self) -> Expression:
        if self._at("-"):
            operator = self._advance()
            operand = self._parse_unary()
            return replace(UnaryExpression("-", operand), span=_joined_span_from_token(operator, operand))
        return self._parse_postfix()

    def _parse_postfix(self) -> Expression:
        expression = self._parse_primary()
        while True:
            if self._match("("):
                arguments = self._parse_arguments_after_open()
                expression = replace(Call(expression, arguments), span=_joined_span(expression, self._tokens[self._index - 1]))
            elif self._match("."):
                token = self._expect_identifier()
                expression = replace(Attribute(expression, token.lexeme), span=_joined_span(expression, token))
            elif self._match("["):
                index = self._parse_expression()
                closing = self._expect("]")
                expression = replace(Index(expression, index), span=_joined_span(expression, closing))
            else:
                return expression

    def _parse_primary(self) -> Expression:
        start = self._index
        token = self._current()
        if token is None:
            self._raise("Expected an expression")
        if token.token_type is TokenType.IDENTIFIER:
            self._advance()
            return self._mark(Identifier(token.lexeme), self._index - 1)
        if token.token_type is TokenType.INTEGER_LITERAL:
            self._advance()
            return self._mark(Literal(int(token.lexeme), TokenType.INTEGER_LITERAL.value), self._index - 1)
        if token.token_type is TokenType.FLOAT_LITERAL:
            self._advance()
            return self._mark(Literal(float(token.lexeme), TokenType.FLOAT_LITERAL.value), self._index - 1)
        if token.token_type is TokenType.STRING_LITERAL:
            self._advance()
            return self._mark(Literal(decode_string_literal(token.lexeme), TokenType.STRING_LITERAL.value), self._index - 1)
        if self._match("("):
            expression = self._parse_expression()
            self._expect(")")
            return expression
        if self._match("new"):
            class_name = self._expect_identifier().lexeme
            self._expect("(")
            result = NewObject(class_name, self._parse_arguments_after_open())
            return self._mark(result, start)
        self._raise(
            "Expected an expression",
            ("IDENTIFIER", "INTEGER_LITERAL", "FLOAT_LITERAL", "STRING_LITERAL", "(", "new"),
        )

    def _parse_arguments_after_open(self) -> tuple[Expression, ...]:
        arguments = []
        if not self._at(")"):
            while True:
                arguments.append(self._parse_expression())
                if not self._match(","):
                    break
        self._expect(")")
        return tuple(arguments)


def _joined_span(left, right) -> SourceSpan | None:
    left_span = left.span if hasattr(left, "span") else None
    right_span = right.span if hasattr(right, "span") else None
    if left_span is None or right_span is None:
        if left_span is not None and hasattr(right, "line"):
            return SourceSpan(left_span.start_line, left_span.start_column, right.line, right.column + len(right.lexeme))
        return left_span or right_span
    return SourceSpan(left_span.start_line, left_span.start_column, right_span.end_line, right_span.end_column)


def _token_span(token: Token) -> SourceSpan:
    return SourceSpan(token.line, token.column, token.line, token.column + len(token.lexeme))


def _joined_span_from_token(token: Token, right) -> SourceSpan | None:
    right_span = right.span if hasattr(right, "span") else None
    if right_span is None:
        return None
    return SourceSpan(token.line, token.column, right_span.end_line, right_span.end_column)

def main(argv: Sequence[str] | None = None) -> int:
    """Run the recursive descent parser on a Zara source file."""

    from src.parser_common import run_parser_cli

    return run_parser_cli(
        RecursiveDescentParser,
        "Parse a Zara source file with recursive descent",
        argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
