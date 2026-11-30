"""Public interface for the Zara compiler's symbol table package."""

from .symbol_table import (
    DataType,
    DuplicateSymbolError,
    InvalidSymbolError,
    Parameter,
    Symbol,
    SymbolKind,
    SymbolNotFoundError,
    SymbolTable,
)

__all__ = [
    "DataType",
    "DuplicateSymbolError",
    "InvalidSymbolError",
    "Parameter",
    "Symbol",
    "SymbolKind",
    "SymbolNotFoundError",
    "SymbolTable",
]
