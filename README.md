# Zara Compiler 2026

Zara Compiler is a Python 3.10+ class project developed in weekly compiler
phases. The repository contains a scope-aware symbol table, lexer, recursive
descent and canonical LR(1) parsers, semantic analysis, and syntax-directed
translation to structured three-address instructions. It has no third-party
runtime dependencies. Target machine code, optimization, and execution are not
implemented.

## Project structure

```text
src/
  lexer.py                       Tokenizer and token/error types
  symbol_table.py                Phase 1 declaration metadata
  parser_common.py               Shared AST, grammar, errors, and CLI support
  parser_recursive_descent.py    Week 3 top-down parser
  parser_shift_reduce.py         Week 4 canonical LR(1) parser
  semantic_analysis.py           Week 5 type, scope, and call checks
  sdt.py                         Week 6 structured TAC translation
  compiler.py                    End-to-end Week 5/6 demonstration
docs/
  semantic-analysis.md           Week 5 rules and diagnostic codes
  sdt.md                         Week 6 rules and worked example
tests/
  test_lexer.py
  test_symbol_table.py
  test_parser_recursive_descent.py
  test_parser_shift_reduce.py
  test_semantic_analysis.py
  test_sdt.py
examples/
  declarations.zara
  lexer_week2.zara
  parser_syntax.zara
  compiler_demo.zara
main.py                           Symbol-table demonstration
```

## Symbol table

`src/symbol_table.py` stores declaration metadata for `Integer`, `Float`,
`String`, `Array`, and `Stack`. It supports scope-aware add, search, get,
update, and get-all operations. Symbols can describe variables, functions,
methods, and function/method parameters. It does not store runtime values.

Run the demonstration from the repository root:

```bash
python main.py
```

## Lexer

`Lexer.tokenize(source)` returns `(tokens, errors)`. Tokens have
`token_type`, `lexeme`, and one-based `line` and `column` fields. The lexer
recognizes the five data types, identifiers, integer/float/string literals,
the keywords `if`, `else`, `do`, `while`, `for`, `function`, `method`,
`return`, `class`, `extends`, and `new`, and the operators `=`, `==`, `*`,
`/`, `-`, and `>`. It also tokenizes the punctuation needed by the grammar.
Keywords are case-sensitive; strings are double-quoted and backslash escapes
the next character.

Run the lexer:

```bash
python -m src.lexer examples/lexer_week2.zara
```

## Selected parser grammar

The assignment PDF names the language features but does not define formal
productions. This project therefore selects a small conventional grammar to
make the Week 3/4 parsers executable. It uses lower-case keywords to match the
lexer, semicolon-terminated declarations/assignments/returns, braces for
blocks, typed functions and methods, and `new Type()` for object construction.
Only operators listed by the assignment are included; notably, addition,
logical operators, array indexing, comments, and a `void` type are not part of
this grammar.

```ebnf
program          = { class-declaration | function-declaration | statement } ;
class-declaration = "class" IDENTIFIER [ "extends" IDENTIFIER ]
                    "{" { field-declaration | method-declaration } "}" ;
field-declaration = variable-declaration ";" ;
function-declaration
                  = "function" type IDENTIFIER "(" [ parameters ] ")" block ;
method-declaration
                  = "method" type IDENTIFIER "(" [ parameters ] ")" block ;
parameters        = parameter { "," parameter } ;
parameter         = type IDENTIFIER ;
type              = "Integer" | "Float" | "String"
                  | "Array" "<" type ">" | "Stack" "<" type ">"
                  | IDENTIFIER ;
variable-declaration
                  = type IDENTIFIER [ "=" expression ] ;

statement         = variable-declaration ";"
                  | assignment ";"
                  | expression ";"
                  | "return" expression ";"
                  | "if" "(" expression ")" block
                    [ "else" ( block | if-statement ) ]
                  | "for" "(" [ for-initializer ] ";"
                    [ expression ] ";" [ assignment ] ")" block
                  | "do" block "while" "(" expression ")" ";"
                  | block ;
if-statement      = "if" "(" expression ")" block
                    [ "else" ( block | if-statement ) ] ;
for-initializer   = variable-declaration | assignment ;
assignment        = assignable "=" expression ;
assignable        = IDENTIFIER { "." IDENTIFIER } ;
block             = "{" { statement } "}" ;

expression        = equality ;
equality          = comparison { "==" comparison } ;
comparison        = subtraction { ">" subtraction } ;
subtraction       = product { "-" product } ;
product            = unary { ( "*" | "/" ) unary } ;
unary             = "-" unary | postfix ;
postfix           = primary { "(" [ arguments ] ")" | "." IDENTIFIER
                  | "[" expression "]" } ;
primary           = IDENTIFIER | INTEGER_LITERAL | FLOAT_LITERAL
                  | STRING_LITERAL | "(" expression ")"
                  | "new" IDENTIFIER "(" [ arguments ] ")" ;
arguments         = expression { "," expression } ;
```

