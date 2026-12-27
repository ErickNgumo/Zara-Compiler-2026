import unittest

from src.lexer import Lexer
from src.parser_recursive_descent import RecursiveDescentParser
from src.parser_shift_reduce import ShiftReduceParser
from src.semantic_analysis import SemanticAnalyzer


def analyze(source):
    tokens, lexical_errors = Lexer().tokenize(source)
    if lexical_errors:
        raise AssertionError(lexical_errors)
    tree = RecursiveDescentParser().parse(tokens)
    return SemanticAnalyzer().analyze(tree)


class SemanticAnalysisTests(unittest.TestCase):
    def test_numeric_assignments_and_widening(self):
        self.assertEqual(analyze("Integer i = 2; Float f = i; f = 3;"), ())
        self.assertEqual(analyze('Integer i = 2.5;')[0].code, "SEM_TYPE_MISMATCH")

    def test_numeric_operators_and_division_zero(self):
        self.assertEqual(analyze("Float x = 8 / 2; Integer y = 2 * 3 - 1;"), ())
        errors = analyze('Integer x = "a" * 2; Integer y = 9 / 0;')
        self.assertEqual([error.code for error in errors], ["SEM_OPERATOR_TYPE", "SEM_DIV_ZERO", "SEM_TYPE_MISMATCH"])
        self.assertEqual([error.line for error in errors], [1, 1, 1])

    def test_equality_and_comparison_compatibility(self):
        self.assertEqual(analyze('if (1 == 1.0) {} if (2 > 1) {}'), ())
        self.assertEqual(analyze('if ("a" > "b") {}')[0].code, "SEM_OPERATOR_TYPE")
        self.assertEqual(analyze('if (1 == "1") {}')[0].code, "SEM_EQUALITY_TYPE")

    def test_conditions_must_be_comparisons_in_all_forms(self):
        source = "if (1) {}\nfor (; 1; ) {}\ndo {} while (1);"
        errors = analyze(source)
        self.assertEqual([error.code for error in errors], ["SEM_CONDITION"] * 3)
        self.assertEqual([error.line for error in errors], [1, 2, 3])

    def test_names_duplicates_shadowing_and_source_order(self):
        self.assertEqual(analyze("Integer x = 1; { Integer x = 2; x = 3; } x = 4;"), ())
        self.assertEqual(analyze("Integer x; Integer x;")[0].code, "SEM_DUPLICATE")
        self.assertEqual(analyze("Integer x = later; Integer later;")[0].code, "SEM_UNDECLARED")
        errors = analyze("{ Integer hidden = 1; } hidden = 2;")
        self.assertEqual(errors[0].code, "SEM_UNDECLARED")
        self.assertEqual(errors[0].line, 1)

    def test_forward_calls_recursion_and_function_validation(self):
        valid = "function Integer first(Integer n) { return second(n); } function Integer second(Integer n) { if (n == 0) { return 0; } else { return first(n - 1); } }"
        self.assertEqual(analyze(valid), ())
        errors = analyze("Integer x; x(); function Integer f(Integer n) { return n; } f(); f(1, 2);")
        self.assertEqual([e.code for e in errors], ["SEM_NOT_CALLABLE", "SEM_ARGUMENT_COUNT", "SEM_ARGUMENT_COUNT"])

    def test_return_type_and_all_path_validation(self):
        valid = "function Integer f(Integer n) { if (n > 0) { return n; } else { return 0; } }"
        self.assertEqual(analyze(valid), ())
        errors = analyze("function Integer f(Integer n) { if (n > 0) { return n; } }\nfunction Integer g() { return \"bad\"; }")
        self.assertEqual([e.code for e in errors], ["SEM_MISSING_RETURN", "SEM_TYPE_MISMATCH"])
        self.assertEqual([e.line for e in errors], [1, 2])

    def test_array_index_types_and_container_assignment(self):
        self.assertEqual(analyze("Array<Integer> a; Integer i = 0; a[i] = 3; i = a[0];"), ())
        errors = analyze("Array<Integer> a; Float i = 0.0; a[i] = \"x\"; Stack<Integer> s; s[0];")
        self.assertEqual([e.code for e in errors], ["SEM_INDEX_TYPE", "SEM_NOT_ARRAY"])

    def test_invalid_index_suppresses_dependent_type_mismatch(self):
        errors = analyze("Array<Integer> a; String value = a[0.5];")
        self.assertEqual([(e.code, e.line, e.column) for e in errors],
                         [("SEM_INDEX_TYPE", 1, 36)])

    def test_mismatch_and_operator_diagnostics_point_at_offending_source(self):
        mismatch = analyze('Integer value = "wrong";')[0]
        self.assertEqual((mismatch.code, mismatch.line, mismatch.column),
                         ("SEM_TYPE_MISMATCH", 1, 17))
        operator = analyze('String s = "x"; Float a = s * 1;')[0]
        self.assertEqual((operator.code, operator.line, operator.column),
                         ("SEM_OPERATOR_TYPE", 1, 29))

    def test_duplicate_parameter_reports_duplicate_parameter_location(self):
        error, = analyze("function Integer f(Integer x, String x) { return 0; }")
        self.assertEqual((error.code, error.line, error.column), ("SEM_DUPLICATE", 1, 38))

    def test_stack_push_pop_peek_and_arguments(self):
        valid = 'Stack<Integer> s; s.push(1); Integer a = s.pop(); Integer b = s.peek();'
        self.assertEqual(analyze(valid), ())
        errors = analyze('Stack<Integer> s; s.push("bad"); s.push(); s.pop(1); s.peek(1);')
        self.assertEqual([e.code for e in errors], ["SEM_TYPE_MISMATCH", "SEM_ARGUMENT_COUNT", "SEM_ARGUMENT_COUNT", "SEM_ARGUMENT_COUNT"])

    def test_classes_fields_methods_and_unknown_method(self):
        valid = "class Base { Integer field; method Integer read() { return field; } } class Child extends Base { } Child c = new Child(); Integer x = c.read();"
        self.assertEqual(analyze(valid), ())
        errors = analyze("class A { } A a = new A(); a.missing();")
        self.assertEqual(errors[0].code, "SEM_UNKNOWN_METHOD")

    def test_method_recursion_and_forward_calls_use_implicit_receiver(self):
        source = (
            "class Counter { "
            "method Integer first(Integer n) { return second(n); } "
            "method Integer second(Integer n) { "
            "if (n == 0) { return 0; } else { return second(n - 1); } } "
            "}"
        )
        tokens, lexical_errors = Lexer().tokenize(source)
        self.assertEqual(lexical_errors, [])
        for parser in (RecursiveDescentParser(), ShiftReduceParser()):
            self.assertEqual(SemanticAnalyzer().analyze(parser.parse(tokens)), ())

    def test_symbol_table_is_authoritative_for_nearest_scope_lookup(self):
        tokens, errors = Lexer().tokenize("Integer value = 1; { Float value = 2.0; value = 3.0; }")
        self.assertEqual(errors, [])
        analyzer = SemanticAnalyzer()
        self.assertEqual(analyzer.analyze(RecursiveDescentParser().parse(tokens)), ())
        self.assertEqual(analyzer.symbol_table.resolve("value", "Global").data_type.value,
                         "Integer")
        child_scopes = [symbol.scope for symbol in analyzer.symbol_table
                        if symbol.name == "value" and symbol.scope != "Global"]
        self.assertEqual(len(child_scopes), 1)
        self.assertEqual(analyzer.symbol_table.resolve("value", child_scopes[0]).data_type.value,
                         "Float")


if __name__ == "__main__":
    unittest.main()
