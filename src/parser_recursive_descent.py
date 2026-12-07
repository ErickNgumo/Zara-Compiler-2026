"""Recursive descent parser for the shared Zara grammar."""

from __future__ import annotations

from collections.abc import Sequence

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
    IfStatement,
    Literal,
    MethodDeclaration,
    NewObject,
    Parameter,
    ParseError,
    Program,
    ReturnStatement,
    Statement,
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
        return Program(tuple(items))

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
                return TypeRef(symbol, (argument,))
            return TypeRef(symbol)
        if token.token_type is TokenType.IDENTIFIER:
            self._advance()
            return TypeRef(token.lexeme)
        self._raise("Expected a type", ("Integer", "Float", "String", "Array", "Stack", "IDENTIFIER"))

    def _parse_variable_declaration(self) -> VariableDeclaration:
        type_ref = self._parse_type()
        name = self._expect_identifier().lexeme
        initializer = self._parse_expression() if self._match("=") else None
        return VariableDeclaration(type_ref, name, initializer)

    def _parse_class(self) -> ClassDeclaration:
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
        return ClassDeclaration(name, superclass, tuple(members))

    def _parse_function(self) -> FunctionDeclaration:
        self._expect("function")
        return_type = self._parse_type()
        name = self._expect_identifier().lexeme
        parameters = self._parse_parameters()
        body = self._parse_block()
        return FunctionDeclaration(return_type, name, parameters, body)

    def _parse_method(self) -> MethodDeclaration:
        self._expect("method")
        return_type = self._parse_type()
        name = self._expect_identifier().lexeme
        parameters = self._parse_parameters()
        body = self._parse_block()
        return MethodDeclaration(return_type, name, parameters, body)

    def _parse_parameters(self) -> tuple[Parameter, ...]:
        self._expect("(")
        parameters = []
        if not self._at(")"):
            while True:
                type_ref = self._parse_type()
                name = self._expect_identifier().lexeme
                parameters.append(Parameter(name, type_ref))
                if not self._match(","):
                    break
        self._expect(")")
        return tuple(parameters)

    def _parse_block(self) -> Block:
        self._expect("{")
        statements = []
        while not self._at("}"):
            if self._current() is None:
                self._raise("Expected '}' to close block", ("}",))
            statements.append(self._parse_statement())
        self._expect("}")
        return Block(tuple(statements))

    def _parse_statement(self) -> Statement:
        if self._is_variable_declaration():
            declaration = self._parse_variable_declaration()
            self._expect(";")
            return declaration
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
            return ReturnStatement(value)

        expression = self._parse_expression()
        if self._match("="):
            if not is_assignment_target(expression):
                self._raise("Assignment target must be a variable or field")
            value = self._parse_expression()
            self._expect(";")
            return Assignment(expression, value)
        self._expect(";")
        return ExpressionStatement(expression)

    def _parse_if(self) -> IfStatement:
        self._expect("if")
        self._expect("(")
        condition = self._parse_expression()
        self._expect(")")
        then_branch = self._parse_block()
        else_branch: Block | IfStatement | None = None
        if self._match("else"):
            else_branch = self._parse_if() if self._at("if") else self._parse_block()
        return IfStatement(condition, then_branch, else_branch)

    def _parse_for(self) -> ForStatement:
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
        return ForStatement(initializer, condition, update, self._parse_block())

    def _parse_assignment(self) -> Assignment:
        target = self._parse_postfix()
        if not is_assignment_target(target):
            self._raise("Assignment target must be a variable or field")
        self._expect("=")
        return Assignment(target, self._parse_expression())

    def _parse_do_while(self) -> DoWhileStatement:
        self._expect("do")
        body = self._parse_block()
        self._expect("while")
        self._expect("(")
        condition = self._parse_expression()
        self._expect(")")
        self._expect(";")
        return DoWhileStatement(body, condition)

    def _parse_expression(self) -> Expression:
        return self._parse_equality()

    def _parse_equality(self) -> Expression:
        expression = self._parse_comparison()
        while self._match("=="):
            expression = BinaryExpression("==", expression, self._parse_comparison())
        return expression

    def _parse_comparison(self) -> Expression:
        expression = self._parse_additive()
        while self._match(">"):
            expression = BinaryExpression(">", expression, self._parse_additive())
        return expression

    def _parse_additive(self) -> Expression:
        expression = self._parse_multiplicative()
        while self._match("-"):
            expression = BinaryExpression("-", expression, self._parse_multiplicative())
        return expression

    def _parse_multiplicative(self) -> Expression:
        expression = self._parse_unary()
        while self._at("*") or self._at("/"):
            operator = self._advance().lexeme
            expression = BinaryExpression(operator, expression, self._parse_unary())
        return expression

    def _parse_unary(self) -> Expression:
        if self._match("-"):
            return UnaryExpression("-", self._parse_unary())
        return self._parse_postfix()

    def _parse_postfix(self) -> Expression:
        expression = self._parse_primary()
        while True:
            if self._match("("):
                arguments = self._parse_arguments_after_open()
                expression = Call(expression, arguments)
            elif self._match("."):
                expression = Attribute(expression, self._expect_identifier().lexeme)
            else:
                return expression

    def _parse_primary(self) -> Expression:
        token = self._current()
        if token is None:
            self._raise("Expected an expression")
        if token.token_type is TokenType.IDENTIFIER:
            self._advance()
            return Identifier(token.lexeme)
        if token.token_type is TokenType.INTEGER_LITERAL:
            self._advance()
            return Literal(int(token.lexeme), TokenType.INTEGER_LITERAL.value)
        if token.token_type is TokenType.FLOAT_LITERAL:
            self._advance()
            return Literal(float(token.lexeme), TokenType.FLOAT_LITERAL.value)
        if token.token_type is TokenType.STRING_LITERAL:
            self._advance()
            return Literal(decode_string_literal(token.lexeme), TokenType.STRING_LITERAL.value)
        if self._match("("):
            expression = self._parse_expression()
            self._expect(")")
            return expression
        if self._match("new"):
            class_name = self._expect_identifier().lexeme
            self._expect("(")
            return NewObject(class_name, self._parse_arguments_after_open())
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
