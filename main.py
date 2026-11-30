"""Run a manual demonstration of the Phase 1 Zara symbol table."""

from src.symbol_table import (
    DataType,
    DuplicateSymbolError,
    Parameter,
    Symbol,
    SymbolKind,
    SymbolTable,
)


def display_symbol(symbol: Symbol) -> str:
    element = symbol.element_type.value if symbol.element_type else "-"
    parameters = ", ".join(
        f"{parameter.name}: {parameter.data_type.value}"
        for parameter in symbol.parameters
    ) or "-"
    return (
        f"{symbol.name:<16} {symbol.data_type.value:<8} "
        f"{symbol.kind.value:<9} {symbol.scope:<10} {element:<8} {parameters}"
    )


def display_table(table: SymbolTable) -> None:
    print(f"{'Name':<16} {'Type':<8} {'Kind':<9} {'Scope':<10} {'Element':<8} Parameters")
    print("-" * 80)
    for symbol in table.get_all():
        print(display_symbol(symbol))


def build_sample_table() -> SymbolTable:
    table = SymbolTable()
    declarations = (
        Symbol("age", DataType.INTEGER),
        Symbol("accountBalance", DataType.FLOAT),
        Symbol("ownerName", DataType.STRING),
        Symbol("scores", DataType.ARRAY, element_type=DataType.INTEGER),
        Symbol("history", DataType.STACK, element_type=DataType.STRING),
        Symbol(
            "average",
            DataType.FLOAT,
            kind=SymbolKind.FUNCTION,
            parameters=(
                Parameter("first", DataType.INTEGER),
                Parameter("second", DataType.INTEGER),
            ),
        ),
        Symbol("result", DataType.FLOAT, scope="average"),
    )
    for declaration in declarations:
        table.add(declaration)
    return table


def main() -> None:
    print("1-2. Initializing and registering sample declarations\n")
    table = build_sample_table()

    print("3. Registered symbols")
    display_table(table)

    print("\n4. Search for existing 'age' in Global:", table.search("age", "Global"))
    print("5. Search for missing 'address' in Global:", table.search("address", "Global"))

    print("\n6. Updating 'accountBalance' from Float to Integer")
    table.update("accountBalance", "Global", data_type=DataType.INTEGER)
    print("7. Updated symbol:", display_symbol(table.get("accountBalance", "Global")))

    print("\n8. Attempting duplicate declaration of 'age'")
    try:
        table.add(Symbol("age", DataType.FLOAT))
    except DuplicateSymbolError as error:
        print("Duplicate rejected:", error)

    print("\n9. Final symbol table")
    display_table(table)


if __name__ == "__main__":
    main()