Binary operators associate left-to-right, with `*` and `/` binding more
tightly than unary/binary `-`, then `>`, then `==`. Unary minus binds tighter
than multiplication. `else` binds to the nearest unmatched `if`. The LR parser
uses the same productions and this explicit precedence structure. Its table
builder reports unresolved conflicts rather than silently selecting an
arbitrary action. A user-defined type name and an expression identifier share
the `IDENTIFIER` token, so the bottom-up parser uses canonical LR(1)
lookaheads; assignment and expression postfixes share a production, with
non-assignable targets rejected during reduction. The resulting LR(1) table
currently has no unresolved conflicts.

## Parser interface and AST

Both parser classes accept the existing lexer token sequence and return the
same frozen dataclass AST types from `src/parser_common.py`:

```python
from pathlib import Path
from src.lexer import Lexer
from src.parser_recursive_descent import RecursiveDescentParser

source = Path("examples/parser_syntax.zara").read_text(encoding="utf-8")
tokens, errors = Lexer().tokenize(source)
if errors:
    raise ValueError(errors)
tree = RecursiveDescentParser().parse(tokens)
```

Use `ShiftReduceParser` instead to select the bottom-up parser. Both raise
`ParseError` with a message, line, column, and expected terminals when syntax
is invalid. The parser does not accept or hide lexer errors; callers should
check the lexer error list before parsing.

AST nodes and principal attributes:

| Node | Attributes |
| --- | --- |
| `Program` | `items` |
| `TypeRef` | `name`, `arguments` |
| `VariableDeclaration` | `type_ref`, `name`, `initializer` |
| `FunctionDeclaration`, `MethodDeclaration` | `return_type`, `name`, `parameters`, `body` |
| `ClassDeclaration` | `name`, `superclass`, `members` |
| `Block` | `statements` |
| `Assignment` | `target`, `value` |
| `IfStatement` | `condition`, `then_branch`, `else_branch` |
| `ForStatement` | `initializer`, `condition`, `update`, `body` |
| `DoWhileStatement` | `body`, `condition` |
| `ReturnStatement`, `ExpressionStatement` | `value` or `expression` |
| `Identifier`, `Literal` | `name` or `value`, `literal_type` |
| `BinaryExpression`, `UnaryExpression` | `operator`, operands |
| `Attribute`, `Call`, `NewObject` | owner/callee/class name and children/arguments |

`Parameter` nodes contain `name` and `type_ref`. All parsed AST nodes carry an
optional `span` with start and exclusive end line/column coordinates.
Collection types are nested `TypeRef` values, for example `Array<Integer>` becomes
`TypeRef("Array", (TypeRef("Integer"),))`. String literal values in the AST
have their quotes removed and escapes decoded. Downstream passes recursively
visit these nodes in source order; parsers do not resolve names or check types.

## Week 5 semantic analysis (Alfred)

`SemanticAnalyzer().analyze(program)` returns diagnostics with stable code,
line, column, and message fields. Locals may shadow enclosing names, with
nearest-scope lookup. Function signatures are collected before body checks.
The type, return, condition, array, and stack rules are in
[docs/semantic-analysis.md](docs/semantic-analysis.md).

## Week 6 syntax-directed translation (Alfred)

`Translator().translate(program, diagnostics)` requires a clean semantic
result and returns structured `Instruction` objects. Use
`format_instructions(...)` to print them. Arrays use `a[index]`; stacks use
`s.push(value)`, `s.pop()`, and `s.peek()`.
Generated TAC uses unique internal `$vN` storage locations and `$tN` temporaries
so shadowed variables and source names cannot overlap.

Run the end-to-end demonstration:

```bash
python -m src.compiler examples/compiler_demo.zara
```

The instruction interface and translation rules are documented in
[docs/sdt.md](docs/sdt.md). Jose's Week 7 TAC work can consume
`Instruction(opcode, result, operands)` directly.

## Run and test the parsers

From the repository root, each parser has a command-line entry point that
prints the AST and reports lexical or syntax errors:

```bash
python -m src.parser_recursive_descent examples/parser_syntax.zara
python -m src.parser_shift_reduce examples/parser_syntax.zara
```

The LR command also prints its shift/reduce trace. The LR parser exposes
resolved table conflicts through `parser.conflicts` and the most recent parse
operations through `parser.last_trace`.

Run one parser's tests or the entire suite:

```bash
python -m unittest tests.test_parser_recursive_descent -v
python -m unittest tests.test_parser_shift_reduce -v
python -m unittest discover -s tests -v
```

The parser tests cover precedence and associativity, valid and invalid input,
nested conditionals and loops, functions, methods, classes, inheritance,
object construction, calls, indexed arrays, source spans, and matching AST
results from both parsers. Semantic and SDT tests cover the Week 5/6 rules.
