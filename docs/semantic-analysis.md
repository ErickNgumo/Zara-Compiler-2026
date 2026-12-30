# Zara semantic analysis (Week 5)

Run the semantic test module with `python -m unittest tests.test_semantic_analysis -v`.
The public API is `SemanticAnalyzer().analyze(program)`, which returns an
immutable sequence of `Diagnostic(code, line, column, message)` values. The
pass reports every independent error it can find. An internal `<error>` type
prevents most follow-on type errors after a failed name or type lookup.

## Rules and recorded design choices

* Types are `Integer`, `Float`, `String`, `Array<T>`, `Stack<T>`, and declared
  class names. Container types retain their full nested `TypeRef` even though
  the Week 1 symbol table stores only one primitive element type.
* Assignment and initialization require equal types, except `Integer` widens
  to `Float`. Float-to-Integer is rejected. Array element assignments follow
  the same rule.
* `*`, `/`, and `-` require numeric operands. `>` requires numeric operands.
  `==` accepts equal types or a pair of numeric types. Arithmetic promotes to
  Float when either operand is Float. Division always has Float result, so an
  Integer destination for `/` is an error.
* Conditions must have `>` or `==` at their outermost expression. An omitted
  `for` condition is allowed and represents an unconditional loop.
* A literal zero divisor is reported statically. This check does not prove a
  nonliteral expression is nonzero.
* Global variables are visible after declaration. Function and class names
  are collected first, enabling recursion, forward calls, and forward class
  references. Parameters and locals follow source order. Nested blocks may
  shadow enclosing declarations; lookup selects the nearest scope.
* `SymbolTable` stores each declaration and owns parent-scope resolution.
  Semantic bindings retain complete `TypeRef` and signature details keyed by
  the resolved table scope/name; the table's Week 1 enum remains a compact
  summary for primitive/container categories and the added `Class` category.
* A non-void function or method must return on every path. A return counts as
  guaranteed; an `if` needs both branches to return; a `do-while` counts when
  its body returns because it executes once. A `for` is not assumed to run.
* Arrays use `a[index]`; indexes must be Integer. Stack operations use dotted
  calls `s.push(value)`, `s.pop()`, and `s.peek()`. `push` accepts one
  compatible element and has no value; `pop` and `peek` accept no arguments
  and return the element type. Empty-stack behavior is runtime behavior.
* Class fields and methods are checked. Single-inheritance member lookup is
  deliberately isolated in `_find_field` and `_find_method` for Erick's OOP
  work. Constructors are not declared by the current grammar, so `new C()`
  takes no arguments.
* Inside a method, a bare call to a method declared in the current class is an
  implicit-receiver call. This supports method recursion and forward calls,
  matching the existing implicit access to class fields. Calls on another
  object still use `object.method(...)`.

## Diagnostics

| Code | Meaning |
| --- | --- |
| `SEM_DUPLICATE` | Duplicate declaration in one scope |
| `SEM_UNKNOWN_TYPE` | Unknown class/type/superclass |
| `SEM_TYPE` | Malformed generic or primitive type |
| `SEM_UNDECLARED` | Name used without a visible declaration |
| `SEM_TYPE_MISMATCH` | Invalid initialization, assignment, argument, push, or return type |
| `SEM_OPERATOR_TYPE` | Numeric operator used with nonnumeric operands |
| `SEM_EQUALITY_TYPE` | Equality operands are incompatible |
| `SEM_DIV_ZERO` | Division by a literal zero |
| `SEM_CONDITION` | Condition is not a `>` or `==` comparison |
| `SEM_MISSING_RETURN` | Some function/method path has no return |
| `SEM_RETURN_CONTEXT` | Return outside a function or method |
| `SEM_NOT_CALLABLE` | Called expression is not a function/method |
| `SEM_NOT_CALLABLE_VALUE` | Function used as a value instead of called |
| `SEM_ARGUMENT_COUNT` | Wrong number of call or stack arguments |
| `SEM_INDEX_TYPE` | Array index is not Integer |
| `SEM_NOT_ARRAY` | Indexed expression is not an Array |
| `SEM_UNKNOWN_MEMBER` | Unknown field |
| `SEM_UNKNOWN_METHOD` | Unknown method |

AST nodes carry optional source spans. Both parsers populate them for parsed
nodes; diagnostics use the offending node's start coordinate. Lexer and parser
diagnostic interfaces are separate and can be adapted by Week 11 integration.
