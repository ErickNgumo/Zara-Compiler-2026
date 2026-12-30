import unittest

from src.lexer import Lexer, TokenType


class LexerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.lexer = Lexer()

    def test_keywords_data_types_and_identifier_boundaries(self) -> None:
        tokens, errors = self.lexer.tokenize(
            "if else do while for function method Integer Float String Array Stack IntegerValue"
        )
        self.assertEqual(errors, [])
        self.assertEqual(
            [token.token_type for token in tokens],
            [TokenType.KEYWORD] * 7 + [TokenType.DATA_TYPE] * 5 + [TokenType.IDENTIFIER],
        )
        self.assertEqual(tokens[-1].lexeme, "IntegerValue")

    def test_identifier_integer_float_and_string_literals(self) -> None:
        tokens, errors = self.lexer.tokenize('item_2 42 3.14 "Zara value"')
        self.assertEqual(errors, [])
        self.assertEqual(
            [token.token_type for token in tokens],
            [
                TokenType.IDENTIFIER,
                TokenType.INTEGER_LITERAL,
                TokenType.FLOAT_LITERAL,
                TokenType.STRING_LITERAL,
            ],
        )
        self.assertEqual([token.lexeme for token in tokens], ["item_2", "42", "3.14", '"Zara value"'])

    def test_exact_operators_and_longest_match(self) -> None:
        tokens, errors = self.lexer.tokenize("= == * / - >")
        self.assertEqual(errors, [])
        self.assertEqual([token.lexeme for token in tokens], ["=", "==", "*", "/", "-", ">"])
        self.assertTrue(all(token.token_type is TokenType.OPERATOR for token in tokens))

    def test_locations_across_lines_and_whitespace(self) -> None:
        tokens, errors = self.lexer.tokenize("  count 1\r\nFloat\tprice")
        self.assertEqual(errors, [])
        self.assertEqual(
            [(token.lexeme, token.line, token.column) for token in tokens],
            [("count", 1, 3), ("1", 1, 9), ("Float", 2, 1), ("price", 2, 7)],
        )

    def test_unterminated_string_reports_location_and_recovers(self) -> None:
        tokens, errors = self.lexer.tokenize('"unfinished\nnext')
        self.assertEqual([(token.lexeme, token.line) for token in tokens], [("next", 2)])
        self.assertEqual([(error.message, error.line, error.column) for error in errors],
                         [("Unterminated string literal", 1, 1)])

    def test_malformed_number_and_unsupported_character_recover(self) -> None:
        tokens, errors = self.lexer.tokenize("12abc @ after")
        self.assertEqual([token.lexeme for token in tokens], ["after"])
        self.assertEqual(
            [(error.message, error.line, error.column) for error in errors],
            [("Malformed numeric literal '12abc'", 1, 1), ("Unsupported character '@'", 1, 7)],
        )

    def test_multiple_tokens_on_one_line(self) -> None:
        tokens, errors = self.lexer.tokenize("Integer amount = 10")
        self.assertEqual(errors, [])
        self.assertEqual([token.lexeme for token in tokens], ["Integer", "amount", "=", "10"])

    def test_parser_keywords_and_punctuation(self) -> None:
        tokens, errors = self.lexer.tokenize(
            "class extends new return ( ) { } , ; . < >"
        )
        self.assertEqual(errors, [])
        self.assertEqual(
            [token.token_type for token in tokens],
            [TokenType.KEYWORD] * 4
            + [TokenType.PUNCTUATION] * 8
            + [TokenType.OPERATOR],
        )

    def test_array_brackets_are_punctuation(self) -> None:
        tokens, errors = self.lexer.tokenize("numbers[0]")
        self.assertEqual(errors, [])
        self.assertEqual([token.lexeme for token in tokens], ["numbers", "[", "0", "]"])
        self.assertEqual([token.token_type for token in tokens], [
            TokenType.IDENTIFIER, TokenType.PUNCTUATION,
            TokenType.INTEGER_LITERAL, TokenType.PUNCTUATION,
        ])


if __name__ == "__main__":
    unittest.main()
