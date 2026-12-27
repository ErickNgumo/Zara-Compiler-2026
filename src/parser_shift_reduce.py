"""Canonical LR(1) shift-reduce parser for the shared Zara grammar."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from collections.abc import Sequence
from functools import lru_cache
from dataclasses import replace

from src.lexer import Token, TokenType
from src.parser_common import (
    LR_PRODUCTIONS,
    ASTNode,
    Assignment,
    Attribute,
    BinaryExpression,
    Block,
    Call,
    ClassDeclaration,
    DoWhileStatement,
    ExpressionStatement,
    ForStatement,
    FunctionDeclaration,
    Identifier,
    Index,
    IfStatement,
    Literal,
    MethodDeclaration,
    NewObject,
    Parameter,
    ParseError,
    Production,
    Program,
    ReturnStatement,
    TypeRef,
    UnaryExpression,
    VariableDeclaration,
    decode_string_literal,
    is_assignment_target,
    token_symbol,
)

_END = "$"
_AUGMENTED_START = "$accept"


@dataclass(frozen=True)
class ParserConflict:
    """A parser-table conflict and the documented action chosen for it."""

    state: int
    terminal: str
    existing: tuple[str, int | None]
    incoming: tuple[str, int | None]
    resolution: str


class GrammarConflictError(RuntimeError):
    """Raised when the grammar produces an unresolved SLR table conflict."""


def _lr1_closure(
    items: frozenset[tuple[int, int, str]],
    productions: tuple[Production, ...],
    by_lhs: dict[str, tuple[int, ...]],
    nonterminals: set[str],
    first: dict[str, set[str]],
    nullable: set[str],
) -> frozenset[tuple[int, int, str]]:
    result = set(items)
    pending = list(items)
    while pending:
        production_index, dot, lookahead = pending.pop()
        rhs = productions[production_index].rhs
        if dot == len(rhs) or rhs[dot] not in nonterminals:
            continue
        following = rhs[dot + 1 :]
        child_lookaheads: set[str] = set()
        suffix_nullable = True
        for symbol in following:
            child_lookaheads.update(first[symbol])
            if symbol not in nullable:
                suffix_nullable = False
                break
        if suffix_nullable:
            child_lookaheads.add(lookahead)
        for child_index in by_lhs[rhs[dot]]:
            for child_lookahead in child_lookaheads:
                item = (child_index, 0, child_lookahead)
                if item not in result:
                    result.add(item)
                    pending.append(item)
    return frozenset(result)


def _first_nullable(
    productions: tuple[Production, ...],
    nonterminals: set[str],
    terminals: set[str],
) -> tuple[dict[str, set[str]], set[str]]:
    first = {symbol: {symbol} for symbol in terminals}
    first.update({symbol: set() for symbol in nonterminals})
    nullable: set[str] = set()

    changed = True
    while changed:
        changed = False
        for production in productions:
            if not production.rhs:
                if production.lhs not in nullable:
                    nullable.add(production.lhs)
                    changed = True
                continue
            all_nullable = True
            for symbol in production.rhs:
                before = len(first[production.lhs])
                first[production.lhs].update(first[symbol])
                changed |= len(first[production.lhs]) != before
                if symbol not in nullable:
                    all_nullable = False
                    break
            if all_nullable and production.lhs not in nullable:
                nullable.add(production.lhs)
                changed = True

    return first, nullable


@lru_cache(maxsize=1)
def _build_lr1_table() -> tuple[
    tuple[Production, ...],
    dict[tuple[int, str], tuple[str, int | None]],
    dict[tuple[int, str], int],
    tuple[ParserConflict, ...],
]:
    productions = (Production(_AUGMENTED_START, ("Program",), "accept"),) + LR_PRODUCTIONS
    nonterminals = {production.lhs for production in productions}
    terminals = {
        symbol
        for production in productions
        for symbol in production.rhs
        if symbol not in nonterminals
    }
    terminals.add(_END)
    by_lhs: dict[str, list[int]] = defaultdict(list)
    for index, production in enumerate(productions):
        by_lhs[production.lhs].append(index)
    frozen_by_lhs = {lhs: tuple(indices) for lhs, indices in by_lhs.items()}
    first, nullable = _first_nullable(productions, nonterminals, terminals)

    initial = _lr1_closure(
        frozenset({(0, 0, _END)}),
        productions,
        frozen_by_lhs,
        nonterminals,
        first,
        nullable,
    )
    states = [initial]
    state_ids = {initial: 0}
    transitions: dict[tuple[int, str], int] = {}
    pending = deque([0])

    while pending:
        state_id = pending.popleft()
        state = states[state_id]
        next_symbols = {
            productions[production_index].rhs[dot]
            for production_index, dot, _ in state
            if dot < len(productions[production_index].rhs)
        }
        for symbol in sorted(next_symbols):
            moved = frozenset(
                (production_index, dot + 1, lookahead)
                for production_index, dot, lookahead in state
                if dot < len(productions[production_index].rhs)
                and productions[production_index].rhs[dot] == symbol
            )
            target = _lr1_closure(
                moved,
                productions,
                frozen_by_lhs,
                nonterminals,
                first,
                nullable,
            )
            if target not in state_ids:
                state_ids[target] = len(states)
                states.append(target)
                pending.append(state_ids[target])
            transitions[state_id, symbol] = state_ids[target]

    actions: dict[tuple[int, str], tuple[str, int | None]] = {}
    gotos: dict[tuple[int, str], int] = {}
    conflicts: list[ParserConflict] = []

    def install(
        state_id: int,
        terminal: str,
        action: tuple[str, int | None],
    ) -> None:
        key = state_id, terminal
        existing = actions.get(key)
        if existing is None or existing == action:
            actions[key] = action
            return
        pair = {existing[0], action[0]}
        if pair == {"shift", "reduce"} and terminal == "else":
            chosen = existing if existing[0] == "shift" else action
            conflicts.append(
                ParserConflict(
                    state_id,
                    terminal,
                    existing,
                    action,
                    "shift else to bind it to the nearest unmatched if",
                )
            )
            actions[key] = chosen
            return
        raise GrammarConflictError(
            f"Unresolved LR(1) conflict in state {state_id} on {terminal!r}: "
            f"{existing} versus {action}"
        )

    for state_id, state in enumerate(states):
        for production_index, dot, lookahead in state:
            production = productions[production_index]
            if dot < len(production.rhs):
                symbol = production.rhs[dot]
                target = transitions[state_id, symbol]
                if symbol in terminals:
                    install(state_id, symbol, ("shift", target))
                else:
                    gotos[state_id, symbol] = target
            elif production_index == 0:
                if lookahead == _END:
                    install(state_id, _END, ("accept", None))
            else:
                install(state_id, lookahead, ("reduce", production_index))

    return productions, actions, gotos, tuple(conflicts)


class ShiftReduceParser:
    """Build and run a canonical LR(1) parser with visible conflict handling."""

    def __init__(self) -> None:
        (
            self._productions,
            self._actions,
            self._gotos,
            self.conflicts,
        ) = _build_lr1_table()
        self.last_trace: tuple[str, ...] = ()

    def parse(self, tokens: Sequence[Token]) -> Program:
        """Parse a complete token sequence using LR(1) shift and reduce actions."""

        states = [0]
        values: list[object] = []
        index = 0
        trace: list[str] = []
        self.last_trace = ()
        while True:
            token = tokens[index] if index < len(tokens) else None
            terminal = token_symbol(token) if token is not None else _END
            action = self._actions.get((states[-1], terminal))
            if action is None:
                expected = tuple(
                    sorted(
                        lookahead
                        for (state_id, lookahead) in self._actions
                        if state_id == states[-1] and lookahead != _END
                    )
                )
                if token is not None:
                    raise ParseError("Unexpected token", token, expected=expected)
                if tokens:
                    last = tokens[-1]
                    eof = last.line, last.column + len(last.lexeme)
                else:
                    eof = (1, 1)
                raise ParseError(
                    "Unexpected end of input",
                    expected=expected,
                    eof_location=eof,
                )

            operation, argument = action
            if operation == "shift":
                if token is None or argument is None:
                    raise RuntimeError("Invalid shift action in LR table")
                states.append(argument)
                values.append(token)
                index += 1
                trace.append(f"shift {terminal}")
                continue
            if operation == "reduce":
                if argument is None:
                    raise RuntimeError("Invalid reduce action in LR table")
                production = self._productions[argument]
                count = len(production.rhs)
                children = values[-count:] if count else []
                if count:
                    del values[-count:]
                    del states[-count:]
                value = self._reduce(production, children)
                if isinstance(value, ASTNode) and value.span is None:
                    value = replace(value, span=_children_span(children))
                rhs = " ".join(production.rhs) if production.rhs else "epsilon"
                trace.append(f"reduce {production.lhs} -> {rhs}")
                next_state = self._gotos.get((states[-1], production.lhs))
                if next_state is None:
                    raise RuntimeError(
                        f"Missing LR goto for state {states[-1]} and {production.lhs}"
                    )
                states.append(next_state)
                values.append(value)
                continue
            if operation == "accept":
                trace.append("accept")
                self.last_trace = tuple(trace)
                result = values[-1]
                if not isinstance(result, Program):
                    raise RuntimeError("LR parser accepted without producing a Program")
                if result.span is None and tokens:
                    first, last = tokens[0], tokens[-1]
                    from src.parser_common import SourceSpan
                    result = replace(result, span=SourceSpan(
                        first.line, first.column, last.line,
                        last.column + len(last.lexeme),
                    ))
                return result
            raise RuntimeError(f"Unknown SLR action: {operation}")

    def _reduce(self, production: Production, children: list[object]) -> object:
        action = production.action
        if action == "accept":
            return children[0]
        if action == "pass":
            return children[0]
        if action == "program":
            return Program(children[0])  # type: ignore[arg-type]
        if action in {"items_empty", "members_empty"}:
            return ()
        if action == "none":
            return None
        if action in {"items_append", "members_append"}:
            return children[0] + (children[1],)  # type: ignore[operator]
        if action == "items_single":
            return (children[0],)
        if action == "class_decl":
            return ClassDeclaration(
                _lexeme(children[1]),
                children[2],  # type: ignore[arg-type]
                children[4],  # type: ignore[arg-type]
            )
        if action == "inheritance":
            return _lexeme(children[1])
        if action in {"else_block", "else_if"}:
            return children[1]
        if action == "member_field":
            return children[0]
        if action in {"function_decl", "method_decl"}:
            declaration_type = (
                FunctionDeclaration if action == "function_decl" else MethodDeclaration
            )
            return declaration_type(
                children[1],  # type: ignore[arg-type]
                _lexeme(children[2]),
                children[4],  # type: ignore[arg-type]
                children[6],  # type: ignore[arg-type]
            )
        if action == "parameter":
            return Parameter(_lexeme(children[1]), children[0],
                             name_span=_source_token_span(children[1]))  # type: ignore[arg-type]
        if action in {"type_integer", "type_float", "type_string"}:
            return TypeRef(_lexeme(children[0]))
        if action in {"type_array", "type_stack"}:
            return TypeRef(_lexeme(children[0]), (children[2],))  # type: ignore[arg-type]
        if action == "type_named":
            return TypeRef(_lexeme(children[0]))
        if action == "var_decl":
            return VariableDeclaration(
                children[0],  # type: ignore[arg-type]
                _lexeme(children[1]),
                children[2],  # type: ignore[arg-type]
            )
        if action == "initializer":
            return children[1]
        if action == "assignment":
            target = children[0]
            if not isinstance(target, (Identifier, Attribute, Index)) or not is_assignment_target(target):
                raise ParseError("Assignment target must be a variable or field", children[1])  # type: ignore[arg-type]
            return Assignment(target, children[2])  # type: ignore[arg-type]
        if action == "attribute":
            return Attribute(children[0], _lexeme(children[-1]))  # type: ignore[arg-type]
        if action == "index":
            return Index(children[0], children[2])  # type: ignore[arg-type]
        if action == "return":
            return ReturnStatement(children[1])  # type: ignore[arg-type]
        if action == "if":
            return IfStatement(
                children[2],  # type: ignore[arg-type]
                children[4],  # type: ignore[arg-type]
                children[5],  # type: ignore[arg-type]
            )
        if action == "for":
            return ForStatement(
                children[2],  # type: ignore[arg-type]
                children[4],  # type: ignore[arg-type]
                children[6],  # type: ignore[arg-type]
                children[8],  # type: ignore[arg-type]
            )
        if action == "do_while":
            return DoWhileStatement(children[1], children[4])  # type: ignore[arg-type]
        if action == "block":
            return Block(children[1])  # type: ignore[arg-type]
        if action == "expression_statement":
            return ExpressionStatement(children[0])  # type: ignore[arg-type]
        if action in {"binary_eq", "binary_gt", "binary_minus", "binary_times", "binary_divide"}:
            operator_token = children[1]
            return BinaryExpression(
                {"binary_eq": "==", "binary_gt": ">", "binary_minus": "-", "binary_times": "*", "binary_divide": "/"}[action],
                children[0],  # type: ignore[arg-type]
                children[2],  # type: ignore[arg-type]
                operator_span=_source_token_span(operator_token),
            )
        if action == "unary_minus":
            return UnaryExpression("-", children[1])  # type: ignore[arg-type]
        if action == "call":
            return Call(children[0], children[2])  # type: ignore[arg-type]
        if action == "identifier":
            return Identifier(_lexeme(children[0]))
        if action == "literal_integer":
            return Literal(int(_lexeme(children[0])), TokenType.INTEGER_LITERAL.value)
        if action == "literal_float":
            return Literal(float(_lexeme(children[0])), TokenType.FLOAT_LITERAL.value)
        if action == "literal_string":
            return Literal(
                decode_string_literal(_lexeme(children[0])),
                TokenType.STRING_LITERAL.value,
            )
        if action == "parenthesized":
            return children[1]
        if action == "new_object":
            return NewObject(_lexeme(children[1]), children[3])  # type: ignore[arg-type]
        raise RuntimeError(f"Missing semantic action {action!r}")


def _lexeme(value: object) -> str:
    if not isinstance(value, Token):
        raise RuntimeError(f"Expected token on parser value stack, got {value!r}")
    return value.lexeme


def _source_token_span(value: object):
    from src.parser_common import SourceSpan

    if not isinstance(value, Token):
        return None
    return SourceSpan(value.line, value.column, value.line, value.column + len(value.lexeme))


def _children_span(children: list[object]):
    from src.parser_common import SourceSpan

    def span_of(value):
        if isinstance(value, Token):
            return SourceSpan(value.line, value.column, value.line, value.column + len(value.lexeme))
        return getattr(value, "span", None)

    spans = [span for child in children if (span := span_of(child)) is not None]
    if not spans:
        return None
    return SourceSpan(spans[0].start_line, spans[0].start_column, spans[-1].end_line, spans[-1].end_column)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the LR parser on a Zara source file and print its action trace."""

    from src.parser_common import run_parser_cli

    return run_parser_cli(
        ShiftReduceParser,
        "Parse a Zara source file with canonical LR(1)",
        argv,
        show_trace=True,
    )


if __name__ == "__main__":
    raise SystemExit(main())
