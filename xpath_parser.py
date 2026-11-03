"""
xpath_parser.py — XPath 1.0 parser, équivalent Python de XML::XPath::Parser (Perl).

Produit un AST modifiable en place ; tous les nœuds ont as_string() pour la
sérialisation aller-retour.

Usage :
    from xpath_parser import Parser
    p = Parser()
    tree = p.parse('//f:foo[@bar="x"]')
    print(tree.as_string())          # //f:foo[@bar="x"]
    print(tree.lhs[0].literal)       # 'f:foo'
"""

import re

# ---------------------------------------------------------------------------
# AST nodes
# ---------------------------------------------------------------------------

class XPathNode:
    """Classe de base pour tous les nœuds de l'AST XPath."""
    def as_string(self):
        raise NotImplementedError(type(self).__name__)


# Precedence of the binary operators of XPath 1.0, lowest first. as_string writes
# parentheses where the tree needs them: a child binds less than its parent, or as
# much on the right (all these operators group to the left).
_PRECEDENCE = {
    'or': 1, 'and': 2, '=': 3, '!=': 3, '<': 4, '>': 4, '<=': 4, '>=': 4,
    '+': 5, '-': 5, '*': 6, 'div': 6, 'mod': 6, 'unary-': 7, '|': 8,
}
_PRIMARY = 9
_SPACED = frozenset(['or', 'and', 'div', 'mod'])


def _precedence(node):
    """Precedence of a node as an operand."""
    if isinstance(node, Expr):
        if node.op is not None:
            return _PRECEDENCE[node.op]
        if node.predicates:
            return _PRIMARY             # a filter expression: (...)[...]
        return _precedence(node.lhs)
    return _PRIMARY


def _operand(node, minimum):
    """node.as_string(), in parentheses if it binds less than minimum."""
    text = node.as_string()
    return '(' + text + ')' if _precedence(node) < minimum else text


def _primary(node):
    """node.as_string() as a primary expression, before a predicate or a path."""
    if isinstance(node, (Literal, Number, VariableReference, Function)):
        return node.as_string()
    if isinstance(node, Expr) and node.op is None and not node.predicates:
        return _primary(node.lhs)
    return '(' + node.as_string() + ')'


class Expr(XPathNode):
    """
    Nœud d'expression — miroir de XML::XPath::Expr.

    Trois rôles :
      1. Enveloppe de niveau supérieur : op=None, lhs=nœud_interne, rhs=None
      2. Expression binaire            : op='=',  lhs=gauche,        rhs=droite
      3. Expression unaire             : op='-',  lhs=opérande,      rhs=None

    Champs :
      lhs        — opérande gauche / expression primaire (XPathNode)
      rhs        — opérande droit (XPathNode ou None)
      op         — opérateur chaîne ou None
      predicates — liste de prédicats (généralement vide)
    """
    def __init__(self, lhs=None, rhs=None, op=None, predicates=None):
        self.lhs = lhs
        self.rhs = rhs
        self.op  = op
        self.predicates = predicates if predicates is not None else []

    def as_string(self):
        if self.op is None:
            s = self.lhs.as_string() if self.lhs is not None else ''
            if self.predicates:
                s = _primary(self.lhs)
        else:
            if self.op == 'unary-':
                operand = _operand(self.lhs, _PRECEDENCE['unary-'])
                # '- -1', not '--1'
                s = '- ' + operand if operand.startswith('-') else '-' + operand
            else:
                prec = _PRECEDENCE[self.op]
                lhs = _operand(self.lhs, prec)
                rhs = _operand(self.rhs, prec + 1)
                # Spaces around the word operators, which would join the names around
                # them, and around '-' after a name, of which it would be part.
                if self.op in _SPACED or (self.op == '-' and lhs[-1:] not in (')', ']', '"', "'")):
                    s = lhs + ' ' + self.op + ' ' + rhs
                else:
                    s = lhs + self.op + rhs
            if self.predicates:
                s = '(' + s + ')'
        for p in self.predicates:
            s += '[' + p.as_string() + ']'
        return s


