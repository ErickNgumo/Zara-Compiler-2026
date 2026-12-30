"""Semantic checks for the supported Zara AST subset."""

from __future__ import annotations

from dataclasses import dataclass

from src.parser_common import (
    Assignment, Attribute, BinaryExpression, Block, Call, ClassDeclaration,
    DoWhileStatement, Expression, ExpressionStatement, ForStatement,
    FunctionDeclaration, Identifier, IfStatement, Index, Literal,
    MethodDeclaration, NewObject, Program, ReturnStatement, SourceSpan,
    TypeRef, UnaryExpression, VariableDeclaration,
)
from src.symbol_table import (
    DataType, DuplicateSymbolError, Parameter as TableParameter, Symbol,
    SymbolKind, SymbolTable,
)


@dataclass(frozen=True)
class Diagnostic:
    code: str
    line: int
    column: int
    message: str

    def __str__(self) -> str:
        return f"{self.line}:{self.column} {self.code}: {self.message}"


@dataclass(frozen=True)
class Binding:
    name: str
    type_ref: TypeRef
    kind: str = "variable"
    parameters: tuple[TypeRef, ...] = ()
    scope: str = "Global"


class _Scope:
    """Current lexical context; SymbolTable owns lookup and parent traversal."""

    def __init__(self, name: str, parent: _Scope | None, table: SymbolTable,
                 bindings: dict[tuple[str, str], Binding]) -> None:
        self.name = name
        self.parent = parent
        self._table = table
        self._bindings = bindings

    def resolve(self, name: str) -> Binding | None:
        symbol = self._table.resolve(name, self.name)
        if symbol is None:
            return None
        return self._bindings.get((symbol.scope, symbol.name))


_ERROR = TypeRef("<error>")
_VOID = TypeRef("<void>")
_NUMBER_TYPES = {"Integer", "Float"}


