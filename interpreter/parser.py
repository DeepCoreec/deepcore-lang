"""
parser.py — Parser de DeepCore Lang v2.0
Convierte tokens en un AST (Abstract Syntax Tree).
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from .lexer import Token, TT, tokenize


# ── Nodos del AST ─────────────────────────────────────────────────────────────

@dataclass
class Node:
    line: int = field(default=0, repr=False, kw_only=True)

@dataclass
class Program(Node):
    body: list[Node]

@dataclass
class LetStmt(Node):
    name:     str
    type_ann: str | None
    value:    Node | None
    constant: bool = False

@dataclass
class FnDef(Node):
    name:       str
    params:     list[tuple[str, str | None, Node | None]]  # (nombre, tipo, default)
    ret_type:   str | None
    body:       list[Node]
    decorators: list[str]
    is_async:   bool = False

@dataclass
class ClassDef(Node):
    name:    str
    parents: list[str]
    attrs:   list[tuple[str, str | None, Node | None]]
    methods: list[FnDef]

@dataclass
class AppDef(Node):
    name:    str
    targets: list[str]
    body:    list[Node]

@dataclass
class ReturnStmt(Node):
    value: Node | None

@dataclass
class YieldStmt(Node):
    value: Node | None

@dataclass
class RaiseStmt(Node):
    value: Node | None

@dataclass
class DelStmt(Node):
    target: Node

@dataclass
class IfStmt(Node):
    condition:    Node
    then_body:    list[Node]
    elif_clauses: list[tuple[Node, list[Node]]]
    else_body:    list[Node]

@dataclass
class ForStmt(Node):
    var:      str | list[str]   # puede ser "x" o ["x","y"] para unpacking
    iterable: Node
    body:     list[Node]
    else_body: list[Node] = field(default_factory=list)

@dataclass
class WhileStmt(Node):
    condition: Node
    body:      list[Node]
    else_body: list[Node] = field(default_factory=list)

@dataclass
class TryCatchStmt(Node):
    try_body:     list[Node]
    catches:      list[tuple[str | None, str | None, list[Node]]]  # (tipo, alias, body)
    finally_body: list[Node]

@dataclass
class UseStmt(Node):
    modules: list[str]

@dataclass
class ImportStmt(Node):
    path:   str          # "mimodulo" o "subcarpeta.mod"
    names:  list[str]    # from X import a, b  — vacío si import X
    alias:  str | None   # import X as Y

@dataclass
class GlobalStmt(Node):
    names: list[str]

@dataclass
class OnStmt(Node):
    event: str
    arg:   str | None
    body:  list[Node]

@dataclass
class ExprStmt(Node):
    expr: Node

@dataclass
class BinOp(Node):
    left:  Node
    op:    str
    right: Node

@dataclass
class UnaryOp(Node):
    op:    str
    right: Node

@dataclass
class IfExpr(Node):        # expresión ternaria: valor if cond else otro
    condition: Node
    then_val:  Node
    else_val:  Node

@dataclass
class CallExpr(Node):
    callee: Node
    args:   list[Node]
    kwargs: dict[str, Node]
    star_args: Node | None = None   # *args

@dataclass
class AttrAccess(Node):
    obj:  Node
    attr: str

@dataclass
class Ident(Node):
    name: str

@dataclass
class Literal(Node):
    value: Any

@dataclass
class FString(Node):
    template: str

@dataclass
class ListLiteral(Node):
    elements: list[Node]

@dataclass
class TupleLiteral(Node):
    elements: list[Node]

@dataclass
class SetLiteral(Node):
    elements: list[Node]

@dataclass
class MapLiteral(Node):
    pairs: list[tuple[Node, Node]]

@dataclass
class Assign(Node):
    target: Node
    value:  Node

@dataclass
class AugAssign(Node):
    target: Node
    op:     str      # +=, -=, *=, /=, %=
    value:  Node

@dataclass
class IndexExpr(Node):
    obj:   Node
    index: Node

@dataclass
class SliceExpr(Node):
    obj:   Node
    start: Node | None
    stop:  Node | None
    step:  Node | None

@dataclass
class LambdaExpr(Node):
    params: list[str]
    body:   Node

@dataclass
class ListComp(Node):
    expr:      Node
    var:       str
    iterable:  Node
    condition: Node | None

@dataclass
class PassStmt(Node): pass
@dataclass
class BreakStmt(Node): pass
@dataclass
class ContinueStmt(Node): pass


# ── Parser ────────────────────────────────────────────────────────────────────

class ParseError(Exception):
    def __init__(self, msg, token: Token):
        super().__init__(f'[Línea {token.line}] Error de sintaxis: {msg} (encontré {token.value!r})')
        self.token = token


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = [t for t in tokens if t.type != TT.COMMENT]
        self.pos    = 0
        self._depth = 0   # nesting depth inside (, [, {

    def peek(self, offset=0) -> Token:
        p = self.pos + offset
        if p < len(self.tokens):
            return self.tokens[p]
        return self.tokens[-1]  # EOF

    def advance(self) -> Token:
        t = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return t

    def check(self, tt: TT, value=None) -> bool:
        t = self.peek()
        if t.type != tt:
            return False
        return value is None or t.value == value

    def match(self, tt: TT, value=None) -> Token | None:
        if self.check(tt, value):
            return self.advance()
        return None

    def expect(self, tt: TT, value=None, msg: str = '') -> Token:
        t = self.match(tt, value)
        if t is None:
            expected = repr(value) if value else tt.name
            raise ParseError(msg or f'Se esperaba {expected}', self.peek())
        return t

    def skip_newlines(self):
        """Skip newlines (and INDENT/DEDENT when inside brackets)."""
        _skip = {TT.NEWLINE, TT.SEMICOLON}
        if self._depth > 0:
            _skip |= {TT.INDENT, TT.DEDENT}
        while self.peek().type in _skip:
            self.advance()

    def _open_bracket(self):
        """Call after consuming (, [, {"""
        self._depth += 1

    def _close_bracket(self):
        """Call before consuming ), ], }"""
        self._depth -= 1

    def parse(self) -> Program:
        body = []
        self.skip_newlines()
        while not self.check(TT.EOF):
            stmt = self.parse_stmt()
            if stmt:
                body.append(stmt)
            self.skip_newlines()
        return Program(body=body, line=1)

    def parse_block(self) -> list[Node]:
        self.expect(TT.NEWLINE)
        self.expect(TT.INDENT)
        stmts = []
        while not self.check(TT.DEDENT) and not self.check(TT.EOF):
            self.skip_newlines()
            if self.check(TT.DEDENT):
                break
            stmt = self.parse_stmt()
            if stmt:
                stmts.append(stmt)
        self.match(TT.DEDENT)
        if not stmts:
            stmts.append(PassStmt(line=0))
        return stmts

    def parse_stmt(self) -> Node | None:
        t = self.peek()

        # Decoradores @
        decorators = []
        while t.type == TT.AT:
            self.advance()
            name = self.advance().value
            if name == 'voice' and self.check(TT.STRING):
                desc = self.advance().value
                decorators.append(f'voice:{desc}')
            elif name == 'target':
                self.expect(TT.LPAREN)
                targets = []
                while not self.check(TT.RPAREN):
                    targets.append(self.advance().value)
                    self.match(TT.COMMA)
                self.expect(TT.RPAREN)
                decorators.append(f'target:{",".join(str(x) for x in targets)}')
            else:
                # @decorator con argumentos opcionales
                if self.check(TT.LPAREN):
                    self.advance()
                    depth = 1
                    args_str = ''
                    while depth > 0 and not self.check(TT.EOF):
                        tk = self.advance()
                        if tk.type == TT.LPAREN: depth += 1
                        elif tk.type == TT.RPAREN: depth -= 1
                        if depth > 0: args_str += str(tk.value)
                    decorators.append(f'{name}({args_str})')
                else:
                    decorators.append(name)
            self.skip_newlines()
            t = self.peek()

        if t.type == TT.KEYWORD:
            v = t.value
            if v == 'let':      return self.parse_let(constant=False)
            if v == 'const':    return self.parse_let(constant=True)
            if v == 'fn':       return self.parse_fn(decorators)
            if v == 'async':
                self.advance()
                if self.check(TT.KEYWORD, 'fn'):
                    fn = self.parse_fn(decorators)
                    fn.is_async = True
                    return fn
            if v == 'class':    return self.parse_class()
            if v == 'app':      return self.parse_app()
            if v == 'if':       return self.parse_if()
            if v == 'for':      return self.parse_for()
            if v == 'while':    return self.parse_while()
            if v == 'return':   return self.parse_return()
            if v == 'yield':    return self.parse_yield()
            if v == 'raise':    return self.parse_raise()
            if v == 'del':      return self.parse_del()
            if v == 'use':      return self.parse_use()
            if v == 'import':   return self.parse_import()
            if v == 'from':     return self.parse_from_import()
            if v == 'global':   return self.parse_global()
            if v == 'on':       return self.parse_on()
            if v == 'try':      return self.parse_try()
            if v == 'pass':
                self.advance(); self.match(TT.NEWLINE)
                return PassStmt(line=t.line)
            if v == 'break':
                self.advance(); self.match(TT.NEWLINE)
                return BreakStmt(line=t.line)
            if v == 'continue':
                self.advance(); self.match(TT.NEWLINE)
                return ContinueStmt(line=t.line)

        # Expresión o asignación
        expr = self.parse_expr()

        # Asignación aumentada
        aug_ops = {
            TT.PLUS_EQ: '+=', TT.MINUS_EQ: '-=', TT.STAR_EQ: '*=',
            TT.SLASH_EQ: '/=', TT.PERCENT_EQ: '%=',
        }
        for tt, op in aug_ops.items():
            if self.check(tt):
                self.advance()
                value = self.parse_expr()
                self.match(TT.NEWLINE)
                return AugAssign(target=expr, op=op, value=value, line=t.line)

        # Asignación simple
        if self.check(TT.EQ):
            self.advance()
            value = self.parse_expr()
            self.match(TT.NEWLINE)
            return Assign(target=expr, value=value, line=t.line)

        self.match(TT.NEWLINE)
        return ExprStmt(expr=expr, line=t.line)

    def parse_let(self, constant=False) -> LetStmt:
        t = self.advance()   # consume 'let' o 'const'
        name = self.expect(TT.IDENT).value
        type_ann = None
        if self.match(TT.COLON):
            type_ann = self._parse_type_ann()
        value = None
        if self.match(TT.EQ):
            value = self.parse_expr()
        self.match(TT.NEWLINE)
        return LetStmt(name=name, type_ann=type_ann, value=value,
                       constant=constant, line=t.line)

    def _parse_type_ann(self) -> str:
        """Parsea anotación de tipo, incluyendo genéricos como List[Int]."""
        name = self.advance().value
        if self.check(TT.LBRACKET):
            self.advance()
            inner = self._parse_type_ann()
            self.expect(TT.RBRACKET)
            return f'{name}[{inner}]'
        return str(name)

    def parse_fn(self, decorators=None) -> FnDef:
        t = self.expect(TT.KEYWORD, 'fn')
        name = self.expect(TT.IDENT).value
        self.expect(TT.LPAREN)
        params = []
        while not self.check(TT.RPAREN) and not self.check(TT.EOF):
            pname = self.expect(TT.IDENT).value
            ptype = None
            pdefault = None
            if self.match(TT.COLON):
                ptype = self._parse_type_ann()
            if self.match(TT.EQ):
                pdefault = self.parse_expr()
            params.append((pname, ptype, pdefault))
            self.match(TT.COMMA)
        self.expect(TT.RPAREN)
        ret_type = None
        if self.match(TT.ARROW):
            ret_type = self._parse_type_ann()
        elif self.check(TT.TYPE) and not self.check(TT.COLON):
            ret_type = self.advance().value
        self.expect(TT.COLON)
        body = self.parse_block()
        return FnDef(name=name, params=params, ret_type=ret_type,
                     body=body, decorators=decorators or [], line=t.line)

    def parse_class(self) -> ClassDef:
        t = self.expect(TT.KEYWORD, 'class')
        name = self.expect(TT.IDENT).value
        parents = []
        if self.match(TT.LPAREN):
            while not self.check(TT.RPAREN):
                parents.append(self.advance().value)
                self.match(TT.COMMA)
            self.expect(TT.RPAREN)
        self.expect(TT.COLON)
        self.expect(TT.NEWLINE)
        self.expect(TT.INDENT)
        attrs   = []
        methods = []
        while not self.check(TT.DEDENT) and not self.check(TT.EOF):
            self.skip_newlines()
            if self.check(TT.DEDENT):
                break
            # Decoradores en métodos
            decs = []
            while self.check(TT.AT):
                self.advance()
                decs.append(self.advance().value)
                self.skip_newlines()
            if self.check(TT.KEYWORD, 'fn'):
                methods.append(self.parse_fn(decs))
            elif self.check(TT.IDENT):
                aname = self.advance().value
                atype = None
                adefault = None
                if self.match(TT.COLON):
                    atype = self._parse_type_ann()
                if self.match(TT.EQ):
                    adefault = self.parse_expr()
                attrs.append((aname, atype, adefault))
                self.match(TT.NEWLINE)
        self.match(TT.DEDENT)
        return ClassDef(name=name, parents=parents, attrs=attrs,
                        methods=methods, line=t.line)

    def parse_app(self) -> AppDef:
        t = self.expect(TT.KEYWORD, 'app')
        name = self.expect(TT.IDENT).value
        targets = []
        if self.check(TT.AT):
            self.advance()
            kw = self.advance().value
            if kw == 'target':
                self.expect(TT.LPAREN)
                while not self.check(TT.RPAREN):
                    targets.append(self.advance().value)
                    self.match(TT.COMMA)
                self.expect(TT.RPAREN)
        self.expect(TT.COLON)
        body = self.parse_block()
        return AppDef(name=name, targets=targets, body=body, line=t.line)

    def parse_if(self) -> IfStmt:
        t = self.expect(TT.KEYWORD, 'if')
        cond = self.parse_expr()
        self.expect(TT.COLON)
        then = self.parse_block()
        elif_clauses = []
        else_body    = []
        self.skip_newlines()
        while self.check(TT.KEYWORD, 'elif'):
            self.advance()
            ec = self.parse_expr()
            self.expect(TT.COLON)
            eb = self.parse_block()
            elif_clauses.append((ec, eb))
            self.skip_newlines()
        if self.check(TT.KEYWORD, 'else'):
            self.advance()
            self.expect(TT.COLON)
            else_body = self.parse_block()
        return IfStmt(condition=cond, then_body=then,
                      elif_clauses=elif_clauses, else_body=else_body, line=t.line)

    def parse_for(self) -> ForStmt:
        t = self.expect(TT.KEYWORD, 'for')
        # Soporte para unpacking: for x, y in items:
        if self.check(TT.IDENT) and self.peek(1).type == TT.COMMA:
            var_list = [self.expect(TT.IDENT).value]
            while self.match(TT.COMMA):
                var_list.append(self.expect(TT.IDENT).value)
            var = var_list
        else:
            var = self.expect(TT.IDENT).value
        self.expect(TT.KEYWORD, 'in')
        # parse_or() to avoid ternary 'if' consuming the ':'
        iterable = self.parse_or()
        self.expect(TT.COLON)
        body = self.parse_block()
        else_body = []
        self.skip_newlines()
        if self.check(TT.KEYWORD, 'else'):
            self.advance()
            self.expect(TT.COLON)
            else_body = self.parse_block()
        return ForStmt(var=var, iterable=iterable, body=body,
                       else_body=else_body, line=t.line)

    def parse_while(self) -> WhileStmt:
        t = self.expect(TT.KEYWORD, 'while')
        cond = self.parse_expr()
        self.expect(TT.COLON)
        body = self.parse_block()
        else_body = []
        self.skip_newlines()
        if self.check(TT.KEYWORD, 'else'):
            self.advance()
            self.expect(TT.COLON)
            else_body = self.parse_block()
        return WhileStmt(condition=cond, body=body, else_body=else_body, line=t.line)

    def parse_return(self) -> ReturnStmt:
        t = self.expect(TT.KEYWORD, 'return')
        value = None
        if not self.check(TT.NEWLINE) and not self.check(TT.EOF) and not self.check(TT.SEMICOLON):
            value = self.parse_expr()
        self.match(TT.NEWLINE)
        return ReturnStmt(value=value, line=t.line)

    def parse_yield(self) -> YieldStmt:
        t = self.expect(TT.KEYWORD, 'yield')
        value = None
        if not self.check(TT.NEWLINE) and not self.check(TT.EOF):
            value = self.parse_expr()
        self.match(TT.NEWLINE)
        return YieldStmt(value=value, line=t.line)

    def parse_raise(self) -> RaiseStmt:
        t = self.expect(TT.KEYWORD, 'raise')
        value = None
        if not self.check(TT.NEWLINE) and not self.check(TT.EOF):
            value = self.parse_expr()
        self.match(TT.NEWLINE)
        return RaiseStmt(value=value, line=t.line)

    def parse_del(self) -> DelStmt:
        t = self.expect(TT.KEYWORD, 'del')
        target = self.parse_expr()
        self.match(TT.NEWLINE)
        return DelStmt(target=target, line=t.line)

    def parse_use(self) -> UseStmt:
        t = self.expect(TT.KEYWORD, 'use')
        modules = []
        while True:
            parts = [self.advance().value]
            while self.check(TT.DOT):
                self.advance()
                parts.append(self.advance().value)
            modules.append('.'.join(str(p) for p in parts))
            if not self.match(TT.COMMA):
                break
        self.match(TT.NEWLINE)
        return UseStmt(modules=modules, line=t.line)

    def parse_import(self) -> ImportStmt:
        t = self.expect(TT.KEYWORD, 'import')
        parts = [self.advance().value]
        while self.check(TT.DOT):
            self.advance()
            parts.append(self.advance().value)
        path = '.'.join(str(p) for p in parts)
        alias = None
        if self.check(TT.KEYWORD, 'as'):
            self.advance()
            alias = self.expect(TT.IDENT).value
        self.match(TT.NEWLINE)
        return ImportStmt(path=path, names=[], alias=alias, line=t.line)

    def parse_from_import(self) -> ImportStmt:
        t = self.expect(TT.KEYWORD, 'from')
        parts = [self.advance().value]
        while self.check(TT.DOT):
            self.advance()
            parts.append(self.advance().value)
        path = '.'.join(str(p) for p in parts)
        self.expect(TT.KEYWORD, 'import')
        names = []
        if self.check(TT.STAR):
            self.advance()
            names = ['*']
        else:
            names.append(self.advance().value)
            while self.match(TT.COMMA):
                names.append(self.advance().value)
        self.match(TT.NEWLINE)
        return ImportStmt(path=path, names=names, alias=None, line=t.line)

    def parse_global(self) -> GlobalStmt:
        t = self.expect(TT.KEYWORD, 'global')
        names = [self.expect(TT.IDENT).value]
        while self.match(TT.COMMA):
            names.append(self.expect(TT.IDENT).value)
        self.match(TT.NEWLINE)
        return GlobalStmt(names=names, line=t.line)

    def parse_on(self) -> OnStmt:
        t = self.expect(TT.KEYWORD, 'on')
        event = self.advance().value
        arg   = None
        if self.check(TT.LPAREN):
            self.advance()
            if not self.check(TT.RPAREN):
                arg = self.advance().value
            self.expect(TT.RPAREN)
        self.expect(TT.COLON)
        body = self.parse_block()
        return OnStmt(event=str(event), arg=arg, body=body, line=t.line)

    def parse_try(self) -> TryCatchStmt:
        t = self.expect(TT.KEYWORD, 'try')
        self.expect(TT.COLON)
        try_body = self.parse_block()
        catches  = []
        finally_body = []
        self.skip_newlines()
        while self.check(TT.KEYWORD, 'catch'):
            self.advance()
            exc_type  = None
            exc_alias = None
            if self.check(TT.LPAREN):
                self.advance()
                if not self.check(TT.RPAREN):
                    exc_type = self.advance().value
                    if self.check(TT.KEYWORD, 'as'):
                        self.advance()
                        exc_alias = self.expect(TT.IDENT).value
                self.expect(TT.RPAREN)
            elif self.check(TT.IDENT) or self.check(TT.TYPE):
                exc_type = self.advance().value
                if self.check(TT.KEYWORD, 'as'):
                    self.advance()
                    exc_alias = self.expect(TT.IDENT).value
            self.expect(TT.COLON)
            catch_body = self.parse_block()
            catches.append((exc_type, exc_alias, catch_body))
            self.skip_newlines()
        if self.check(TT.KEYWORD, 'finally'):
            self.advance()
            self.expect(TT.COLON)
            finally_body = self.parse_block()
        return TryCatchStmt(try_body=try_body, catches=catches,
                            finally_body=finally_body, line=t.line)

    # ── Expresiones ────────────────────────────────────────────────────────────

    def parse_expr(self) -> Node:
        return self.parse_ternary()

    def parse_ternary(self) -> Node:
        """valor if condicion else otro_valor"""
        node = self.parse_or()
        if self.check(TT.KEYWORD, 'if'):
            self.advance()
            cond = self.parse_or()
            self.expect(TT.KEYWORD, 'else')
            else_val = self.parse_ternary()
            return IfExpr(condition=cond, then_val=node, else_val=else_val, line=node.line)
        return node

    def parse_or(self) -> Node:
        left = self.parse_and()
        while self.check(TT.KEYWORD, 'or'):
            op = self.advance().value
            right = self.parse_and()
            left  = BinOp(left=left, op=op, right=right, line=left.line)
        return left

    def parse_and(self) -> Node:
        left = self.parse_not()
        while self.check(TT.KEYWORD, 'and'):
            op = self.advance().value
            right = self.parse_not()
            left  = BinOp(left=left, op=op, right=right, line=left.line)
        return left

    def parse_not(self) -> Node:
        if self.check(TT.KEYWORD, 'not'):
            op = self.advance().value
            right = self.parse_not()
            return UnaryOp(op=op, right=right, line=right.line)
        return self.parse_comparison()

    def parse_comparison(self) -> Node:
        left = self.parse_add()
        cmp_ops = {TT.EQEQ, TT.NEQ, TT.LT, TT.GT, TT.LTE, TT.GTE}
        while self.peek().type in cmp_ops:
            op = self.advance().value
            right = self.parse_add()
            left  = BinOp(left=left, op=op, right=right, line=left.line)
        # Operador 'in' y 'not in'
        if self.check(TT.KEYWORD, 'in'):
            op = self.advance().value
            right = self.parse_add()
            return BinOp(left=left, op='in', right=right, line=left.line)
        if self.check(TT.KEYWORD, 'not') and self.peek(1).value == 'in':
            self.advance(); self.advance()
            right = self.parse_add()
            return UnaryOp(op='not', right=BinOp(left=left, op='in', right=right, line=left.line), line=left.line)
        return left

    def parse_add(self) -> Node:
        left = self.parse_mul()
        while self.peek().type in (TT.PLUS, TT.MINUS):
            op = self.advance().value
            right = self.parse_mul()
            left  = BinOp(left=left, op=op, right=right, line=left.line)
        return left

    def parse_mul(self) -> Node:
        left = self.parse_unary()
        while self.peek().type in (TT.STAR, TT.SLASH, TT.PERCENT, TT.FLOORDIV, TT.POWER):
            op = self.advance().value
            right = self.parse_unary()
            left  = BinOp(left=left, op=op, right=right, line=left.line)
        return left

    def parse_unary(self) -> Node:
        if self.check(TT.MINUS):
            op = self.advance().value
            right = self.parse_call()
            return UnaryOp(op=op, right=right, line=right.line)
        if self.check(TT.KEYWORD, 'not'):
            op = self.advance().value
            right = self.parse_call()
            return UnaryOp(op=op, right=right, line=right.line)
        return self.parse_call()

    def parse_call(self) -> Node:
        node = self.parse_primary()
        while True:
            if self.check(TT.DOT):
                self.advance()
                attr = self.advance().value
                node = AttrAccess(obj=node, attr=str(attr), line=node.line)
            elif self.check(TT.LPAREN):
                self.advance(); self._open_bracket()
                args      = []
                kwargs    = {}
                star_args = None
                self.skip_newlines()
                while not self.check(TT.RPAREN) and not self.check(TT.EOF):
                    if self.check(TT.STAR):
                        self.advance()
                        star_args = self.parse_expr()
                    elif self.check(TT.IDENT) and self.peek(1).type == TT.EQ:
                        kname = self.advance().value
                        self.advance()
                        kwargs[kname] = self.parse_expr()
                    else:
                        args.append(self.parse_expr())
                    self.skip_newlines()
                    self.match(TT.COMMA)
                    self.skip_newlines()
                self._close_bracket(); self.expect(TT.RPAREN)
                node = CallExpr(callee=node, args=args, kwargs=kwargs,
                                star_args=star_args, line=node.line)
            elif self.check(TT.LBRACKET):
                self.advance()
                # Slice: obj[start:stop:step]
                if self.check(TT.COLON):
                    start = None
                    self.advance()
                    stop = None if self.check(TT.RBRACKET) or self.check(TT.COLON) else self.parse_expr()
                    step = None
                    if self.match(TT.COLON):
                        step = None if self.check(TT.RBRACKET) else self.parse_expr()
                    self.expect(TT.RBRACKET)
                    node = SliceExpr(obj=node, start=start, stop=stop, step=step, line=node.line)
                else:
                    idx = self.parse_expr()
                    if self.match(TT.COLON):
                        stop = None if self.check(TT.RBRACKET) or self.check(TT.COLON) else self.parse_expr()
                        step = None
                        if self.match(TT.COLON):
                            step = None if self.check(TT.RBRACKET) else self.parse_expr()
                        self.expect(TT.RBRACKET)
                        node = SliceExpr(obj=node, start=idx, stop=stop, step=step, line=node.line)
                    else:
                        self.expect(TT.RBRACKET)
                        node = IndexExpr(obj=node, index=idx, line=node.line)
            else:
                break
        return node

    def parse_primary(self) -> Node:
        t = self.peek()

        if t.type == TT.INT:
            self.advance(); return Literal(value=t.value, line=t.line)
        if t.type == TT.FLOAT:
            self.advance(); return Literal(value=t.value, line=t.line)
        if t.type == TT.BOOL:
            self.advance(); return Literal(value=t.value, line=t.line)
        if t.type == TT.NONE:
            self.advance(); return Literal(value=None, line=t.line)
        if t.type == TT.STRING:
            # String concatenación implícita "a" "b" → "ab"
            self.advance()
            val = t.value
            while self.check(TT.STRING):
                val += self.advance().value
            return Literal(value=val, line=t.line)
        if t.type == TT.FSTRING:
            self.advance(); return FString(template=t.value, line=t.line)

        # Lambda
        if t.type == TT.KEYWORD and t.value == 'lambda':
            self.advance()
            params = []
            while not self.check(TT.COLON) and not self.check(TT.EOF):
                params.append(self.expect(TT.IDENT).value)
                self.match(TT.COMMA)
            self.expect(TT.COLON)
            body = self.parse_expr()
            return LambdaExpr(params=params, body=body, line=t.line)

        if t.type in (TT.IDENT, TT.KEYWORD, TT.TYPE):
            self.advance(); return Ident(name=str(t.value), line=t.line)

        if t.type == TT.LPAREN:
            self.advance(); self._open_bracket()
            self.skip_newlines()
            if self.check(TT.RPAREN):
                self._close_bracket(); self.advance()
                return TupleLiteral(elements=[], line=t.line)
            expr = self.parse_expr()
            self.skip_newlines()
            if self.match(TT.COMMA):
                # Tupla
                elements = [expr]
                self.skip_newlines()
                while not self.check(TT.RPAREN) and not self.check(TT.EOF):
                    elements.append(self.parse_expr())
                    self.skip_newlines()
                    self.match(TT.COMMA)
                    self.skip_newlines()
                self._close_bracket(); self.expect(TT.RPAREN)
                return TupleLiteral(elements=elements, line=t.line)
            self._close_bracket(); self.expect(TT.RPAREN)
            return expr

        if t.type == TT.LBRACKET:
            self.advance(); self._open_bracket()
            self.skip_newlines()
            if self.check(TT.RBRACKET):
                self._close_bracket(); self.advance()
                return ListLiteral(elements=[], line=t.line)
            first = self.parse_expr()
            self.skip_newlines()
            # List comprehension [expr for x in iter if cond]
            if self.check(TT.KEYWORD, 'for'):
                self.advance()
                var = self.expect(TT.IDENT).value
                self.expect(TT.KEYWORD, 'in')
                # Usar parse_or() para evitar que el 'if' de la condición sea
                # consumido como ternario por parse_ternary()
                iterable = self.parse_or()
                self.skip_newlines()
                condition = None
                if self.check(TT.KEYWORD, 'if'):
                    self.advance()
                    condition = self.parse_or()
                self.skip_newlines()
                self._close_bracket(); self.expect(TT.RBRACKET)
                return ListComp(expr=first, var=var, iterable=iterable,
                                condition=condition, line=t.line)
            elements = [first]
            while self.match(TT.COMMA):
                self.skip_newlines()
                if self.check(TT.RBRACKET):
                    break
                elements.append(self.parse_expr())
                self.skip_newlines()
            self._close_bracket(); self.expect(TT.RBRACKET)
            return ListLiteral(elements=elements, line=t.line)

        if t.type == TT.LBRACE:
            self.advance(); self._open_bracket()
            self.skip_newlines()
            if self.check(TT.RBRACE):
                self._close_bracket(); self.advance()
                return MapLiteral(pairs=[], line=t.line)
            first_key = self.parse_expr()
            self.skip_newlines()
            if self.match(TT.COLON):
                # Dict
                self.skip_newlines()
                first_val = self.parse_expr()
                self.skip_newlines()
                pairs = [(first_key, first_val)]
                while self.match(TT.COMMA):
                    self.skip_newlines()
                    if self.check(TT.RBRACE): break
                    k = self.parse_expr()
                    self.skip_newlines()
                    self.expect(TT.COLON)
                    self.skip_newlines()
                    v = self.parse_expr()
                    self.skip_newlines()
                    pairs.append((k, v))
                self._close_bracket(); self.expect(TT.RBRACE)
                return MapLiteral(pairs=pairs, line=t.line)
            else:
                # Set
                elements = [first_key]
                while self.match(TT.COMMA):
                    self.skip_newlines()
                    if self.check(TT.RBRACE): break
                    elements.append(self.parse_expr())
                    self.skip_newlines()
                self._close_bracket(); self.expect(TT.RBRACE)
                return SetLiteral(elements=elements, line=t.line)

        if t.type == TT.ELLIPSIS:
            self.advance()
            return Literal(value=..., line=t.line)

        raise ParseError(f'Expresión inesperada', t)


def parse(source: str) -> Program:
    tokens = tokenize(source)
    return Parser(tokens).parse()
