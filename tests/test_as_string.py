"""
as_string() writes an expression that means the same as the parsed one: parentheses
where precedence needs them, spaces where a name would absorb an operator, and
everything else as it was written.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from xpath_parser import LocationPath, Parser, Step


def text(xpath):
    return Parser().parse(xpath).as_string()


class TestParentheses(unittest.TestCase):

    def test_kept_where_precedence_needs_them(self):
        for xpath in ('(a or b) and c', '2*(3+4)', 'a - (b - c)', '(a|b)[1]', '(//a)[1]',
                      '-(a*b)', 'a=(b=c)', '(1+2) div 3', '(a and b)=c'):
            self.assertEqual(text(xpath), xpath)

    def test_dropped_where_they_change_nothing(self):
        self.assertEqual(text('(a and b) or c'), 'a and b or c')
        self.assertEqual(text('(a - b) - c'), 'a - b - c')
        self.assertEqual(text('2*(3*4)'), '2*(3*4)')     # * groups to the left
        self.assertEqual(text('((a))'), 'a')

    def test_filter_expression_before_a_predicate(self):
        self.assertEqual(text('(//a)[1]'), '(//a)[1]')
        self.assertEqual(text('(a|b)[last()]'), '(a|b)[last()]')
        self.assertEqual(text('$v[1]'), '$v[1]')
        self.assertEqual(text('id("k")[1]'), 'id("k")[1]')


class TestSpaces(unittest.TestCase):

    def test_word_operators(self):
        self.assertEqual(text('a and b'), 'a and b')
        self.assertEqual(text('a or b'), 'a or b')
        self.assertEqual(text('$v mod 2'), '$v mod 2')
        self.assertEqual(text('a div b'), 'a div b')
        self.assertEqual(text('string(N)="?" or string(N)="?"'), 'string(N)="?" or string(N)="?"')

    def test_minus_after_a_name(self):
        # a-b is one name
        self.assertEqual(text('a - b'), 'a - b')
        self.assertEqual(text('a - b - c'), 'a - b - c')
        self.assertEqual(Parser().parse(text('a - b')).op, '-')

    def test_minus_where_it_cannot_join_a_name(self):
        self.assertEqual(text('string-length(name())-4'), 'string-length(name())-4')
        self.assertEqual(text('x[1]-2'), 'x[1]-2')

    def test_unary_minus(self):
        self.assertEqual(text('- -1'), '- -1')
        self.assertEqual(text('-a*b'), '-a*b')


class TestFilterPaths(unittest.TestCase):
    """PathExpr ::= FilterExpr '/' RelativeLocationPath, and '//'."""

    def test_parsed(self):
        for xpath in ('$x/a', '(//a)/b', 'id("k")//b', '(a|b)/c', '$x/a[1]/@b'):
            self.assertEqual(text(xpath), xpath)

    def test_tree(self):
        path = Parser().parse('$x/a//b').lhs
        self.assertIsInstance(path, LocationPath)
        self.assertEqual(path.seps, ['', '/', '//'])
        self.assertIsInstance(path[1], Step)
        self.assertEqual(path[1].literal, 'a')


class TestOthers(unittest.TestCase):

    def test_processing_instruction_target(self):
        self.assertEqual(text('processing-instruction("x")'), 'processing-instruction("x")')
        self.assertEqual(text('processing-instruction()'), 'processing-instruction()')

    def test_numbers_have_no_exponent(self):
        self.assertEqual(text('0.0000001'), '0.0000001')
        self.assertEqual(text('1.5'), '1.5')
        self.assertEqual(text('2.0'), '2')

    def test_idempotent(self):
        for xpath in ('(a or b) and c', 'a - (b - c)', '(//a)[1]/b', '$x/a', '- -1',
                      './/f:a[not(.//f:b[string(f:N)="x"])]/f:N|.//f:c',
                      'ancestor::f:*[substring(name(),string-length(name())-7)="-section"]'):
            once = text(xpath)
            self.assertEqual(text(once), once)


if __name__ == '__main__':
    unittest.main(verbosity=2)