class LocationPath(XPathNode):
    """
    Chemin de localisation — miroir de XML::XPath::LocationPath (ref tableau Perl).

    Accès liste : len(), iter(), [i].

    Champs :
      steps — liste de Step
      seps  — liste de séparateurs (même longueur que steps) :
                seps[0]   : '' (relatif), '/' (absolu), '//' (commence par //)
                seps[i>0] : '/' ou '//'
    """
    def __init__(self):
        self.steps = []
        self.seps  = []

    def _append(self, step, sep):
        self.steps.append(step)
        self.seps.append(sep)

    # Interface liste (miroir du déréférencement de tableau Perl)
    def __len__(self):      return len(self.steps)
    def __iter__(self):     return iter(self.steps)
    def __getitem__(self, i): return self.steps[i]

    def as_string(self):
        return ''.join(sep + (step.as_string() if isinstance(step, Step) else _primary(step))
                       for sep, step in zip(self.seps, self.steps))


class Step(XPathNode):
    """
    Un pas dans un chemin de localisation — miroir de XML::XPath::Step.

    Champs :
      axis        — nom de l'axe ('child', 'attribute', 'descendant'…) ou None
      axis_method — identique à axis (compat XML::LibXML)
      literal     — test de nom ('f:N', 'stmt', '*', '.', '..') ou None
      test        — test de type nœud ('text', 'node', 'comment',
                    'processing-instruction') ou None
      predicates  — liste de nœuds prédicats
    """
    def __init__(self, axis=None, literal=None, test=None,
                 predicates=None, axis_method=None):
        self.axis        = axis
        self.axis_method = axis_method
        self.literal     = literal
        self.test        = test
        self.predicates  = predicates if predicates is not None else []

    def as_string(self):
        if self.literal in ('.', '..'):
            s = self.literal
            for p in self.predicates:
                s += '[' + p.as_string() + ']'
            return s

        # Préfixe d'axe
        if self.axis == 'attribute':
            ax = '@'
        elif self.axis and self.axis != 'child':
            ax = self.axis + '::'
        else:
            ax = ''

        # Test de nœud
        if self.test == 'processing-instruction' and self.literal is not None:
            quote = "'" if '"' in self.literal else '"'
            nt = self.test + '(' + quote + self.literal + quote + ')'
        elif self.test:
            nt = self.test + '()'
        elif self.literal is not None:
            nt = self.literal
        else:
            nt = '*'

        s = ax + nt
        for p in self.predicates:
            s += '[' + p.as_string() + ']'
        return s


class Number(XPathNode):
    """Littéral numérique."""
    def __init__(self, value):
        self.value = value  # int ou float

    def as_string(self):
        if isinstance(self.value, float) and self.value == int(self.value):
            return str(int(self.value))
        if isinstance(self.value, float):
            text = repr(self.value)
            if 'e' in text or 'E' in text:
                text = ('%.20f' % self.value).rstrip('0')
            return text
        return str(self.value)


class Literal(XPathNode):
    """Littéral chaîne."""
    def __init__(self, value, quote='"'):
        self.value = value
        self.quote = quote

    def as_string(self):
        return self.quote + self.value + self.quote


class Function(XPathNode):
    """
    Appel de fonction — miroir de XML::XPath::Function.

    Champs :
      name   — nom de la fonction
      params — liste de nœuds arguments
    """
    def __init__(self, name, params=None):
        self.name   = name
        self.params = params if params is not None else []

    def as_string(self):
        return self.name + '(' + ','.join(p.as_string() for p in self.params) + ')'


class VariableReference(XPathNode):
    """Référence de variable $name."""
    def __init__(self, name):
        self.name = name

    def as_string(self):
        return '$' + self.name


class Root(XPathNode):
    """Racine du document '/'."""
    def as_string(self):
        return '/'


# ---------------------------------------------------------------------------
# Tokeniseur
# ---------------------------------------------------------------------------

