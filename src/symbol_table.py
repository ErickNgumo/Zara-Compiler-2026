"""Declaration metadata and symbol table support for the Zara language."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any, Iterable


class DataType(str, Enum):
    """Data types supported during Phase 1."""

    INTEGER = "Integer"
    FLOAT = "Float"
    STRING = "String"
    ARRAY = "Array"
    STACK = "Stack"
    CLASS = "Class"


class SymbolKind(str, Enum):
    """Kinds of declarations that may be registered."""

    VARIABLE = "Variable"
    FUNCTION = "Function"
    METHOD = "Method"
    CLASS = "Class"


class SymbolTableError(Exception):
    """Base class for symbol table errors."""


class DuplicateSymbolError(SymbolTableError):
    """Raised when an identifier is declared twice in one scope."""


class SymbolNotFoundError(SymbolTableError):
    """Raised when an operation targets an unknown declaration."""


class InvalidSymbolError(SymbolTableError):
    """Raised when declaration metadata is invalid."""


@dataclass(frozen=True)
class Parameter:
    """A function or method parameter."""

    name: str
    data_type: DataType

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise InvalidSymbolError("Parameter name must be a non-empty string")
        if not isinstance(self.data_type, DataType):
            raise InvalidSymbolError(f"Unsupported parameter data type: {self.data_type!r}")


@dataclass(frozen=True)
class Symbol:
    """Compile-time information associated with one declaration."""

    name: str
    data_type: DataType
    kind: SymbolKind = SymbolKind.VARIABLE
    scope: str = "Global"
    element_type: DataType | None = None
    parameters: tuple[Parameter, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise InvalidSymbolError("Symbol name must be a non-empty string")
        if not isinstance(self.scope, str) or not self.scope.strip():
            raise InvalidSymbolError("Symbol scope must be a non-empty string")
        if not isinstance(self.data_type, DataType):
            raise InvalidSymbolError(f"Unsupported data type: {self.data_type!r}")
        if not isinstance(self.kind, SymbolKind):
            raise InvalidSymbolError(f"Unsupported symbol kind: {self.kind!r}")
        if self.element_type is not None and not isinstance(self.element_type, DataType):
            raise InvalidSymbolError(f"Unsupported element type: {self.element_type!r}")
        if self.element_type is not None and self.data_type not in {
            DataType.ARRAY,
            DataType.STACK,
        }:
            raise InvalidSymbolError("Only Array and Stack symbols may have an element type")

        parameters = tuple(self.parameters)
        if any(not isinstance(parameter, Parameter) for parameter in parameters):
            raise InvalidSymbolError("Parameters must be Parameter objects")
        if self.kind is SymbolKind.VARIABLE and parameters:
            raise InvalidSymbolError("Variable symbols cannot have parameters")
        parameter_names = [parameter.name for parameter in parameters]
        if len(parameter_names) != len(set(parameter_names)):
            raise InvalidSymbolError("Parameter names must be unique")
        object.__setattr__(self, "parameters", parameters)


class SymbolTable:
    """A scope-aware registry of Zara declarations."""

    def __init__(self) -> None:
        self._symbols: dict[tuple[str, str], Symbol] = {}
        self._scope_parents: dict[str, str | None] = {"Global": None}

    def define_scope(self, scope: str, parent: str | None) -> None:
        """Register a lexical scope and its parent for nearest-name lookup."""
        if not isinstance(scope, str) or not scope.strip():
            raise InvalidSymbolError("Scope name must be a non-empty string")
        if parent is not None and parent not in self._scope_parents:
            raise SymbolNotFoundError(f"Parent scope {parent!r} is not defined")
        existing = self._scope_parents.get(scope, parent)
        if scope in self._scope_parents and existing != parent:
            raise InvalidSymbolError(f"Scope {scope!r} already has a different parent")
        self._scope_parents[scope] = parent

    @staticmethod
    def _key(name: str, scope: str) -> tuple[str, str]:
        if not isinstance(name, str) or not name.strip():
            raise InvalidSymbolError("Symbol name must be a non-empty string")
        if not isinstance(scope, str) or not scope.strip():
            raise InvalidSymbolError("Symbol scope must be a non-empty string")
        return scope, name

    def add(self, symbol: Symbol) -> None:
        """Register *symbol*, rejecting duplicates in the same scope."""

        if not isinstance(symbol, Symbol):
            raise InvalidSymbolError("Only Symbol objects can be added")
        key = self._key(symbol.name, symbol.scope)
        if key in self._symbols:
            raise DuplicateSymbolError(
                f"Symbol {symbol.name!r} is already declared in scope {symbol.scope!r}"
            )
        self._symbols[key] = symbol

    def update(self, name: str, scope: str, **changes: Any) -> Symbol:
        """Replace selected metadata on an existing symbol and return it."""

        key = self._key(name, scope)
        if key not in self._symbols:
            raise SymbolNotFoundError(
                f"Symbol {name!r} was not found in scope {scope!r}"
            )
        if not changes:
            return self._symbols[key]

        allowed_fields = {"data_type", "kind", "element_type", "parameters"}
        unknown_fields = set(changes) - allowed_fields
        if unknown_fields:
            fields = ", ".join(sorted(unknown_fields))
            raise InvalidSymbolError(f"Cannot update field(s): {fields}")

        updated = replace(self._symbols[key], **changes)
        self._symbols[key] = updated
        return updated

    def search(self, name: str, scope: str) -> bool:
        """Return whether *name* is registered in exactly *scope*."""

        return self._key(name, scope) in self._symbols

    def resolve(self, name: str, scope: str) -> Symbol | None:
        """Find a name in *scope* or the nearest registered parent scope."""
        self._key(name, scope)
        current: str | None = scope
        visited: set[str] = set()
        while current is not None and current not in visited:
            visited.add(current)
            symbol = self._symbols.get((current, name))
            if symbol is not None:
                return symbol
            if current not in self._scope_parents:
                return None
            current = self._scope_parents[current]
        return None

    def get(self, name: str, scope: str) -> Symbol:
        """Retrieve a declaration or raise :class:`SymbolNotFoundError`."""

        key = self._key(name, scope)
        try:
            return self._symbols[key]
        except KeyError as error:
            raise SymbolNotFoundError(
                f"Symbol {name!r} was not found in scope {scope!r}"
            ) from error

    def get_all(self) -> list[Symbol]:
        """Return all symbols in declaration order as a defensive list copy."""

        return list(self._symbols.values())

    def __len__(self) -> int:
        return len(self._symbols)

    def __iter__(self) -> Iterable[Symbol]:
        return iter(self._symbols.values())
