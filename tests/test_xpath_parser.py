"""
t_xpath_parser.py — Tests unitaires pour xpath_parser.py

Couvre :
  - structure de l'AST (types de nœuds, champs)
  - aller-retour as_string()
  - désambiguïsation des opérateurs (and/or/mod/div, *, -)
  - noms avec tirets (NCNames XML valides : EN-decl, parallel-loop-openacc)
  - noms avec préfixe d'espace de noms (f:foo)
  - les patrons spécifiques à fxtran :
      @NAME          → f:N/f:n/text()
      ANY-stmt       → ./f:*[substring(name(),string-length(name())-4)="-stmt"]
  - accès liste sur LocationPath (t.lhs[i])
"""

import sys
import os
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from xpath_parser import (
    Parser,
    Expr, LocationPath, Step, Number, Literal, Function,
    VariableReference, Root,
)


def parse(s):
    print(f'  parse: {s!r}')
    return Parser().parse(s)


class TestNodeTypes(unittest.TestCase):
    """Vérifie que parse() retourne un Expr enveloppant le bon type de nœud."""

    def test_returns_expr(self):
        self.assertIsInstance(parse('foo'), Expr)

    def test_simple_name_lhs_is_location_path(self):
        self.assertIsInstance(parse('foo').lhs, LocationPath)

    def test_number_lhs_is_number(self):
        self.assertIsInstance(parse('42').lhs, Number)

    def test_literal_lhs_is_literal(self):
        self.assertIsInstance(parse('"hello"').lhs, Literal)

    def test_function_lhs_is_function(self):
        self.assertIsInstance(parse('name()').lhs, Function)

    def test_root_lhs_is_root(self):
        self.assertIsInstance(parse('/').lhs, Root)


class TestLocationPath(unittest.TestCase):
    """Structure des chemins de localisation."""

    def _path(self, s):
        lhs = parse(s).lhs
        self.assertIsInstance(lhs, LocationPath)
        return lhs

    def test_single_step(self):
        path = self._path('foo')
        self.assertEqual(len(path), 1)
        self.assertEqual(path[0].literal, 'foo')

    def test_two_steps(self):
        path = self._path('foo/bar')
        self.assertEqual(len(path), 2)
        self.assertEqual(path[0].literal, 'foo')
        self.assertEqual(path[1].literal, 'bar')

    def test_three_steps(self):
        path = self._path('a/b/c')
        self.assertEqual(len(path), 3)

    def test_absolute(self):
        path = self._path('/foo')
        self.assertEqual(len(path), 1)
        self.assertEqual(path.seps[0], '/')

    def test_double_slash(self):
        path = self._path('//foo')
        self.assertEqual(len(path), 1)
        self.assertEqual(path.seps[0], '//')

    def test_relative_double_slash(self):
        path = self._path('foo//bar')
        self.assertEqual(len(path), 2)
        self.assertEqual(path.seps[0], '')
        self.assertEqual(path.seps[1], '//')

    def test_self_dot(self):
        path = self._path('.')
        self.assertEqual(path[0].literal, '.')

    def test_parent_ddot(self):
        path = self._path('..')
        self.assertEqual(path[0].literal, '..')

    def test_dot_slash(self):
        path = self._path('./foo')
        self.assertEqual(len(path), 2)
        self.assertEqual(path[0].literal, '.')
        self.assertEqual(path[1].literal, 'foo')

    def test_iterable(self):
        path = self._path('a/b/c')
        literals = [step.literal for step in path]
        self.assertEqual(literals, ['a', 'b', 'c'])


