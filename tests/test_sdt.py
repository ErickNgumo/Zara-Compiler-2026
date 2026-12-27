import unittest
from contextlib import redirect_stdout
from io import StringIO

from src.lexer import Lexer
from src.parser_recursive_descent import RecursiveDescentParser
from src.parser_shift_reduce import ShiftReduceParser
from src.semantic_analysis import SemanticAnalyzer
from src.sdt import Instruction, Translator, TranslationError, format_instructions
from src.compiler import compile_source


def compile_instructions(source):
    tokens, errors = Lexer().tokenize(source)
    if errors:
        raise AssertionError(errors)
    tree = RecursiveDescentParser().parse(tokens)
    diagnostics = SemanticAnalyzer().analyze(tree)
    if diagnostics:
        raise AssertionError(diagnostics)
    return Translator().translate(tree, diagnostics)


class SyntaxDirectedTranslationTests(unittest.TestCase):
    def test_expression_precedence_and_left_to_right_order(self):
        code = format_instructions(compile_instructions("Integer x = 2 * (3 - 1);"))
        self.assertEqual(code, "$t1 = 3 - 1\n$t2 = 2 * $t1\n$v1 = $t2")

    def test_assignment_and_nested_calls_preserve_order(self):
        code = format_instructions(compile_instructions(
            "function Integer f(Integer n) { return n; } Integer x; x = f(f(2));"
        ))
        self.assertEqual(code, "function f($v1)\nreturn $v1\nend function f\n$t1 = call f(2)\n$t2 = call f($t1)\n$v2 = $t2")

    def test_if_else_has_false_and_join_labels(self):
        code = format_instructions(compile_instructions(
            "Integer x = 1; if (x > 0) { x = 2; } else { x = 3; }"
        ))
        self.assertEqual(code, "$v1 = 1\nif $v1 <= 0 goto else1\n$v1 = 2\ngoto endif2\nelse1:\n$v1 = 3\nendif2:")

    def test_for_and_do_while_control_flow(self):
        code = format_instructions(compile_instructions(
            "Integer i = 2; for (i = 2; i > 0; i = i - 1) { i = i - 1; } do { i = i - 1; } while (i == 0);"
        ))
        self.assertEqual(code, "$v1 = 2\n$v1 = 2\nfor1:\nif $v1 <= 0 goto endfor2\n$t1 = $v1 - 1\n$v1 = $t1\n$t2 = $v1 - 1\n$v1 = $t2\ngoto for1\nendfor2:\ndo3:\n$t3 = $v1 - 1\n$v1 = $t3\nif $v1 != 0 goto enddo4\ngoto do3\nenddo4:")

    def test_nested_loops_have_distinct_labels_and_inner_exit(self):
        code = format_instructions(compile_instructions(
            "Integer i = 2; Integer j = 2; for (i = 2; i > 0; i = i - 1) { do { j = j - 1; } while (j > 0); }"
        ))
        self.assertEqual(code, "$v1 = 2\n$v2 = 2\n$v1 = 2\nfor1:\nif $v1 <= 0 goto endfor2\ndo3:\n$t1 = $v2 - 1\n$v2 = $t1\nif $v2 <= 0 goto enddo4\ngoto do3\nenddo4:\n$t2 = $v1 - 1\n$v1 = $t2\ngoto for1\nendfor2:")

    def test_arrays_stack_operations_and_objects(self):
        code = format_instructions(compile_instructions(
            "class Box { Integer value; method Integer get() { return value; } } "
            "Box b = new Box(); Array<Integer> a; Stack<Integer> s; s.push(a[0]); Integer x = s.peek(); x = s.pop(); x = b.get();"
        ))
        self.assertIn("$t2 = new Box()", code)
        self.assertIn("$t3 = $v2[0]", code)
        self.assertIn("call $v1.get()", code)
        self.assertIn("call $v3.push($t3)", code)

    def test_implicit_method_fields_and_method_recursion_translate(self):
        code = format_instructions(compile_instructions(
            "class Counter { Integer value; method Integer step(Integer n) { "
            "value = value - n; if (n > 0) { return step(n - 1); } else { return value; } } }"
        ))
        self.assertIn("function Counter.step($this, $v1)", code)
        self.assertIn("$t1 = $this.value", code)
        self.assertIn("$this.value = $t2", code)
        self.assertIn("call Counter.step($this, $t3)", code)

    def test_semantic_errors_block_translation(self):
        tokens, _ = Lexer().tokenize('Integer x = "bad";')
        tree = RecursiveDescentParser().parse(tokens)
        diagnostics = SemanticAnalyzer().analyze(tree)
        with self.assertRaises(TranslationError):
            Translator().translate(tree, diagnostics)
        output = StringIO()
        with redirect_stdout(output):
            pipeline_tree, pipeline_diagnostics, tac = compile_source('Integer x = "bad";')
        self.assertIsNotNone(pipeline_tree)
        self.assertTrue(pipeline_diagnostics)
        self.assertIsNone(tac)
        self.assertNotIn("TAC:", output.getvalue())

    def test_instruction_is_structured(self):
        instruction, = compile_instructions("Integer x = 1;")
        self.assertEqual(instruction, Instruction("assign", "$v1", (1,)))

    def test_end_to_end_demo_pipeline(self):
        output = StringIO()
        with redirect_stdout(output):
            tree, diagnostics, tac = compile_source(
                "function Integer f(Integer x) { return x * 2; } Integer result = f(3);"
            )
        self.assertIsNotNone(tree)
        self.assertEqual(diagnostics, ())
        self.assertEqual(tac, "function f($v1)\n$t1 = $v1 * 2\nreturn $t1\nend function f\n$t2 = call f(3)\n$v2 = $t2")
        self.assertIn("TOKENS:", output.getvalue())
        self.assertIn("SEMANTIC CHECK:\nNo semantic errors", output.getvalue())

    def test_shadowed_variables_keep_distinct_storage(self):
        code = format_instructions(compile_instructions(
            "Integer x = 7; { Integer x = 2; { Integer x = 1; x = x - 1; } x = x - 1; } x = x - 1;"
        ))
        self.assertEqual(code,
                         "$v1 = 7\n$v2 = 2\n$v3 = 1\n$t1 = $v3 - 1\n$v3 = $t1\n"
                         "$t2 = $v2 - 1\n$v2 = $t2\n$t3 = $v1 - 1\n$v1 = $t3")

    def test_temporaries_cannot_collide_with_source_identifier(self):
        code = format_instructions(compile_instructions(
            "Integer t1 = 99; Integer result = 2 * 3;"
        ))
        self.assertEqual(code, "$v1 = 99\n$t1 = 2 * 3\n$v2 = $t1")

    def test_for_scope_shadow_does_not_change_outer_binding(self):
        code = format_instructions(compile_instructions(
            "Integer i = 9; for (Integer i = 2; i > 0; i = i - 1) { Integer copy = i; } Integer after = i;"
        ))
        self.assertEqual(code,
                         "$v1 = 9\n$v2 = 2\nfor1:\nif $v2 <= 0 goto endfor2\n"
                         "$v3 = $v2\n$t1 = $v2 - 1\n$v2 = $t1\ngoto for1\n"
                         "endfor2:\n$v4 = $v1")

    def test_sdt_output_is_same_for_both_parser_asts(self):
        source = "Integer x = 1; { Integer x = x * 2; x = x - 1; }"
        tokens, errors = Lexer().tokenize(source)
        self.assertEqual(errors, [])
        outputs = []
        for parser in (RecursiveDescentParser(), ShiftReduceParser()):
            tree = parser.parse(tokens)
            diagnostics = SemanticAnalyzer().analyze(tree)
            self.assertEqual(diagnostics, ())
            outputs.append(format_instructions(Translator().translate(tree, diagnostics)))
        self.assertEqual(outputs[0], outputs[1])


if __name__ == "__main__":
    unittest.main()
