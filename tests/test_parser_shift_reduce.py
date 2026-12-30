import unittest

from src.lexer import Lexer
from src.parser_common import (
    BinaryExpression,
    ClassDeclaration,
    FunctionDeclaration,
    ParseError,
    VariableDeclaration,
)
from src.parser_recursive_descent import RecursiveDescentParser
from src.parser_shift_reduce import ShiftReduceParser


class ShiftReduceParserTests(unittest.TestCase):
    def setUp(self) -> None:
        self.lexer = Lexer()
        self.parser = ShiftReduceParser()

    def parse_source(self, source: str):
        tokens, errors = self.lexer.tokenize(source)
        self.assertEqual(errors, [])
        return self.parser.parse(tokens)

    def test_lr_table_is_conflict_free_and_exposes_parse_operations(self) -> None:
        self.assertEqual(self.parser.conflicts, ())
        self.parse_source("Integer result = 2 * 3 - 1;")
        self.assertTrue(any(step.startswith("shift ") for step in self.parser.last_trace))
        self.assertTrue(any(step.startswith("reduce ") for step in self.parser.last_trace))
        self.assertEqual(self.parser.last_trace[-1], "accept")

    def test_precedence_and_associativity_match_recursive_descent(self) -> None:
        source = "Integer result = 9 - 8 / 4 * 2;"
        tokens, errors = self.lexer.tokenize(source)
        self.assertEqual(errors, [])
        bottom_up = self.parser.parse(tokens)
        top_down = RecursiveDescentParser().parse(tokens)
        self.assertEqual(bottom_up, top_down)
        expression = bottom_up.items[0].initializer
        self.assertIsInstance(expression, BinaryExpression)
        self.assertEqual(expression.operator, "-")
        self.assertEqual(expression.right.operator, "*")

    def test_classes_functions_calls_and_control_structures(self) -> None:
        source = (
            "class Child extends Parent { "
            "method Integer value() { return 1; } } "
            "function Integer run(Integer n) { "
            "for (Integer i = n; i > 0; i = i - 1) { "
            "if (i == 1) { n = n - 1; } else { n = n - 1; } } "
            "do { n = n - 1; } while (n > 0); return n; } "
            "Child item = new Child(); item.value();"
        )
        program = self.parse_source(source)
        self.assertIsInstance(program.items[0], ClassDeclaration)
        self.assertIsInstance(program.items[1], FunctionDeclaration)
        self.assertIsInstance(program.items[2], VariableDeclaration)
        tokens, errors = self.lexer.tokenize(source)
        self.assertEqual(errors, [])
        self.assertEqual(program, RecursiveDescentParser().parse(tokens))

    def test_invalid_syntax_reports_location(self) -> None:
        tokens, errors = self.lexer.tokenize("if (value > 0) { Integer count = 1 }")
        self.assertEqual(errors, [])
        with self.assertRaises(ParseError) as raised:
            self.parser.parse(tokens)
        self.assertGreaterEqual(raised.exception.line, 1)
        self.assertGreaterEqual(raised.exception.column, 1)
        self.assertTrue(raised.exception.expected)

    def test_rejects_invalid_assignment_target(self) -> None:
        tokens, errors = self.lexer.tokenize("make() = 3;")
        self.assertEqual(errors, [])
        with self.assertRaisesRegex(ParseError, "Assignment target"):
            self.parser.parse(tokens)

    def test_array_indexing_matches_top_down_and_has_source_span(self) -> None:
        tokens, errors = self.lexer.tokenize("Array<Integer> values;\nvalues[2] = values[0];")
        self.assertEqual(errors, [])
        bottom_up = self.parser.parse(tokens)
        top_down = RecursiveDescentParser().parse(tokens)
        self.assertEqual(bottom_up, top_down)
        assignment = bottom_up.items[1]
        self.assertEqual(assignment.target.index.value, 2)
        self.assertEqual(assignment.span.start_line, 2)

    def test_program_and_operator_spans_match_top_down_parser(self) -> None:
        tokens, errors = self.lexer.tokenize("Integer value = 1 * 2;")
        self.assertEqual(errors, [])
        bottom_up = self.parser.parse(tokens)
        top_down = RecursiveDescentParser().parse(tokens)
        self.assertEqual(bottom_up.span, top_down.span)
        self.assertEqual(bottom_up.items[0].initializer.operator_span,
                         top_down.items[0].initializer.operator_span)
        self.assertEqual(bottom_up.items[0].initializer.operator_span.start_column, 19)


if __name__ == "__main__":
    unittest.main()