class TestStep(unittest.TestCase):
    """Structure des pas."""

    def _step(self, s, idx=0):
        return parse(s).lhs[idx]

    def test_default_axis_is_child(self):
        self.assertEqual(self._step('foo').axis, 'child')

    def test_attribute_at(self):
        step = self._step('@bar')
        self.assertEqual(step.axis, 'attribute')
        self.assertEqual(step.literal, 'bar')

    def test_attribute_long(self):
        step = self._step('attribute::bar')
        self.assertEqual(step.axis, 'attribute')
        self.assertEqual(step.literal, 'bar')

    def test_descendant_axis(self):
        step = self._step('descendant::foo')
        self.assertEqual(step.axis, 'descendant')
        self.assertEqual(step.literal, 'foo')

    def test_wildcard(self):
        step = self._step('*')
        self.assertEqual(step.literal, '*')

    def test_prefixed_wildcard(self):
        step = self._step('f:*')
        self.assertEqual(step.literal, 'f:*')

    def test_text_node_type(self):
        step = self._step('text()')
        self.assertIsNone(step.literal)
        self.assertEqual(step.test, 'text')

    def test_node_node_type(self):
        step = self._step('node()')
        self.assertEqual(step.test, 'node')

    def test_namespace_prefix(self):
        step = self._step('f:N')
        self.assertEqual(step.literal, 'f:N')

    def test_hyphenated_name(self):
        step = self._step('EN-decl')
        self.assertEqual(step.literal, 'EN-decl')

    def test_long_hyphenated_name(self):
        step = self._step('parallel-loop-openacc')
        self.assertEqual(step.literal, 'parallel-loop-openacc')

    def test_axis_method_set(self):
        step = self._step('@bar')
        self.assertEqual(step.axis_method, 'attribute')


class TestPredicates(unittest.TestCase):
    """Prédicats sur les pas."""

    def test_single_predicate(self):
        step = parse('foo[@x="y"]').lhs[0]
        self.assertEqual(len(step.predicates), 1)

    def test_double_predicate(self):
        step = parse('foo[@a="1"][@b="2"]').lhs[0]
        self.assertEqual(len(step.predicates), 2)

    def test_numeric_predicate(self):
        step = parse('foo[1]').lhs[0]
        pred = step.predicates[0]
        self.assertIsInstance(pred.lhs, Number)
        self.assertEqual(pred.lhs.value, 1)

    def test_predicate_with_path(self):
        step = parse('foo[bar]').lhs[0]
        pred = step.predicates[0]
        self.assertIsInstance(pred.lhs, LocationPath)


class TestExpressions(unittest.TestCase):
    """Expressions binaires et opérateurs."""

    def test_equality(self):
        e = parse('@x="hello"')
        self.assertEqual(e.op, '=')
        self.assertIsInstance(e.lhs, LocationPath)
        self.assertIsInstance(e.rhs, Literal)

    def test_inequality(self):
        e = parse('@x!="hello"')
        self.assertEqual(e.op, '!=')

    def test_less_than(self):
        e = parse('count(foo)<3')
        self.assertEqual(e.op, '<')

    def test_greater_than(self):
        e = parse('count(foo)>3')
        self.assertEqual(e.op, '>')

    def test_and_operator(self):
        e = parse('@a="x" and @b="y"')
        self.assertEqual(e.op, 'and')

    def test_or_operator(self):
        e = parse('@a="x" or @b="y"')
        self.assertEqual(e.op, 'or')

    def test_addition(self):
        e = parse('1+2')
        self.assertEqual(e.op, '+')

    def test_subtraction(self):
        e = parse('3-1')
        self.assertEqual(e.op, '-')

    def test_union(self):
        e = parse('foo|bar')
        self.assertEqual(e.op, '|')

    def test_unary_minus(self):
        e = parse('-1')
        self.assertEqual(e.op, 'unary-')
        self.assertIsInstance(e.lhs, Number)

    def test_nested_arithmetic(self):
        # string-length(name())-4 : subtraction, NOT name '-4'
        e = parse('string-length(name())-4')
        self.assertEqual(e.op, '-')
        self.assertIsInstance(e.lhs, Function)
        self.assertEqual(e.lhs.name, 'string-length')
        self.assertIsInstance(e.rhs, Number)
        self.assertEqual(e.rhs.value, 4)


