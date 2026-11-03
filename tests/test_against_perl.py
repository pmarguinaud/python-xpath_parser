"""
as_string() means what Perl's XML::XPath::Parser as_string() means.

Each expression goes through both parsers. The two texts differ in form (Perl writes
every axis and parenthesis), so both are evaluated with libxml2, from every node of a
small document, and the results must be the same.

Skipped without perl and XML::XPath (PERL5LIB is used), or without xml_libxml
(github.com/pmarguinaud/python-libxml2).
"""

import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from xpath_parser import Parser

try:
    import xml_libxml
except ImportError:
    xml_libxml = None

EXPRESSIONS = [
    'a', './a', '../a', '//a', '/r/a', '/', 'a/b', 'a//b', './/b', '*', 'a/*', '@x', 'a/@x',
    '@*', 'a[@x]', 'a[@x="1"]', 'a[1]', 'a[last()]', 'a[position() > 1]', 'a[b][1]',
    'a | b', '(a | b)[1]', '(//a)[1]', '(//a)[last()]/b', '//a[1]', '(a | b)/c',
    'ancestor::*', 'ancestor-or-self::r', 'following-sibling::*', 'preceding::a',
    'descendant::b[@x]', 'self::a', 'parent::*', 'child::text()', 'text()', 'node()',
    'comment()', 'processing-instruction()', 'processing-instruction("p")',
    'count(//a)', 'count(a) + 1', 'count(a) - count(b)', 'count(//a) - 1 - 1',
    'count(//a) - (1 - 1)', '2 * (3 + 4)', '2 * 3 + 4', '(1 + 2) div 3', '7 mod 4',
    '-1', '- -1', '-(2 * 3)', '1 = 1 or 1 = 2 and 1 = 3', '(1 = 1 or 1 = 2) and 1 = 3',
    'a and b', 'a or b', 'not(a)', 'a = b', 'a != b', '@x < 2', '@x >= 2',
    'a[@x = 1 or @x = 2]', 'a[(@x = 1 or @x = 2) and b]', 'string(a)', 'name()',
    'concat("a", "b")', 'substring(name(), string-length(name()) - 1)', 'string-length(name())-1',
    'a[contains(string(.), "t")]', 'a[starts-with(@x, "1")]', '0.5 + 0.0000001',
    '//a[not(.//b[@x = "2"])]/@x | //b', 'boolean(a | b)', 'sum(//@x) div count(//@x)',
    '//*[substring(name(), string-length(name()) - 1) = "-e"]',
]

# Expressions that Perl gets wrong (test_perl_bugs)
PERL_BUGS = {'/', 'processing-instruction()'}

DOCUMENT = '''<r x="0"><a x="1"><b x="2">t<c/></b><?p data?><!--k--></a>
<a x="2"><b/>u</a><b x="3"><a/></b><d-e x="4"/></r>'''

PERL = r'''
use XML::XPath::Parser;
my $p = XML::XPath::Parser->new;
while (my $x = <STDIN>) {
  chomp $x;
  my $s = eval { $p->parse ($x)->as_string };
  print defined ($s) ? "$s\n" : "ERROR\n";
}
'''


def perl_as_string(expressions):
    try:
        proc = subprocess.run(['perl', '-e', PERL], input='\n'.join(expressions) + '\n',
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    lines = proc.stdout.splitlines()
    return lines if len(lines) == len(expressions) else None


PERL_TEXTS = perl_as_string(EXPRESSIONS)


@unittest.skipIf(xml_libxml is None, 'xml_libxml is not installed')
@unittest.skipIf(PERL_TEXTS is None, 'perl with XML::XPath is not available')
class TestAgainstPerl(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        doc = xml_libxml.Parser().parse_string(DOCUMENT)
        cls.contexts = [doc] + list(doc.findnodes('//node() | //@*'))

    def results(self, xpath):
        found = []
        for node in self.contexts:
            try:
                value = node.find(xpath)
            except xml_libxml.Error as e:
                return 'error: %s' % e
            if isinstance(value, xml_libxml.NodeList):
                found.append(tuple(n.unique_key() for n in value))
            else:
                found.append(str(value))
        return found

    def test_same_results(self):
        different = []
        for xpath, perl in zip(EXPRESSIONS, PERL_TEXTS):
            if xpath in PERL_BUGS:
                continue
            self.assertNotEqual(perl, 'ERROR', 'Perl cannot parse ' + xpath)
            ours = Parser().parse(xpath).as_string()
            if self.results(ours) != self.results(perl):
                different.append('%s -> ours: %s, Perl: %s' % (xpath, ours, perl))
        self.assertEqual(different, [])

    def test_perl_bugs(self):
        # Perl writes '/' as '()', which libxml2 rejects
        self.assertEqual(PERL_TEXTS[EXPRESSIONS.index('/')], '()')
        self.assertEqual(Parser().parse('/').as_string(), '/')
        # and does not parse processing-instruction() without a target
        self.assertEqual(PERL_TEXTS[EXPRESSIONS.index('processing-instruction()')], 'ERROR')

    def test_expressions_find_something(self):
        # the comparison is worth something only if most expressions select or compute
        empty = [x for x in EXPRESSIONS if all(r in ((), '', 'false', 'NaN')
                                                for r in self.results(x))]
        self.assertLess(len(empty), len(EXPRESSIONS) // 10, empty)


if __name__ == '__main__':
    unittest.main(verbosity=2)