# Types de tokens
TK_EOF      = 'EOF'
TK_NUMBER   = 'NUMBER'
TK_LITERAL  = 'LITERAL'
TK_NAME     = 'NAME'
TK_SLASH    = 'SLASH'
TK_DSLASH   = 'DSLASH'
TK_DOT      = 'DOT'
TK_DDOT     = 'DDOT'
TK_AT       = 'AT'
TK_LPAREN   = 'LPAREN'
TK_RPAREN   = 'RPAREN'
TK_LBRACKET = 'LBRACKET'
TK_RBRACKET = 'RBRACKET'
TK_COMMA    = 'COMMA'
TK_DCOLON   = 'DCOLON'
TK_STAR     = 'STAR'
TK_PIPE     = 'PIPE'
TK_PLUS     = 'PLUS'
TK_MINUS    = 'MINUS'
TK_EQ       = 'EQ'
TK_NEQ      = 'NEQ'
TK_LT       = 'LT'
TK_GT       = 'GT'
TK_LE       = 'LE'
TK_GE       = 'GE'
TK_DOLLAR   = 'DOLLAR'
TK_OR       = 'OR'
TK_AND      = 'AND'
TK_MOD      = 'MOD'
TK_DIV      = 'DIV'

# Axes XPath 1.0
_AXES = frozenset([
    'ancestor', 'ancestor-or-self', 'attribute', 'child',
    'descendant', 'descendant-or-self', 'following', 'following-sibling',
    'namespace', 'parent', 'preceding', 'preceding-sibling', 'self',
])

# Tests de type nœud
_NODE_TYPES = frozenset(['text', 'node', 'comment', 'processing-instruction'])

# Opérateurs mots-clés
_KW_OPS = {'or': TK_OR, 'and': TK_AND, 'mod': TK_MOD, 'div': TK_DIV}

# NCName : [A-Za-z_][A-Za-z0-9_.\-]*  (inclut les tirets, valides dans XML)
_NCNAME = re.compile(r'[A-Za-z_][A-Za-z0-9_.\\-]*')
# Réécrire sans le double backslash pour que le tiret soit littéral dans [...]
_NCNAME = re.compile(r'[A-Za-z_][A-Za-z0-9_.\-]*')

_NUMBER = re.compile(r'\d+(\.\d*)?|\.\d+')


class _Token:
    __slots__ = ('type', 'value', 'quote')

    def __init__(self, type_, value, quote='"'):
        self.type  = type_
        self.value = value
        self.quote = quote

    def __repr__(self):
        return f'Token({self.type!r}, {self.value!r})'