class TestFunctions(unittest.TestCase):
    """Appels de fonctions."""

    def test_no_args(self):
        f = parse('name()').lhs
        self.assertIsInstance(f, Function)
        self.assertEqual(f.name, 'name')
        self.assertEqual(f.params, [])

    def test_one_arg(self):
        f = parse('string-length(name())').lhs
        self.assertEqual(f.name, 'string-length')
        self.assertEqual(len(f.params), 1)

    def test_three_args(self):
        f = parse('substring(name(),1,3)').lhs
        self.assertEqual(f.name, 'substring')
        self.assertEqual(len(f.params), 3)

    def test_function_hyphenated_name(self):
        # string-length est un nom de fonction avec tiret
        f = parse('string-length("hello")').lhs
        self.assertEqual(f.name, 'string-length')

    def test_nested_function(self):
        f = parse('substring(name(),string-length(name())-4)').lhs
        self.assertEqual(f.name, 'substring')
        self.assertEqual(len(f.params), 2)
        # second param : string-length(name())-4
        second = f.params[1]
        self.assertEqual(second.op, '-')


class TestLiterals(unittest.TestCase):
    """Littéraux chaîne."""

    def test_double_quote(self):
        lit = parse('"hello"').lhs
        self.assertEqual(lit.value, 'hello')
        self.assertEqual(lit.quote, '"')

    def test_single_quote(self):
        lit = parse("'hello'").lhs
        self.assertEqual(lit.value, 'hello')
        self.assertEqual(lit.quote, "'")


class TestNumbers(unittest.TestCase):
    """Littéraux numériques."""

    def test_integer(self):
        n = parse('42').lhs
        self.assertEqual(n.value, 42)

    def test_float(self):
        n = parse('3.14').lhs
        self.assertAlmostEqual(n.value, 3.14)


class TestAsString(unittest.TestCase):
    """Sérialisation aller-retour as_string()."""

    def _rt(self, s):
        """Parse puis re-sérialise, vérifie l'égalité."""
        result = parse(s).as_string()
        self.assertEqual(result, s, f'round-trip failed: {s!r} → {result!r}')

    def test_simple_name(self):         self._rt('foo')
    def test_namespaced(self):          self._rt('f:foo')
    def test_hyphenated(self):          self._rt('EN-decl')
    def test_long_hyphenated(self):     self._rt('parallel-loop-openacc')
    def test_absolute(self):            self._rt('/foo')
    def test_double_slash(self):        self._rt('//foo')
    def test_two_steps(self):           self._rt('foo/bar')
    def test_three_steps(self):         self._rt('a/b/c')
    def test_dot(self):                 self._rt('.')
    def test_ddot(self):                self._rt('..')
    def test_dot_slash(self):           self._rt('./foo')
    def test_attribute_at(self):        self._rt('@bar')
    def test_wildcard(self):            self._rt('*')
    def test_namespaced_wildcard(self): self._rt('f:*')
    def test_text(self):                self._rt('text()')
    def test_node(self):                self._rt('node()')
    def test_predicate_string(self):    self._rt('foo[@x="y"]')
    def test_predicate_number(self):    self._rt('foo[1]')
    def test_long_predicate(self):
        self._rt('f:*[substring(name(),string-length(name())-4)="-stmt"]')
    def test_equality_expr(self):       self._rt('@x="y"')
    def test_function_call(self):       self._rt('name()')
    def test_nested_function(self):     self._rt('string-length(name())')
    def test_subtraction(self):         self._rt('string-length(name())-4')
    def test_union(self):               self._rt('foo|bar')


