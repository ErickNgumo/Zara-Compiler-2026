import unittest

from src.lexer import Lexer
from src.parser_common import (
    Assignment,
    BinaryExpression,
    ClassDeclaration,
    FunctionDeclaration,
    IfStatement,
    Literal,
    VariableDeclaration,
    ParseError,
)
from src.parser_recursive_descent import RecursiveDescentParser


class RecursiveDescentParserTests(unittest.TestCase):
    def setUp(self) -> None:
        self.lexer = Lexer()
        self.parser = RecursiveDescentParser()

    def parse_source(self, source: str):
        tokens, errors = self.lexer.tokenize(source)
        self.assertEqual(errors, [])
        return self.parser.parse(tokens)

    def test_operator_precedence_and_left_associativity(self) -> None:
        program = self.parse_source("Integer value = 8 - 2 * 3 / 2;")
        declaration = program.items[0]
        self.assertIsInstance(declaration, VariableDeclaration)
        self.assertEqual(
            declaration.initializer,
            BinaryExpression(
                "-",
                Literal(8, "INTEGER_LITERAL"),
                BinaryExpression(
                    "/",
                    BinaryExpression(
                        "*",
                        Literal(2, "INTEGER_LITERAL"),
                        Literal(3, "INTEGER_LITERAL"),
                    ),
                    Literal(2, "INTEGER_LITERAL"),
                ),
            ),
        )

    def test_nested_conditionals_and_loops(self) -> None:
        program = self.parse_source(
            "if (a > b == c) { for (;;) { do {} while (a > 0); } } "
            "else { if (c == 0) {} else {} }"
        )
        outer = program.items[0]
        self.assertIsInstance(outer, IfStatement)
        self.assertIsInstance(outer.condition, BinaryExpression)
        self.assertEqual(outer.condition.operator, "==")

    def test_functions_classes_methods_and_object_calls(self) -> None:
        program = self.parse_source(
            "class Child extends Parent { "
            "Array<Integer> values; "
            "method Integer get(Integer index) { return values.get(index); } "
            "} "
            "function Integer read(Child child) { return child.get(0); } "
            "Child item = new Child(); item.get(0);"
        )
        self.assertIsInstance(program.items[0], ClassDeclaration)
        self.assertEqual(program.items[0].superclass, "Parent")
        self.assertIsInstance(program.items[1], FunctionDeclaration)
        self.assertEqual(len(program.items), 4)

    def test_assignment_and_call_statements(self) -> None:
        program = self.parse_source("item.field = 3; update(item.field);")
        self.assertIsInstance(program.items[0], Assignment)

    def test_collection_types_and_escaped_string_literal(self) -> None:
        program = self.parse_source(r'Stack<Array<Integer>> values; String text = "a\"b";')
        collection = program.items[0]
        string_value = program.items[1]
        self.assertEqual(collection.type_ref.name, "Stack")
        self.assertEqual(collection.type_ref.arguments[0].name, "Array")
        self.assertEqual(string_value.initializer.value, 'a"b')

    def test_array_indexing_assignment_and_source_spans(self) -> None:
        program = self.parse_source("Array<Integer> values;\nvalues[2] = values[0];")
        assignment = program.items[1]
        self.assertEqual(assignment.target.index.value, 2)
        self.assertEqual(assignment.value.index.value, 0)
        self.assertEqual((assignment.span.start_line, assignment.span.start_column), (2, 1))
        self.assertEqual((assignment.target.span.start_line, assignment.target.span.start_column), (2, 1))

    def test_program_and_operator_source_spans(self) -> None:
        program = self.parse_source("Integer value = 1 * 2;")
        expression = program.items[0].initializer
        self.assertEqual((program.span.start_line, program.span.start_column), (1, 1))
        self.assertEqual((expression.operator_span.start_line,
                          expression.operator_span.start_column), (1, 19))

    def test_reports_missing_terminator_at_end_of_input(self) -> None:
        tokens, errors = self.lexer.tokenize("Integer amount = 3")
        self.assertEqual(errors, [])
        with self.assertRaises(ParseError) as raised:
            self.parser.parse(tokens)
        self.assertEqual(raised.exception.line, 1)
        self.assertIn("end of input", str(raised.exception))

    def test_rejects_non_lvalue_assignment_target(self) -> None:
        tokens, errors = self.lexer.tokenize("make() = 3;")
        self.assertEqual(errors, [])
        with self.assertRaisesRegex(ParseError, "Assignment target"):
            self.parser.parse(tokens)


if __name__ == "__main__":
    unittest.main()
