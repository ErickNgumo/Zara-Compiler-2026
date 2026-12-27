"""Syntax-directed translation from semantically valid Zara AST to structured TAC."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypeAlias

from src.parser_common import (
    Assignment, Attribute, BinaryExpression, Block, Call, ClassDeclaration,
    DoWhileStatement, Expression, ExpressionStatement, ForStatement,
    FunctionDeclaration, Identifier, IfStatement, Index, Literal,
    MethodDeclaration, NewObject, Program, ReturnStatement, UnaryExpression,
    VariableDeclaration,
)
from src.semantic_analysis import Diagnostic


Operand: TypeAlias = str | int | float


@dataclass(frozen=True)
class Instruction:
    """One target independent TAC operation.

    ``result`` is the destination temporary/name when the operation produces
    a value. ``operands`` are ordered source operands; labels are operands of
    ``goto`` and the final operand of conditional branches.
    """

    opcode: str
    result: str | None = None
    operands: tuple[Operand, ...] = ()


class TranslationError(ValueError):
    """Raised when translation is requested for an invalid semantic result."""


class Translator:
    def __init__(self) -> None:
        self._instructions: list[Instruction] = []
        self._temp = 0
        self._label = 0
        self._binding = 0
        self._environments: list[dict[str, str]] = [{}]
        self._classes: dict[str, ClassDeclaration] = {}
        self._current_class: str | None = None

    def translate(self, program: Program, diagnostics: tuple[Diagnostic, ...] | list[Diagnostic]) -> tuple[Instruction, ...]:
        """Translate only after the caller supplies a clean semantic result."""
        if diagnostics:
            raise TranslationError("SDT requires a program with no semantic errors")
        self._instructions = []
        self._temp = self._label = 0
        self._binding = 0
        self._environments = [{}]
        self._classes = {item.name: item for item in program.items
                         if isinstance(item, ClassDeclaration)}
        self._current_class = None
        for item in program.items:
            self._statement(item)
        return tuple(self._instructions)

    def _fresh_temp(self) -> str:
        self._temp += 1
        return f"$t{self._temp}"

    def _declare(self, name: str) -> str:
        """Assign a TAC-only storage name, distinct from every Zara identifier."""
        self._binding += 1
        location = f"$v{self._binding}"
        self._environments[-1][name] = location
        return location

    def _resolve(self, name: str) -> str | None:
        for environment in reversed(self._environments):
            if name in environment:
                return environment[name]
        return None

    def _push_scope(self) -> None:
        self._environments.append({})

    def _pop_scope(self) -> None:
        self._environments.pop()

    def _is_class_field(self, name: str) -> bool:
        current = self._current_class
        visited: set[str] = set()
        while current is not None and current not in visited:
            visited.add(current)
            declaration = self._classes.get(current)
            if declaration is None:
                return False
            if any(isinstance(member, VariableDeclaration) and member.name == name
                   for member in declaration.members):
                return True
            current = declaration.superclass
        return False

    def _fresh_label(self, stem: str = "L") -> str:
        self._label += 1
        return f"{stem}{self._label}"

    def _emit(self, opcode: str, result: str | None = None, *operands: Operand) -> None:
        self._instructions.append(Instruction(opcode, result, tuple(operands)))

    def _statement(self, node: object) -> None:
        if isinstance(node, VariableDeclaration):
            location = self._declare(node.name)
            if node.initializer is not None:
                value = self._expression(node.initializer)
                self._emit("assign", location, value)
        elif isinstance(node, Assignment):
            if isinstance(node.target, Identifier):
                value = self._expression(node.value)
                location = self._resolve(node.target.name)
                if location is not None:
                    self._emit("assign", location, value)
                elif self._is_class_field(node.target.name):
                    self._emit("store_field", None, "$this", node.target.name, value)
            elif isinstance(node.target, Attribute):
                owner = self._expression(node.target.owner)
                value = self._expression(node.value)
                self._emit("store_field", None, owner, node.target.name, value)
            elif isinstance(node.target, Index):
                owner = self._expression(node.target.owner)
                index = self._expression(node.target.index)
                value = self._expression(node.value)
                self._emit("store_index", None, owner, index, value)
        elif isinstance(node, ExpressionStatement):
            self._expression(node.expression)
        elif isinstance(node, ReturnStatement):
            self._emit("return", None, self._expression(node.value))
        elif isinstance(node, Block):
            self._push_scope()
            try:
                for statement in node.statements:
                    self._statement(statement)
            finally:
                self._pop_scope()
        elif isinstance(node, IfStatement):
            otherwise = self._fresh_label("else")
            done = self._fresh_label("endif")
            self._condition(node.condition, otherwise)
            self._statement(node.then_branch)
            if node.else_branch is not None:
                self._emit("goto", None, done)
                self._emit("label", None, otherwise)
                self._statement(node.else_branch)
                self._emit("label", None, done)
            else:
                self._emit("label", None, otherwise)
        elif isinstance(node, ForStatement):
            self._push_scope()
            try:
                if node.initializer is not None:
                    self._statement(node.initializer)
                head, done = self._fresh_label("for"), self._fresh_label("endfor")
                self._emit("label", None, head)
                if node.condition is not None:
                    self._condition(node.condition, done)
                self._statement(node.body)
                if node.update is not None:
                    self._statement(node.update)
                self._emit("goto", None, head)
                self._emit("label", None, done)
            finally:
                self._pop_scope()
        elif isinstance(node, DoWhileStatement):
            head, done = self._fresh_label("do"), self._fresh_label("enddo")
            self._emit("label", None, head)
            self._statement(node.body)
            self._condition(node.condition, done)
            self._emit("goto", None, head)
            self._emit("label", None, done)
        elif isinstance(node, FunctionDeclaration):
            self._callable(node, node.name)
        elif isinstance(node, ClassDeclaration):
            old_class = self._current_class
            self._current_class = node.name
            for member in node.members:
                if isinstance(member, MethodDeclaration):
                    self._callable(member, f"{node.name}.{member.name}")
            self._current_class = old_class

    def _callable(self, node: FunctionDeclaration | MethodDeclaration, name: str) -> None:
        self._push_scope()
        try:
            params = []
            if isinstance(node, MethodDeclaration):
                params.append("$this")
            params.extend(self._declare(parameter.name) for parameter in node.parameters)
            self._emit("function", name, *params)
            self._statement(node.body)
            self._emit("end_function", None, name)
        finally:
            self._pop_scope()

    def _condition(self, expression: Expression, false_target: str,
                   *, branch_when_false: bool = True) -> None:
        if not isinstance(expression, BinaryExpression):
            raise TranslationError("Semantic condition was not a comparison")
        left, right = self._expression(expression.left), self._expression(expression.right)
        branch = {">": "if_le", "==": "if_ne"} if branch_when_false else {">": "if_gt", "==": "if_eq"}
        self._emit(branch[expression.operator], None, left, right, false_target)

    def _expression(self, expression: Expression) -> Operand:
        if isinstance(expression, Identifier):
            location = self._resolve(expression.name)
            if location is not None:
                return location
            if self._is_class_field(expression.name):
                result = self._fresh_temp()
                self._emit("load_field", result, "$this", expression.name)
                return result
            return expression.name
        if isinstance(expression, Literal):
            if expression.literal_type == "STRING_LITERAL":
                return repr(expression.value)
            return expression.value
        if isinstance(expression, UnaryExpression):
            operand = self._expression(expression.operand)
            result = self._fresh_temp()
            self._emit("neg", result, operand)
            return result
        if isinstance(expression, BinaryExpression):
            left = self._expression(expression.left)
            right = self._expression(expression.right)
            result = self._fresh_temp()
            self._emit({"*": "mul", "/": "div", "-": "sub", ">": "gt", "==": "eq"}[expression.operator], result, left, right)
            return result
        if isinstance(expression, Attribute):
            owner = self._expression(expression.owner)
            result = self._fresh_temp()
            self._emit("load_field", result, owner, expression.name)
            return result
        if isinstance(expression, Index):
            owner = self._expression(expression.owner)
            index = self._expression(expression.index)
            result = self._fresh_temp()
            self._emit("load_index", result, owner, index)
            return result
        if isinstance(expression, NewObject):
            result = self._fresh_temp()
            args = tuple(self._expression(argument) for argument in expression.arguments)
            self._emit("new_object", result, expression.class_name, *args)
            return result
        if isinstance(expression, Call):
            if isinstance(expression.callee, Identifier):
                if (self._current_class is not None
                        and self._is_class_method(self._current_class, expression.callee.name)):
                    callee = f"{self._current_class}.{expression.callee.name}"
                    receiver = "$this"
                else:
                    callee = expression.callee.name
                    receiver = None
            elif isinstance(expression.callee, Attribute):
                owner = self._expression(expression.callee.owner)
                callee = f"{owner}.{expression.callee.name}"
                receiver = None
            else:
                callee = str(self._expression(expression.callee))
                receiver = None
            args = tuple(self._expression(argument) for argument in expression.arguments)
            if receiver is not None:
                args = (receiver, *args)
            # push has no value; all other currently supported calls do.
            no_result = callee.endswith(".push")
            result = None if no_result else self._fresh_temp()
            self._emit("call", result, callee, len(args), *args)
            return result if result is not None else "<void>"
        raise TranslationError(f"Unsupported expression node {type(expression).__name__}")

    def _is_class_method(self, class_name: str, name: str) -> bool:
        current: str | None = class_name
        visited: set[str] = set()
        while current is not None and current not in visited:
            visited.add(current)
            declaration = self._classes.get(current)
            if declaration is None:
                return False
            if any(isinstance(member, MethodDeclaration) and member.name == name
                   for member in declaration.members):
                return True
            current = declaration.superclass
        return False


def format_instruction(instruction: Instruction) -> str:
    """Render a structured operation as readable three-address code."""
    op, result, args = instruction.opcode, instruction.result, instruction.operands
    if op == "label":
        return f"{args[0]}:"
    if op == "goto":
        return f"goto {args[0]}"
    if op in {"if_le", "if_ne", "if_gt", "if_eq"}:
        condition = {"if_le": "<=", "if_ne": "!=", "if_gt": ">", "if_eq": "=="}[op]
        return f"if {args[0]} {condition} {args[1]} goto {args[2]}"
    if op == "function":
        return f"function {result}({', '.join(map(str, args))})"
    if op == "end_function":
        return f"end function {args[0]}"
    if op == "return":
        return f"return {args[0]}"
    if op == "assign":
        return f"{result} = {args[0]}"
    if op in {"mul", "div", "sub", "gt", "eq"}:
        symbol = {"mul": "*", "div": "/", "sub": "-", "gt": ">", "eq": "=="}[op]
        return f"{result} = {args[0]} {symbol} {args[1]}"
    if op == "neg":
        return f"{result} = -{args[0]}"
    if op == "call":
        callee, count, *values = args
        rendered = f"call {callee}({', '.join(map(str, values[:count]))})"
        return f"{result} = {rendered}" if result else rendered
    if op == "new_object":
        return f"{result} = new {args[0]}({', '.join(map(str, args[1:]))})"
    if op == "load_field":
        return f"{result} = {args[0]}.{args[1]}"
    if op == "store_field":
        return f"{args[0]}.{args[1]} = {args[2]}"
    if op == "load_index":
        return f"{result} = {args[0]}[{args[1]}]"
    if op == "store_index":
        return f"{args[0]}[{args[1]}] = {args[2]}"
    return f"{result + ' = ' if result else ''}{op} {' '.join(map(str, args))}".rstrip()


def format_instructions(instructions: tuple[Instruction, ...] | list[Instruction]) -> str:
    return "\n".join(format_instruction(instruction) for instruction in instructions)