class TestFxtranPatterns(unittest.TestCase):
    """
    Patrons spécifiques à fxtran/xpath.pm.
    Vérifie la structure de l'AST pour les transformations @NAME et ANY-xxx.
    """

    def test_name_path_structure(self):
        """f:N/f:n/text() — patron de remplacement de @NAME."""
        tree = parse('f:N/f:n/text()')
        path = tree.lhs
        self.assertIsInstance(path, LocationPath)
        self.assertEqual(len(path), 3)
        self.assertEqual(path[0].literal, 'f:N')
        self.assertEqual(path[1].literal, 'f:n')
        self.assertIsNone(path[2].literal)
        self.assertEqual(path[2].test, 'text')

    def test_any_stmt_structure(self):
        """./f:*[substring(name(),string-length(name())-4)="-stmt"] — ANY-stmt."""
        s = './f:*[substring(name(),string-length(name())-4)="-stmt"]'
        tree = parse(s)
        path = tree.lhs
        self.assertIsInstance(path, LocationPath)
        self.assertEqual(len(path), 2)
        # path[0] : '.'
        self.assertEqual(path[0].literal, '.')
        # path[1] : f:*[...]
        step = path[1]
        self.assertEqual(step.literal, 'f:*')
        self.assertEqual(len(step.predicates), 1)

    def test_any_stmt_index_access(self):
        """t.lhs[1] — miroir de $t->{lhs}[1] en Perl pour ANY-xxx."""
        s = './f:*[substring(name(),string-length(name())-4)="-stmt"]'
        tree = parse(s)
        step = tree.lhs[1]
        self.assertIsInstance(step, Step)
        self.assertEqual(step.literal, 'f:*')

    def test_any_stmt_roundtrip(self):
        s = './f:*[substring(name(),string-length(name())-4)="-stmt"]'
        self.assertEqual(parse(s).as_string(), s)

    def test_absolute_double_slash_prefixed_path(self):
        """//f:parallel-loop-openacc/f:clause[f:N="GANG"]"""
        s = '//f:parallel-loop-openacc/f:clause[f:N="GANG"]'
        tree = parse(s)
        path = tree.lhs
        self.assertEqual(path.seps[0], '//')
        self.assertEqual(path[0].literal, 'f:parallel-loop-openacc')
        self.assertEqual(path[1].literal, 'f:clause')
        self.assertEqual(len(path[1].predicates), 1)

    def test_absolute_path_roundtrip(self):
        s = '//f:parallel-loop-openacc/f:clause[f:N="GANG"]'
        self.assertEqual(parse(s).as_string(), s)

    def test_openacc_declare(self):
        s = '//f:declare-openacc/f:clause[f:N="LINK"]'
        self.assertEqual(parse(s).as_string(), s)

    def test_object_xpath(self):
        s = '/f:object/@openacc'
        tree = parse(s)
        path = tree.lhs
        self.assertEqual(len(path), 2)
        self.assertEqual(path[0].literal, 'f:object')
        self.assertEqual(path[1].axis, 'attribute')
        self.assertEqual(path[1].literal, 'openacc')


class TestDisambiguation(unittest.TestCase):
    """Désambiguïsation des noms et opérateurs."""

    def test_and_as_name_in_first_position(self):
        """'and' en début d'expression → nom d'élément, pas opérateur."""
        tree = parse('and')
        self.assertIsInstance(tree.lhs, LocationPath)
        self.assertEqual(tree.lhs[0].literal, 'and')

    def test_or_as_name_in_first_position(self):
        tree = parse('or')
        self.assertEqual(tree.lhs[0].literal, 'or')

    def test_div_element_then_operator(self):
        """'div' dans foo/div → nom d'élément."""
        tree = parse('foo/div')
        self.assertEqual(tree.lhs[1].literal, 'div')

    def test_mod_element_name(self):
        tree = parse('mod')
        self.assertEqual(tree.lhs[0].literal, 'mod')

    def test_star_as_wildcard_after_slash(self):
        path = parse('foo/*').lhs
        self.assertEqual(path[1].literal, '*')

    def test_minus_in_function_name_vs_subtraction(self):
        """string-length est un nom, pas string moins length."""
        f = parse('string-length("x")').lhs
        self.assertIsInstance(f, Function)

    def test_hyphen_is_subtraction_after_paren(self):
        e = parse('string-length("x")-1')
        self.assertEqual(e.op, '-')


if __name__ == '__main__':
    unittest.main(verbosity=2)
