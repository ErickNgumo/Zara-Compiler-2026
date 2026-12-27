# Zara syntax-directed translation (Week 6)

Run `python -m src.compiler examples/compiler_demo.zara` for the integrated
lexer → parser → semantic analysis → TAC demonstration. Translation is
available through `Translator().translate(program, diagnostics)` and refuses
to run when the diagnostics sequence is nonempty.

## Translation rules

`place` is a literal, fresh TAC storage location `$vN`, or temporary `$tN`;
`code` is an ordered sequence
of structured `Instruction` objects. Concatenation preserves left-to-right
evaluation. Branch labels are fresh `L` names with descriptive prefixes.

| Production / AST form | Semantic rule | Synthesized attributes |
| --- | --- | --- |
| literal | Its constant is its place | `place=value`, empty `code` |
| identifier | Resolve to the nearest declaration's unique TAC location | `place=$vN`, empty `code` |
| `E1 * E2`, `E1 / E2`, `E1 - E2` | Translate left, then right, then emit operation | fresh `place`, `code1 + code2 + op` |
| `E1 > E2`, `E1 == E2` | Emit comparison operation after both operands | Boolean `place=$tN`, ordered code |
| unary `- E` | Emit `neg` | fresh `$tN` place, operand code + `neg` |
| `T x = E` / `x = E` | Resolve x to its declaration storage and assign E | `codeE + assign` |
| `a[i]` / `a[i] = E` | Evaluate owner, index, then value; load/store element | fresh place or `store_index` |
| `o.f` / `o.f = E` | Evaluate owner then load/store field | fresh place or `store_field` |
| `if (C) B1 else B2` | Branch false to else, then jump past else | `if_le`/`if_ne`, labels and branch code |
| `for (I; C; U) B` | Emit initializer, head, conditional exit, body, update, back edge | label and branch instructions |
| `do B while (C)` | Emit body first, branch to exit when false, otherwise loop | label, body, conditional branch, back edge |
| function/method declaration | Bind params to fresh locations; methods also receive `$this` | function marker and body code |
| function/method call | Evaluate receiver, then arguments, then emit call | fresh result except void `push` |
| `return E` | Evaluate E, then return its place | expression code + `return` |
| `new C()` | Emit allocation operation | fresh place and `new_object` |

Conditional branch opcodes are `if_le` for false `>` and `if_ne` for false
`==`. No addition or other unsupported Zara operator is introduced.

## Structured instruction interface

`Instruction(opcode, result=None, operands=())` is the agreed proposed TAC
shape. Variable locations and temporaries start with `$`, which the Zara
lexer does not allow in identifiers, so they cannot collide with source names.
Block and `for` scopes use separate locations for shadowed declarations.
Operands are ordered primitive values; conditional branch target is the
last operand; labels are emitted as `Instruction("label", operands=(name,))`.
`format_instruction` and `format_instructions` render the objects for humans.
This keeps optimization and machine-code lowering independent of the printer.

## Worked example

Source:

```zara
Integer result = 2 * (3 - 1);
```

Annotated tree (the parenthesized expression does not add an AST node):

```text
VariableDeclaration(result, Integer,
  BinaryExpression(*,
    Literal(2),
    BinaryExpression(-, Literal(3), Literal(1))))
```

The synthesized code is:

```text
$t1 = 3 - 1
$t2 = 2 * $t1
$v1 = $t2
```

The inner subtraction is evaluated first because it is the left-to-right
postorder translation of the tree, and parentheses/grammar precedence already
shape that tree. The emitted operation objects remain structured until printed.
