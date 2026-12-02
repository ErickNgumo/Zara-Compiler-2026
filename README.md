# Zara Compiler 2026

Zara Compiler is a class project that incrementally implements a compiler for
the Zara programming language. Phase 1 provides a small, tested, scope-aware
symbol table for declaration metadata. It deliberately does not store runtime
values or implement lexing, parsing, code generation, or execution.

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

## Phase 1 scope

Phase 1 is limited to declaration storage and testing. Lexical analysis,
parsing, full semantic analysis, error recovery, intermediate code,
optimization, object-oriented execution, machine code, and user interfaces are
reserved for later phases.

## Week 2 lexical analysis

The Week 2 lexer is implemented in `src/lexer.py` using regular expressions
for identifier and numeric recognition. It returns tokens without changing or
consulting the Week 1 symbol table.

### Recognized tokens

| Category | Lexemes recognized |
| --- | --- |
| Keywords | `if`, `else`, `do`, `while`, `for`, `function`, `method` |
| Data types | `Integer`, `Float`, `String`, `Array`, `Stack` |
| Identifiers | ASCII letter or underscore, followed by ASCII letters, digits, or underscores |
| Integer literals | One or more decimal digits, such as `42` |
| Float literals | Digits, a decimal point, then digits, such as `3.14` |
| String literals | Double-quoted text; backslash escapes the next character |
| Operators | `=`, `==`, `*`, `/`, `-`, `>` |

Whitespace is skipped. Each `Token` carries `token_type`, original `lexeme`,
and one-based `line` and `column`. `Lexer.tokenize(source)` returns
`(tokens, errors)`, where each `LexicalError` contains a message and the
one-based location. Unsupported characters, malformed numeric lexemes, and
unterminated strings are reported; scanning continues after each error.

### Run the lexer

From the repository root:

```bash
python -m src.lexer examples/lexer_week2.zara
```

To use the parser-facing interface from Python:

```python
from pathlib import Path
from src.lexer import Lexer

source = Path("examples/lexer_week2.zara").read_text(encoding="utf-8")
tokens, errors = Lexer().tokenize(source)
```

The returned token list is the complete Week 2 handoff to a later parser;
this module does not parse or validate Zara syntax.

### Example

Input in `examples/lexer_week2.zara`:

```text
Integer count = 42
Float ratio = 3.14
String greeting = "hello Zara"
if count > 0
count == 42
```

The first input line produces:

```text
1:1 DATA_TYPE 'Integer'
1:9 IDENTIFIER 'count'
1:15 OPERATOR '='
1:17 INTEGER_LITERAL '42'
```

### Run tests

```bash
python -m unittest discover -s tests -v
```

The lexer tests cover all implemented token categories, operator longest
match, source locations and whitespace, malformed input, and recovery. The
same command also runs the Week 1 symbol table tests.

### Week 2 specification boundaries

The assignment PDF does not define comment syntax, punctuation/delimiters,
case sensitivity, escape rules, or a complete literal grammar. The Week 2
lexer therefore does not recognize comments or punctuation, uses the literal
forms listed above, and treats the displayed keyword/data-type spellings as
case-sensitive. The existing `examples/declarations.zara` remains the
proposed Week 1 syntax sample; its comments and punctuation are not accepted
by this narrowly scoped Week 2 lexer. Confirm those language details with the
group before extending the token set.
