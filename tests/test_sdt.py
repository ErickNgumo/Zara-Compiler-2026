import unittest
from contextlib import redirect_stdout
from io import StringIO

from src.lexer import Lexer
from src.parser_recursive_descent import RecursiveDescentParser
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
        self.assertEqual(code, "t1 = 3 - 1\nt2 = 2 * t1\nx = t2")

    def test_assignment_and_nested_calls_preserve_order(self):
        code = format_instructions(compile_instructions(
            "function Integer f(Integer n) { return n; } Integer x; x = f(f(2));"
        ))
        self.assertEqual(code, "function f(n)\nreturn n\nend function f\nt1 = call f(2)\nt2 = call f(t1)\nx = t2")

    def test_if_else_has_false_and_join_labels(self):
        code = format_instructions(compile_instructions(
            "Integer x = 1; if (x > 0) { x = 2; } else { x = 3; }"
        ))
        self.assertEqual(code, "x = 1\nif x <= 0 goto else1\nx = 2\ngoto endif2\nelse1:\nx = 3\nendif2:")

    def test_for_and_do_while_control_flow(self):
        code = format_instructions(compile_instructions(
            "Integer i = 2; for (i = 2; i > 0; i = i - 1) { i = i - 1; } do { i = i - 1; } while (i == 0);"
        ))
        self.assertEqual(code, "i = 2\ni = 2\nfor1:\nif i <= 0 goto endfor2\nt1 = i - 1\ni = t1\nt2 = i - 1\ni = t2\ngoto for1\nendfor2:\ndo3:\nt3 = i - 1\ni = t3\nif i != 0 goto enddo4\ngoto do3\nenddo4:")

    def test_nested_loops_have_distinct_labels_and_inner_exit(self):
        code = format_instructions(compile_instructions(
            "Integer i = 2; Integer j = 2; for (i = 2; i > 0; i = i - 1) { do { j = j - 1; } while (j > 0); }"
        ))
        self.assertEqual(code, "i = 2\nj = 2\ni = 2\nfor1:\nif i <= 0 goto endfor2\ndo3:\nt1 = j - 1\nj = t1\nif j <= 0 goto enddo4\ngoto do3\nenddo4:\nt2 = i - 1\ni = t2\ngoto for1\nendfor2:")

    def test_arrays_stack_operations_and_objects(self):
        code = format_instructions(compile_instructions(
            "class Box { Integer value; method Integer get() { return value; } } "
            "Box b = new Box(); Array<Integer> a; Stack<Integer> s; s.push(a[0]); Integer x = s.peek(); x = s.pop(); x = b.get();"
        ))
        self.assertIn("t1 = new Box()", code)
        self.assertIn("t2 = a[0]", code)
        self.assertIn("call b.get()", code)
        self.assertIn("call s.push(t2)", code)

    def test_semantic_errors_block_translation(self):
        tokens, _ = Lexer().tokenize('Integer x = "bad";')
        tree = RecursiveDescentParser().parse(tokens)
        diagnostics = SemanticAnalyzer().analyze(tree)
        with self.assertRaises(TranslationError):
            Translator().translate(tree, diagnostics)

    def test_instruction_is_structured(self):
        instruction, = compile_instructions("Integer x = 1;")
        self.assertEqual(instruction, Instruction("assign", "x", (1,)))

    def test_end_to_end_demo_pipeline(self):
        output = StringIO()
        with redirect_stdout(output):
            tree, diagnostics, tac = compile_source(
                "function Integer f(Integer x) { return x * 2; } Integer result = f(3);"
            )
        self.assertIsNotNone(tree)
        self.assertEqual(diagnostics, ())
        self.assertEqual(tac, "function f(x)\nt1 = x * 2\nreturn t1\nend function f\nt2 = call f(3)\nresult = t2")
        self.assertIn("TOKENS:", output.getvalue())
        self.assertIn("SEMANTIC CHECK:\nNo semantic errors", output.getvalue())


if __name__ == "__main__":
    unittest.main()
