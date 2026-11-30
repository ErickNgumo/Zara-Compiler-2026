# Zara Compiler 2026

Zara Compiler is a class project that incrementally implements a compiler for
the Zara programming language. Phase 1 provides a small, tested, scope-aware
symbol table for declaration metadata. It deliberately does not store runtime
values or implement lexing, parsing, code generation, or execution.

## Group members and responsibilities

Replace the placeholders below with the agreed group information.

| Member | Registration number | Responsibility |
| --- | --- | --- |
| Member 1 | TODO | Symbol table / project coordination |
| Member 2 | TODO | Lexical analysis |
| Member 3 | TODO | Syntax analysis |
| Member 4 | TODO | Semantic analysis |
| Member 5 | TODO | Testing and documentation |

## Project structure

```text
Zara-Compiler/
├── src/
│   ├── __init__.py
│   └── symbol_table.py
├── tests/
│   ├── __init__.py
│   └── test_symbol_table.py
├── examples/
│   └── declarations.zara
├── main.py
├── .gitignore
└── README.md
```

## Supported data types

- `Integer` — whole numbers
- `Float` — decimal numbers
- `String` — text values
- `Array` — indexed elements, with optional element-type metadata
- `Stack` — last-in, first-out elements, with optional element-type metadata

The proposed sample syntax is documented by
`examples/declarations.zara`. The team should approve this syntax before the
lexer and parser phases begin.

## Symbol table operations

- `add(symbol)` registers a declaration and rejects a duplicate name in the
  same scope.
- `search(name, scope)` returns whether an exact scoped declaration exists.
- `get(name, scope)` retrieves a declaration or reports that it is unknown.
- `update(name, scope, **changes)` updates declaration metadata.
- `get_all()` returns every registered symbol in declaration order.

Symbols distinguish variables, functions, and methods. Function and method
symbols can include parameter metadata. The same name may be used in different
scopes.

## Run the demonstration

Python 3.10 or newer is recommended. The project has no third-party runtime
dependencies.

```bash
python main.py
```

On systems where Python 3 is installed only as `python3`, use
`python3 main.py` instead.

The demonstration registers the sample declarations, displays them, performs
successful and unsuccessful searches, updates a symbol, rejects a duplicate,
and prints the final table.

## Run the tests

```bash
python -m unittest discover -s tests -v
```

If the `python` alias is unavailable, replace it with `python3`.

The test suite covers all five types, search, retrieval, updates, invalid
updates, duplicates, separate scopes, functions, invalid types, and retrieval
of all symbols.

## Week 1 progress

- [x] Created the minimal project structure.
- [x] Defined all five Phase 1 Zara data types.
- [x] Implemented symbol and parameter representations.
- [x] Implemented scope-aware add, update, search, get, and get-all operations.
- [x] Added variables, a function, parameters, and a local declaration sample.
- [x] Added an executable demonstration.
- [x] Added automated unit tests.
- [x] Documented the Phase 1 implementation.
- [ ] Confirm the proposed Zara declaration syntax with the group.
- [ ] Fill in member names, registration numbers, and final responsibilities.
- [ ] Create `Zara-Compiler-2026` on GitHub and invite the four members,
  lecturer, and course tutor.

## Phase 1 scope

Phase 1 is limited to declaration storage and testing. Lexical analysis,
parsing, full semantic analysis, error recovery, intermediate code,
optimization, object-oriented execution, machine code, and user interfaces are
reserved for later phases.
