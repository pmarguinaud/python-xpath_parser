# xpath-parser

Parseur XPath 1.0 avec AST modifiable — équivalent Python de `XML::XPath::Parser` (Perl).

## Installation

```bash
pip install xpath-parser
```

## Usage

```python
from xpath_parser import Parser

p = Parser()
tree = p.parse('//f:foo[@bar="x"]')
print(tree.as_string())        # //f:foo[@bar="x"]
print(tree.lhs[0].literal)     # 'f:foo'
```

## Développement

```bash
pip install -e ".[dev]"
pytest
```

## Licence

MIT
