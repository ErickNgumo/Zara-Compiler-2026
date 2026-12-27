import unittest

from src.symbol_table import (
    DataType,
    DuplicateSymbolError,
    InvalidSymbolError,
    Parameter,
    Symbol,
    SymbolKind,
    SymbolNotFoundError,
    SymbolTable,
)


class SymbolTableTests(unittest.TestCase):
    def setUp(self) -> None:
        self.table = SymbolTable()

    def test_add_integer_symbol(self) -> None:
        self.table.add(Symbol("age", DataType.INTEGER))
        self.assertEqual(self.table.get("age", "Global").data_type, DataType.INTEGER)

    def test_add_float_symbol(self) -> None:
        self.table.add(Symbol("price", DataType.FLOAT))
        self.assertEqual(self.table.get("price", "Global").data_type, DataType.FLOAT)

    def test_add_string_symbol(self) -> None:
        self.table.add(Symbol("name", DataType.STRING))
        self.assertEqual(self.table.get("name", "Global").data_type, DataType.STRING)

    def test_add_array_symbol(self) -> None:
        self.table.add(Symbol("scores", DataType.ARRAY, element_type=DataType.INTEGER))
        self.assertEqual(self.table.get("scores", "Global").element_type, DataType.INTEGER)

    def test_add_stack_symbol(self) -> None:
        self.table.add(Symbol("history", DataType.STACK, element_type=DataType.STRING))
        self.assertEqual(self.table.get("history", "Global").data_type, DataType.STACK)

    def test_search_for_existing_symbol(self) -> None:
        self.table.add(Symbol("age", DataType.INTEGER))
        self.assertTrue(self.table.search("age", "Global"))

    def test_search_for_nonexistent_symbol(self) -> None:
        self.assertFalse(self.table.search("missing", "Global"))

    def test_retrieve_symbol(self) -> None:
        symbol = Symbol("age", DataType.INTEGER)
        self.table.add(symbol)
        self.assertEqual(self.table.get("age", "Global"), symbol)

    def test_update_existing_symbol(self) -> None:
        self.table.add(Symbol("total", DataType.INTEGER))
        updated = self.table.update("total", "Global", data_type=DataType.FLOAT)
        self.assertEqual(updated.data_type, DataType.FLOAT)
        self.assertEqual(self.table.get("total", "Global"), updated)

    def test_reject_invalid_update(self) -> None:
        with self.assertRaises(SymbolNotFoundError):
            self.table.update("missing", "Global", data_type=DataType.FLOAT)

    def test_reject_duplicate_declarations(self) -> None:
        self.table.add(Symbol("age", DataType.INTEGER))
        with self.assertRaises(DuplicateSymbolError):
            self.table.add(Symbol("age", DataType.FLOAT))

    def test_handle_separate_scopes(self) -> None:
        self.table.add(Symbol("value", DataType.INTEGER, scope="Global"))
        self.table.add(Symbol("value", DataType.STRING, scope="showValue"))
        self.assertEqual(len(self.table), 2)
        self.assertEqual(self.table.get("value", "showValue").data_type, DataType.STRING)

    def test_resolve_walks_nearest_parent_scope(self) -> None:
        self.table.define_scope("Global/function", "Global")
        self.table.define_scope("Global/function/block", "Global/function")
        self.table.add(Symbol("value", DataType.INTEGER, scope="Global"))
        self.table.add(Symbol("value", DataType.FLOAT, scope="Global/function"))
        self.assertEqual(self.table.resolve("value", "Global/function/block").data_type,
                         DataType.FLOAT)
        self.assertEqual(self.table.resolve("value", "Global").data_type,
                         DataType.INTEGER)
        self.assertIsNone(self.table.resolve("missing", "Global/function/block"))

    def test_register_function(self) -> None:
        function = Symbol(
            "average",
            DataType.FLOAT,
            kind=SymbolKind.FUNCTION,
            parameters=(
                Parameter("first", DataType.INTEGER),
                Parameter("second", DataType.INTEGER),
            ),
        )
        self.table.add(function)
        self.assertEqual(self.table.get("average", "Global"), function)

    def test_retrieve_all_symbols(self) -> None:
        symbols = [Symbol("age", DataType.INTEGER), Symbol("name", DataType.STRING)]
        for symbol in symbols:
            self.table.add(symbol)
        self.assertEqual(self.table.get_all(), symbols)

    def test_reject_unsupported_data_type(self) -> None:
        with self.assertRaises(InvalidSymbolError):
            Symbol("enabled", "Boolean")  # type: ignore[arg-type]

    def test_reject_unknown_update_field(self) -> None:
        self.table.add(Symbol("age", DataType.INTEGER))
        with self.assertRaises(InvalidSymbolError):
            self.table.update("age", "Global", value=42)

    def test_get_unknown_symbol_raises_error(self) -> None:
        with self.assertRaises(SymbolNotFoundError):
            self.table.get("missing", "Global")


if __name__ == "__main__":
    unittest.main()