class SemanticAnalyzer:
    """Collect declarations, then validate names, types, calls, and returns."""

    def __init__(self) -> None:
        self.symbol_table = SymbolTable()
        self.diagnostics: list[Diagnostic] = []
        self._bindings: dict[tuple[str, str], Binding] = {}
        self._global = _Scope("Global", None, self.symbol_table, self._bindings)
        self._scope = self._global
        self._classes: dict[str, ClassDeclaration] = {}
        self._class_scope: _Scope | None = None
        self._current_class_name: str | None = None
        self._function: FunctionDeclaration | MethodDeclaration | None = None
        self._return_seen = False
        self._scope_counter = 0

    def analyze(self, program: Program) -> tuple[Diagnostic, ...]:
        self.symbol_table = SymbolTable()
        self.diagnostics = []
        self._bindings = {}
        self._global = _Scope("Global", None, self.symbol_table, self._bindings)
        self._scope = self._global
        self._classes = {}
        self._scope_counter = 0
        # Signatures and class names are collected before bodies to permit
        # recursion, forward function calls, and forward class references.
        for item in program.items:
            if isinstance(item, ClassDeclaration):
                if item.name in self._classes or self.symbol_table.search(item.name, self._global.name):
                    self._report("SEM_DUPLICATE", item, f"Duplicate declaration {item.name!r}")
                else:
                    self._classes[item.name] = item
                    self._declare(Binding(item.name, TypeRef(item.name), "class"), item)
            elif isinstance(item, FunctionDeclaration):
                self._declare(Binding(item.name, item.return_type, "function",
                                      tuple(p.type_ref for p in item.parameters)), item)

        for item in program.items:
            if isinstance(item, ClassDeclaration):
                self._check_class(item)
            elif isinstance(item, FunctionDeclaration):
                self._check_function(item)
            elif isinstance(item, VariableDeclaration):
                self._check_declaration(item)
            else:
                self._check_statement(item)
        return tuple(self.diagnostics)

    def _report(self, code: str, node: object, message: str, *, operator: bool = False) -> None:
        span = node if isinstance(node, SourceSpan) else getattr(node, "span", None)
        if operator and not isinstance(node, SourceSpan):
            span = getattr(node, "operator_span", None) or span
        if not isinstance(span, SourceSpan):
            span = None
        self.diagnostics.append(Diagnostic(
            code, span.start_line if span else 1, span.start_column if span else 1, message
        ))

    def _new_scope(self, label: str) -> _Scope:
        self._scope_counter += 1
        name = f"{self._scope.name}/{label}#{self._scope_counter}"
        self.symbol_table.define_scope(name, self._scope.name)
        return _Scope(name, self._scope, self.symbol_table, self._bindings)

    def _table_type(self, type_ref: TypeRef) -> DataType:
        return {"Integer": DataType.INTEGER, "Float": DataType.FLOAT,
                "String": DataType.STRING, "Array": DataType.ARRAY,
                "Stack": DataType.STACK}.get(type_ref.name, DataType.CLASS)

    def _representable_symbol(self, binding: Binding) -> Symbol:
        data_type = self._table_type(binding.type_ref)
        element_type = (self._table_type(binding.type_ref.arguments[0])
                        if binding.type_ref.arguments else None)
        kind = {"function": SymbolKind.FUNCTION, "method": SymbolKind.METHOD,
                "class": SymbolKind.CLASS}.get(binding.kind, SymbolKind.VARIABLE)
        params = tuple(
            TableParameter(f"arg{index}", self._table_type(param))
            for index, param in enumerate(binding.parameters)
        )
        return Symbol(binding.name, data_type, kind, binding.scope, element_type, params)

    def _declare(self, binding: Binding, node: object) -> bool:
        if self.symbol_table.search(binding.name, self._scope.name):
            self._report("SEM_DUPLICATE", node,
                         f"Duplicate declaration {binding.name!r} in this scope")
            return False
        registered = Binding(binding.name, binding.type_ref, binding.kind,
                             binding.parameters, self._scope.name)
        try:
            self.symbol_table.add(self._representable_symbol(registered))
        except DuplicateSymbolError:
            self._report("SEM_DUPLICATE", node,
                         f"Duplicate declaration {binding.name!r} in this scope")
            return False
        self._bindings[(registered.scope, registered.name)] = registered
        return True

    def _check_type(self, type_ref: TypeRef, node: object) -> TypeRef:
        if type_ref.name in {"Integer", "Float", "String"}:
            if type_ref.arguments:
                self._report("SEM_TYPE", node, f"{type_ref.name} does not take a type argument")
                return _ERROR
            return type_ref
        if type_ref.name in {"Array", "Stack"}:
            if len(type_ref.arguments) != 1:
                self._report("SEM_TYPE", node, f"{type_ref.name} requires one element type")
                return _ERROR
            element = self._check_type(type_ref.arguments[0], node)
            return TypeRef(type_ref.name, (element,))
        if type_ref.name not in self._classes:
            self._report("SEM_UNKNOWN_TYPE", node, f"Unknown type {type_ref.name!r}")
            return _ERROR
        return type_ref

    def _check_declaration(self, declaration: VariableDeclaration) -> None:
        declared = self._check_type(declaration.type_ref, declaration)
        binding = Binding(declaration.name, declared)
        if not self._declare(binding, declaration):
            if declaration.initializer is not None:
                self._expr(declaration.initializer)
            return
        if declaration.initializer is not None:
            actual = self._expr(declaration.initializer)
            self._require_assignable(declared, actual, declaration.initializer, "initializer")

    def _check_class(self, declaration: ClassDeclaration) -> None:
        if declaration.superclass and declaration.superclass not in self._classes:
            self._report("SEM_UNKNOWN_TYPE", declaration, f"Unknown superclass {declaration.superclass!r}")
        old_scope, old_class = self._scope, self._class_scope
        old_class_name = self._current_class_name
        class_scope_name = f"Global/class:{declaration.name}"
        self.symbol_table.define_scope(class_scope_name, self._global.name)
        class_scope = _Scope(class_scope_name, self._global, self.symbol_table, self._bindings)
        self._scope, self._class_scope = class_scope, class_scope
        self._current_class_name = declaration.name
        for member in declaration.members:
            if isinstance(member, VariableDeclaration):
                self._check_declaration(member)
            else:
                signature = Binding(member.name, member.return_type, "method",
                                    tuple(p.type_ref for p in member.parameters))
                self._declare(signature, member)
        for member in declaration.members:
            if isinstance(member, MethodDeclaration):
                self._check_callable(member)
        self._scope, self._class_scope, self._current_class_name = old_scope, old_class, old_class_name

    def _check_function(self, declaration: FunctionDeclaration) -> None:
        self._check_callable(declaration)

    def _check_callable(self, declaration: FunctionDeclaration | MethodDeclaration) -> None:
        expected = self._check_type(declaration.return_type, declaration)
        old_scope, old_function, old_seen = self._scope, self._function, self._return_seen
        self._scope_counter += 1
        callable_scope_name = f"{old_scope.name}/{declaration.name}#{self._scope_counter}"
        self.symbol_table.define_scope(callable_scope_name, old_scope.name)
        self._scope = _Scope(callable_scope_name, old_scope, self.symbol_table, self._bindings)
        self._function, self._return_seen = declaration, False
        for parameter in declaration.parameters:
            param_type = self._check_type(parameter.type_ref, parameter)
            self._declare(Binding(parameter.name, param_type),
                          parameter.name_span or parameter)
        always_returns = self._check_block(declaration.body, new_scope=False)
        if expected != _ERROR and not always_returns:
            self._report("SEM_MISSING_RETURN", declaration,
                         f"Function or method {declaration.name!r} has a path without return")
        self._scope, self._function, self._return_seen = old_scope, old_function, old_seen

    def _check_block(self, block: Block, *, new_scope: bool = True) -> bool:
        old = self._scope
        if new_scope:
            self._scope = self._new_scope("block")
        returns = False
        for statement in block.statements:
            statement_returns = self._check_statement(statement)
            returns = returns or statement_returns
        self._scope = old
        return returns

    def _check_statement(self, statement: object) -> bool:
        if isinstance(statement, VariableDeclaration):
            self._check_declaration(statement)
        elif isinstance(statement, Assignment):
            target = self._expr(statement.target, as_target=True)
            value = self._expr(statement.value)
            self._require_assignable(target, value, statement.value, "assignment")
        elif isinstance(statement, Block):
            return self._check_block(statement)
        elif isinstance(statement, ExpressionStatement):
            self._expr(statement.expression)
        elif isinstance(statement, ReturnStatement):
            if self._function is None:
                self._report("SEM_RETURN_CONTEXT", statement, "return is only valid inside a function or method")
                self._expr(statement.value)
            else:
                actual = self._expr(statement.value)
                self._require_assignable(self._function.return_type, actual, statement.value, "return")
            return True
        elif isinstance(statement, IfStatement):
            self._check_condition(statement.condition)
            then_returns = self._check_block(statement.then_branch)
            else_returns = False
            if isinstance(statement.else_branch, Block):
                else_returns = self._check_block(statement.else_branch)
            elif isinstance(statement.else_branch, IfStatement):
                else_returns = self._check_statement(statement.else_branch)
            return statement.else_branch is not None and then_returns and else_returns
        elif isinstance(statement, ForStatement):
            old = self._scope
            self._scope = self._new_scope("for")
            if statement.initializer is not None:
                self._check_statement(statement.initializer)
            if statement.condition is not None:
                self._check_condition(statement.condition)
            if statement.update is not None:
                self._check_statement(statement.update)
            self._check_block(statement.body)
            self._scope = old
        elif isinstance(statement, DoWhileStatement):
            body_returns = self._check_block(statement.body)
            self._check_condition(statement.condition)
            return body_returns
        elif isinstance(statement, ClassDeclaration):
            self._check_class(statement)
        elif isinstance(statement, FunctionDeclaration):
            self._check_function(statement)
        return False

    def _check_condition(self, expression: Expression) -> None:
        if not isinstance(expression, BinaryExpression) or expression.operator not in {">", "=="}:
            self._report("SEM_CONDITION", expression,
                         "Conditions must use > or == comparison")
        self._expr(expression)

    def _require_assignable(self, expected: TypeRef, actual: TypeRef,
                            node: object, context: str) -> None:
        if expected == _ERROR or actual == _ERROR:
            return
        okay = expected == actual or (expected.name == "Float" and actual.name == "Integer")
        if not okay:
            self._report("SEM_TYPE_MISMATCH", node,
                         f"{context} expects {format_type(expected)}, got {format_type(actual)}")

    def _expr(self, expression: Expression, *, as_target: bool = False) -> TypeRef:
        if isinstance(expression, Literal):
            return TypeRef({"INTEGER_LITERAL": "Integer", "FLOAT_LITERAL": "Float",
                            "STRING_LITERAL": "String"}[expression.literal_type])
        if isinstance(expression, Identifier):
            binding = self._scope.resolve(expression.name)
            if binding is None and self._current_class_name is not None:
                field = self._find_field(self._current_class_name, expression.name)
                if field is not None:
                    return field.type_ref
            if binding is None:
                self._report("SEM_UNDECLARED", expression,
                             f"Undeclared identifier {expression.name!r}")
                return _ERROR
            if binding.kind in {"function", "method", "class"}:
                if binding.kind == "function" and not as_target:
                    self._report("SEM_NOT_CALLABLE_VALUE", expression,
                                 f"Function {expression.name!r} must be called")
                return binding.type_ref if binding.kind == "function" else _ERROR
            return binding.type_ref
        if isinstance(expression, Index):
            owner = self._expr(expression.owner)
            index_type = self._expr(expression.index)
            if index_type != TypeRef("Integer"):
                if index_type != _ERROR:
                    self._report("SEM_INDEX_TYPE", expression.index,
                                 "Array index must be Integer")
                return _ERROR
            if owner == _ERROR:
                return _ERROR
            if owner.name != "Array" or len(owner.arguments) != 1:
                self._report("SEM_NOT_ARRAY", expression.owner, "Indexed value must have Array type")
                return _ERROR
            return owner.arguments[0]
        if isinstance(expression, UnaryExpression):
            operand = self._expr(expression.operand)
            if operand == _ERROR:
                return _ERROR
            if operand.name not in _NUMBER_TYPES:
                self._report("SEM_OPERATOR_TYPE", expression,
                             "Unary - requires a numeric operand")
                return _ERROR
            return operand
        if isinstance(expression, BinaryExpression):
            left, right = self._expr(expression.left), self._expr(expression.right)
            if _ERROR in {left, right}:
                return _ERROR
            if expression.operator in {"*", "/", "-", ">"}:
                if left.name not in _NUMBER_TYPES or right.name not in _NUMBER_TYPES:
                    self._report("SEM_OPERATOR_TYPE", expression,
                                 f"Operator {expression.operator} requires numeric operands",
                                 operator=True)
                    return _ERROR
                if (expression.operator == "/" and isinstance(expression.right, Literal)
                        and expression.right.value == 0):
                    self._report("SEM_DIV_ZERO", expression.right,
                                 "Division by a literal zero")
                if expression.operator == ">":
                    return TypeRef("Boolean")
                # Division has floating result; other arithmetic promotes if needed.
                return TypeRef("Float" if expression.operator == "/" or "Float" in {left.name, right.name} else "Integer")
            if expression.operator == "==":
                compatible = left == right or {left.name, right.name} <= _NUMBER_TYPES
                if not compatible:
                    self._report("SEM_EQUALITY_TYPE", expression.operator_span or expression,
                                 f"Cannot compare {format_type(left)} and {format_type(right)}")
                    return _ERROR
                return TypeRef("Boolean")
        if isinstance(expression, Attribute):
            owner = self._expr(expression.owner)
            if owner.name in {"Array", "Stack"}:
                return TypeRef("<member>")
            if owner.name not in self._classes:
                if owner != _ERROR:
                    self._report("SEM_UNKNOWN_MEMBER", expression,
                                 f"Type {format_type(owner)} has no field {expression.name!r}")
                return _ERROR
            field = self._find_field(owner.name, expression.name)
            if field is None:
                self._report("SEM_UNKNOWN_MEMBER", expression,
                             f"Unknown field {owner.name}.{expression.name}")
                return _ERROR
            return field.type_ref
        if isinstance(expression, Call):
            return self._call(expression)
        if isinstance(expression, NewObject):
            if expression.class_name not in self._classes:
                self._report("SEM_UNKNOWN_TYPE", expression,
                             f"Unknown class {expression.class_name!r}")
                return _ERROR
            for argument in expression.arguments:
                self._expr(argument)
            if expression.arguments:
                self._report("SEM_ARGUMENT_COUNT", expression,
                             "Classes do not define constructors in the current Zara grammar")
            return TypeRef(expression.class_name)
        return _ERROR

    def _call(self, call: Call) -> TypeRef:
        argument_types = tuple(self._expr(arg) for arg in call.arguments)
        callee = call.callee
        if isinstance(callee, Identifier):
            binding = self._scope.resolve(callee.name)
            if binding is None:
                self._report("SEM_UNDECLARED", callee, f"Undeclared function {callee.name!r}")
                return _ERROR
            if binding.kind != "function":
                if binding.kind == "method" and self._current_class_name is not None:
                    method = self._find_method(self._current_class_name, callee.name)
                    if method is not None:
                        method_binding = Binding(
                            method.name, method.return_type, "method",
                            tuple(parameter.type_ref for parameter in method.parameters),
                        )
                        return self._check_arguments(method_binding, argument_types, call)
                self._report("SEM_NOT_CALLABLE", callee, f"{callee.name!r} is not a function")
                return _ERROR
            return self._check_arguments(binding, argument_types, call)
        if isinstance(callee, Attribute):
            owner_type = self._expr(callee.owner)
            if owner_type.name == "Stack" and len(owner_type.arguments) == 1 and callee.name in {"push", "pop", "peek"}:
                element_type = owner_type.arguments[0]
                if callee.name == "push":
                    if len(argument_types) != 1:
                        self._report("SEM_ARGUMENT_COUNT", call, "push expects one argument")
                    elif argument_types:
                        self._require_assignable(element_type, argument_types[0],
                                                 call.arguments[0], "push")
                    return _VOID
                if argument_types:
                    self._report("SEM_ARGUMENT_COUNT", call, f"{callee.name} expects no arguments")
                return element_type
            if owner_type.name not in self._classes:
                if owner_type != _ERROR:
                    self._report("SEM_UNKNOWN_METHOD", callee,
                                 f"Unknown method {format_type(owner_type)}.{callee.name}")
                return _ERROR
            method = next((m for m in self._classes[owner_type.name].members
                           if isinstance(m, MethodDeclaration) and m.name == callee.name), None)
            if method is None:
                method = self._find_method(owner_type.name, callee.name)
            if method is None:
                self._report("SEM_UNKNOWN_METHOD", callee,
                             f"Unknown method {owner_type.name}.{callee.name}")
                return _ERROR
            binding = Binding(method.name, method.return_type, "method",
                              tuple(parameter.type_ref for parameter in method.parameters))
            return self._check_arguments(binding, argument_types, call)
        self._report("SEM_NOT_CALLABLE", callee, "Expression is not callable")
        return _ERROR

    def _check_arguments(self, binding: Binding, actual: tuple[TypeRef, ...], node: object) -> TypeRef:
        if len(actual) != len(binding.parameters):
            self._report("SEM_ARGUMENT_COUNT", node,
                         f"{binding.name} expects {len(binding.parameters)} arguments, got {len(actual)}")
        for expected, got, argument in zip(binding.parameters, actual,
                                           getattr(node, "arguments", ())):
            self._require_assignable(expected, got, argument, f"argument to {binding.name}")
        return binding.type_ref

    def _find_field(self, class_name: str, name: str) -> VariableDeclaration | None:
        """Resolve a field through single inheritance; Erick can extend this hook."""
        visited: set[str] = set()
        current: str | None = class_name
        while current and current not in visited:
            visited.add(current)
            declaration = self._classes.get(current)
            if declaration is None:
                return None
            field = next((member for member in declaration.members
                          if isinstance(member, VariableDeclaration) and member.name == name), None)
            if field is not None:
                return field
            current = declaration.superclass
        return None

    def _find_method(self, class_name: str, name: str) -> MethodDeclaration | None:
        visited: set[str] = set()
        current: str | None = class_name
        while current and current not in visited:
            visited.add(current)
            declaration = self._classes.get(current)
            if declaration is None:
                return None
            method = next((member for member in declaration.members
                           if isinstance(member, MethodDeclaration) and member.name == name), None)
            if method is not None:
                return method
            current = declaration.superclass
        return None


def format_type(type_ref: TypeRef) -> str:
    if type_ref.arguments:
        return f"{type_ref.name}<{', '.join(format_type(arg) for arg in type_ref.arguments)}>"
    return type_ref.name