def _tokenize(s):
    """
    Tokenise une expression XPath 1.0 en respectant les règles de
    désambiguïsation de la spécification (§3.7).

    after_primary=True  ↔ le dernier token significatif est un token primaire
                           (name, ], ), .., ., nombre, littéral) : le suivant
                           peut être un opérateur.
    after_primary=False ↔ le dernier token est un opérateur / début : le
                           suivant est un NameTest ou une expression primaire.
    """
    tokens = []
    i = 0
    n = len(s)
    after_primary = False  # début = contexte opérateur

    while i < n:
        # Sauter les espaces
        while i < n and s[i] in ' \t\n\r':
            i += 1
        if i >= n:
            break

        c = s[i]

        # Nombre
        m = _NUMBER.match(s, i)
        if m and (c.isdigit() or (c == '.' and i + 1 < n and s[i + 1].isdigit())):
            raw = m.group()
            val = float(raw) if '.' in raw else int(raw)
            tokens.append(_Token(TK_NUMBER, val))
            i = m.end()
            after_primary = True
            continue

        # Littéral chaîne
        if c in ('"', "'"):
            q = c
            j = i + 1
            while j < n and s[j] != q:
                j += 1
            tok = _Token(TK_LITERAL, s[i + 1:j], quote=q)
            tokens.append(tok)
            i = j + 1
            after_primary = True
            continue

        # Tokens à deux caractères
        two = s[i:i + 2]
        if two == '//':
            tokens.append(_Token(TK_DSLASH, '//'))
            i += 2; after_primary = False; continue
        if two == '::':
            tokens.append(_Token(TK_DCOLON, '::'))
            i += 2; after_primary = False; continue
        if two == '..':
            tokens.append(_Token(TK_DDOT, '..'))
            i += 2; after_primary = True; continue
        if two == '!=':
            tokens.append(_Token(TK_NEQ, '!='))
            i += 2; after_primary = False; continue
        if two == '<=':
            tokens.append(_Token(TK_LE, '<='))
            i += 2; after_primary = False; continue
        if two == '>=':
            tokens.append(_Token(TK_GE, '>='))
            i += 2; after_primary = False; continue

        # Tokens à un caractère
        _one = {
            '/': TK_SLASH, '.': TK_DOT, '@': TK_AT,
            '(': TK_LPAREN, ')': TK_RPAREN,
            '[': TK_LBRACKET, ']': TK_RBRACKET,
            ',': TK_COMMA, '*': TK_STAR, '|': TK_PIPE,
            '+': TK_PLUS, '-': TK_MINUS,
            '=': TK_EQ, '<': TK_LT, '>': TK_GT,
        }
        if c in _one:
            tt = _one[c]
            tokens.append(_Token(tt, c))
            i += 1
            # after_primary : True après ) ] .. . * (en tant que NameTest)
            after_primary = c in (')', ']')
            continue

        if c == '$':
            i += 1
            m = _NCNAME.match(s, i)
            if not m:
                raise SyntaxError(f'Nom de variable attendu après $ en position {i}')
            tokens.append(_Token(TK_DOLLAR, m.group()))
            i = m.end()
            after_primary = True
            continue

        # Nom (NCName, éventuellement QName avec préfixe)
        m = _NCNAME.match(s, i)
        if m:
            name = m.group()
            j = m.end()

            # QName : préfixe:local  (mais pas ::)
            if j < n and s[j] == ':' and (j + 1 >= n or s[j + 1] != ':'):
                j2 = j + 1
                if j2 < n and s[j2] == '*':
                    name = name + ':*'
                    j = j2 + 1
                else:
                    m2 = _NCNAME.match(s, j2)
                    if m2:
                        name = name + ':' + m2.group()
                        j = m2.end()

            # Désambiguïsation : opérateur-clé seulement si after_primary=True
            if after_primary and name in _KW_OPS:
                tokens.append(_Token(_KW_OPS[name], name))
                i = j
                after_primary = False
                continue

            tokens.append(_Token(TK_NAME, name))
            i = j
            after_primary = True
            continue

        raise SyntaxError(f'Caractère inattendu {c!r} en position {i} dans {s!r}')

    tokens.append(_Token(TK_EOF, None))
    return tokens


# ---------------------------------------------------------------------------
# Parseur (descente récursive)
# ---------------------------------------------------------------------------

class _Parser:
    """Parseur XPath 1.0 par descente récursive."""

    def parse(self, s):
        self._toks = _tokenize(s)
        self._pos  = 0
        inner = self._expr()
        if self._peek().type != TK_EOF:
            raise SyntaxError(f'Token inattendu {self._peek()} après la fin de l\'expression')
        # Retourne toujours un Expr (comme XML::XPath::Parser) :
        # - si inner est déjà un Expr (binaire, unaire…) → on le retourne tel quel
        # - sinon (LocationPath, Function, Literal…) → on l'enveloppe
        if isinstance(inner, Expr):
            return inner
        return Expr(lhs=inner)

    # ---- accesseurs tokens -------------------------------------------------

    def _peek(self, offset=0):
        i = self._pos + offset
        return self._toks[i] if i < len(self._toks) else _Token(TK_EOF, None)

    def _consume(self, expected=None):
        t = self._toks[self._pos]
        if expected and t.type != expected:
            raise SyntaxError(f'Attendu {expected}, obtenu {t!r}')
        self._pos += 1
        return t

    # ---- grammaire ---------------------------------------------------------

    def _expr(self):
        return self._or_expr()

    def _or_expr(self):
        lhs = self._and_expr()
        while self._peek().type == TK_OR:
            self._consume()
            rhs = self._and_expr()
            lhs = Expr(lhs=lhs, rhs=rhs, op='or')
        return lhs

    def _and_expr(self):
        lhs = self._eq_expr()
        while self._peek().type == TK_AND:
            self._consume()
            rhs = self._eq_expr()
            lhs = Expr(lhs=lhs, rhs=rhs, op='and')
        return lhs

    def _eq_expr(self):
        lhs = self._rel_expr()
        while self._peek().type in (TK_EQ, TK_NEQ):
            op = self._consume().value
            rhs = self._rel_expr()
            lhs = Expr(lhs=lhs, rhs=rhs, op=op)
        return lhs

    def _rel_expr(self):
        lhs = self._add_expr()
        while self._peek().type in (TK_LT, TK_GT, TK_LE, TK_GE):
            op = self._consume().value
            rhs = self._add_expr()
            lhs = Expr(lhs=lhs, rhs=rhs, op=op)
        return lhs

    def _add_expr(self):
        lhs = self._mul_expr()
        while self._peek().type in (TK_PLUS, TK_MINUS):
            op = self._consume().value
            rhs = self._mul_expr()
            lhs = Expr(lhs=lhs, rhs=rhs, op=op)
        return lhs

    def _mul_expr(self):
        lhs = self._unary_expr()
        while self._peek().type in (TK_STAR, TK_MOD, TK_DIV):
            t = self._consume()
            op = '*' if t.type == TK_STAR else t.value
            rhs = self._unary_expr()
            lhs = Expr(lhs=lhs, rhs=rhs, op=op)
        return lhs

    def _unary_expr(self):
        if self._peek().type == TK_MINUS:
            self._consume()
            return Expr(lhs=self._unary_expr(), op='unary-')
        return self._union_expr()

    def _union_expr(self):
        lhs = self._path_expr()
        while self._peek().type == TK_PIPE:
            self._consume()
            rhs = self._path_expr()
            lhs = Expr(lhs=lhs, rhs=rhs, op='|')
        return lhs

    def _path_expr(self):
        t = self._peek()

        # Début d'un chemin de localisation
        if t.type in (TK_SLASH, TK_DSLASH, TK_DOT, TK_DDOT, TK_AT):
            return self._location_path()

        # Nom suivi de '::' → axe → chemin
        if t.type == TK_NAME and self._peek(1).type == TK_DCOLON:
            return self._location_path()

        # Nom suivi de '(' → fonction ou NodeType
        if t.type == TK_NAME and self._peek(1).type == TK_LPAREN:
            if t.value in _NODE_TYPES:
                return self._location_path()
            return self._filter_path(self._filter_expr())

        # '*' → NameTest
        if t.type == TK_STAR:
            return self._location_path()

        # Nom simple (sans '::' ni '(') → chemin de localisation (axe enfant)
        if t.type == TK_NAME:
            return self._location_path()

        # Reste : expression filtre (variable, parenthèse, littéral, nombre)
        return self._filter_path(self._filter_expr())

    def _filter_path(self, filt):
        """A filter expression followed by '/' or '//' and a relative path: the filter is
        the first element of a LocationPath, as in XML::XPath."""
        if self._peek().type not in (TK_SLASH, TK_DSLASH):
            return filt
        path = LocationPath()
        path._append(filt, '')
        while self._peek().type in (TK_SLASH, TK_DSLASH):
            sep = '//' if self._consume().type == TK_DSLASH else '/'
            path._append(self._step(), sep)
        return path

    def _filter_expr(self):
        primary = self._primary_expr()
        preds = []
        while self._peek().type == TK_LBRACKET:
            preds.append(self._predicate())
        if preds:
            if isinstance(primary, Expr):
                primary.predicates = preds
            else:
                primary = Expr(lhs=primary, predicates=preds)
        return primary

    def _primary_expr(self):
        t = self._peek()

        if t.type == TK_LPAREN:
            self._consume()
            e = self._expr()
            self._consume(TK_RPAREN)
            return e

        if t.type == TK_LITERAL:
            self._consume()
            return Literal(t.value, t.quote)

        if t.type == TK_NUMBER:
            self._consume()
            return Number(t.value)

        if t.type == TK_DOLLAR:
            self._consume()
            return VariableReference(t.value)

        if t.type == TK_NAME and self._peek(1).type == TK_LPAREN:
            return self._function_call()

        raise SyntaxError(f'Expression primaire attendue, obtenu {t!r}')

    def _function_call(self):
        name = self._consume(TK_NAME).value
        self._consume(TK_LPAREN)
        params = []
        if self._peek().type != TK_RPAREN:
            params.append(self._expr())
            while self._peek().type == TK_COMMA:
                self._consume()
                params.append(self._expr())
        self._consume(TK_RPAREN)
        return Function(name, params)

    def _predicate(self):
        self._consume(TK_LBRACKET)
        e = self._expr()
        self._consume(TK_RBRACKET)
        if not isinstance(e, Expr):
            e = Expr(lhs=e)
        return e

    def _location_path(self):
        t = self._peek()
        path = LocationPath()

        if t.type == TK_DSLASH:
            self._consume()
            step = self._step()
            path._append(step, '//')
        elif t.type == TK_SLASH:
            self._consume()
            # '/' seul → racine
            if self._peek().type in (
                TK_EOF, TK_RBRACKET, TK_RPAREN, TK_COMMA, TK_PIPE,
                TK_OR, TK_AND, TK_EQ, TK_NEQ, TK_LT, TK_GT, TK_LE, TK_GE,
                TK_PLUS, TK_MINUS,
            ):
                return Root()
            step = self._step()
            path._append(step, '/')
        else:
            step = self._step()
            path._append(step, '')

        # Suite du chemin
        while self._peek().type in (TK_SLASH, TK_DSLASH):
            sep_type = self._peek().type
            self._consume()
            step = self._step()
            path._append(step, '//' if sep_type == TK_DSLASH else '/')

        return path

    def _step(self):
        t = self._peek()

        # '.' et '..'
        if t.type == TK_DDOT:
            self._consume()
            return Step(axis='parent', literal='..')
        if t.type == TK_DOT:
            self._consume()
            return Step(axis='self', literal='.')

        # '@' → axe attribut
        if t.type == TK_AT:
            self._consume()
            literal, test = self._node_test()
            step = Step(axis='attribute', axis_method='attribute',
                        literal=literal, test=test)
            step.predicates = self._predicates()
            return step

        # Nom suivi de '::' → axe explicite
        if t.type == TK_NAME and self._peek(1).type == TK_DCOLON:
            axis = t.value
            if axis not in _AXES:
                raise SyntaxError(f'Axe inconnu : {axis!r}')
            self._consume()   # nom de l'axe
            self._consume()   # '::'
            literal, test = self._node_test()
            step = Step(axis=axis, axis_method=axis,
                        literal=literal, test=test)
            step.predicates = self._predicates()
            return step

        # Axe enfant implicite
        literal, test = self._node_test()
        step = Step(axis='child', literal=literal, test=test)
        step.predicates = self._predicates()
        return step

    def _node_test(self):
        """Retourne (literal, test) : l'un des deux est None."""
        t = self._peek()

        if t.type == TK_STAR:
            self._consume()
            return '*', None

        if t.type == TK_NAME:
            name = t.value
            if name in _NODE_TYPES and self._peek(1).type == TK_LPAREN:
                self._consume()          # nom du type
                self._consume(TK_LPAREN)
                # processing-instruction peut avoir un argument littéral
                arg = None
                if self._peek().type == TK_LITERAL:
                    arg = self._consume().value
                self._consume(TK_RPAREN)
                return arg, name
            self._consume()
            return name, None

        raise SyntaxError(f'Test de nœud attendu, obtenu {t!r}')

    def _predicates(self):
        preds = []
        while self._peek().type == TK_LBRACKET:
            preds.append(self._predicate())
        return preds


# ---------------------------------------------------------------------------
# API publique
# ---------------------------------------------------------------------------

class Parser:
    """
    Parseur XPath 1.0.

    Usage (miroir de Perl : XML::XPath::Parser->new()->parse($xpath)) :

        p = Parser()
        tree = p.parse('//f:foo[@bar="x"]')
        print(tree.as_string())       # //f:foo[@bar="x"]
        print(tree.lhs[0].literal)    # 'f:foo'
    """

    def __init__(self):
        self._impl = _Parser()

    def parse(self, s):
        """Parse une expression XPath et retourne un Expr (nœud racine de l'AST)."""
        return self._impl.parse(s)
