"""
lexer.py — Tokenizador de DeepCore Lang v2.0
Convierte código fuente .dc en tokens para el parser.
"""
import re
from dataclasses import dataclass
from enum import Enum, auto


class TT(Enum):
    # Literales
    INT        = auto()
    FLOAT      = auto()
    STRING     = auto()
    BOOL       = auto()
    NONE       = auto()
    # Identificadores y keywords
    IDENT      = auto()
    KEYWORD    = auto()
    TYPE       = auto()
    # Operadores aritméticos
    PLUS       = auto()
    MINUS      = auto()
    STAR       = auto()
    SLASH      = auto()
    PERCENT    = auto()
    POWER      = auto()
    FLOORDIV   = auto()
    # Asignación compuesta
    PLUS_EQ    = auto()
    MINUS_EQ   = auto()
    STAR_EQ    = auto()
    SLASH_EQ   = auto()
    PERCENT_EQ = auto()
    # Comparación
    EQ         = auto()
    EQEQ       = auto()
    NEQ        = auto()
    LT         = auto()
    GT         = auto()
    LTE        = auto()
    GTE        = auto()
    # Lógicos
    AND        = auto()
    OR         = auto()
    NOT        = auto()
    # Puntuación
    ARROW      = auto()   # → o ->
    DOT        = auto()
    COMMA      = auto()
    COLON      = auto()
    SEMICOLON  = auto()
    LPAREN     = auto()
    RPAREN     = auto()
    LBRACKET   = auto()
    RBRACKET   = auto()
    LBRACE     = auto()
    RBRACE     = auto()
    AT         = auto()
    ELLIPSIS   = auto()   # ...
    # Estructura
    NEWLINE    = auto()
    INDENT     = auto()
    DEDENT     = auto()
    EOF        = auto()
    # Especiales
    COMMENT    = auto()
    FSTRING    = auto()


KEYWORDS = {
    'fn', 'app', 'let', 'const', 'use', 'on', 'if', 'else', 'elif',
    'for', 'while', 'class', 'return', 'in', 'and', 'or', 'not',
    'import', 'from', 'as', 'pass', 'break', 'continue',
    'True', 'False', 'None', 'start', 'error', 'voice',
    'try', 'catch', 'finally', 'raise', 'del', 'global',
    'async', 'await', 'yield', 'lambda',
}

TYPES = {
    'Text', 'Int', 'Float', 'Bool', 'List', 'Map', 'Void',
    'Funcion', 'Clase', 'Modulo', 'Archivo', 'Any',
}


@dataclass
class Token:
    type:  TT
    value: object
    line:  int
    col:   int

    def __repr__(self):
        return f'Token({self.type.name}, {self.value!r}, L{self.line})'


class LexerError(Exception):
    def __init__(self, msg, line, col):
        super().__init__(f'[Línea {line}, Col {col}] Error léxico: {msg}')
        self.line = line
        self.col  = col


class Lexer:
    def __init__(self, source: str):
        self.source  = source
        self.pos     = 0
        self.line    = 1
        self.col     = 1
        self.tokens: list[Token] = []
        self._indent_stack = [0]

    def error(self, msg):
        raise LexerError(msg, self.line, self.col)

    def peek(self, offset=0) -> str:
        p = self.pos + offset
        return self.source[p] if p < len(self.source) else ''

    def advance(self) -> str:
        ch = self.source[self.pos]
        self.pos += 1
        if ch == '\n':
            self.line += 1
            self.col   = 1
        else:
            self.col  += 1
        return ch

    def match(self, expected: str) -> bool:
        if self.pos < len(self.source) and self.source[self.pos] == expected:
            self.advance()
            return True
        return False

    def skip_whitespace_inline(self):
        while self.pos < len(self.source) and self.source[self.pos] in (' ', '\t'):
            self.advance()

    def make_token(self, tt: TT, value=None) -> Token:
        return Token(tt, value, self.line, self.col)

    def tokenize(self) -> list[Token]:
        while self.pos < len(self.source):
            self._scan_line()
        # Cerrar indentación pendiente
        while len(self._indent_stack) > 1:
            self._indent_stack.pop()
            self.tokens.append(Token(TT.DEDENT, None, self.line, self.col))
        self.tokens.append(Token(TT.EOF, None, self.line, self.col))
        return self.tokens

    def _scan_line(self):
        # Indentación al inicio de línea
        if self.col == 1:
            indent = 0
            while self.pos < len(self.source) and self.source[self.pos] in (' ', '\t'):
                indent += 1 if self.source[self.pos] == ' ' else 4
                self.advance()

            # Línea vacía o sólo comentario → ignorar indentación
            if self.pos < len(self.source) and self.source[self.pos] == '\n':
                self.advance()
                return
            if self.pos + 1 < len(self.source) and self.source[self.pos:self.pos+2] == '//':
                pass  # comentario — no procesar indent

            curr = self._indent_stack[-1]
            if indent > curr:
                self._indent_stack.append(indent)
                self.tokens.append(Token(TT.INDENT, indent, self.line, self.col))
            elif indent < curr:
                while self._indent_stack and self._indent_stack[-1] > indent:
                    self._indent_stack.pop()
                    self.tokens.append(Token(TT.DEDENT, indent, self.line, self.col))

        self._scan_token()

    def _scan_token(self):
        if self.pos >= len(self.source):
            return
        ch = self.source[self.pos]

        # Fin de línea
        if ch == '\n':
            self.advance()
            self.tokens.append(Token(TT.NEWLINE, '\n', self.line - 1, self.col))
            return

        # Espacios inline
        if ch in (' ', '\t'):
            self.skip_whitespace_inline()
            return

        # Comentarios // y #
        # '//' es comentario solo si NO sigue a un token de valor (IDENT, INT, FLOAT, ), ])
        # Si sigue a un valor, es operador de división entera (//)
        _value_types = {TT.IDENT, TT.INT, TT.FLOAT, TT.STRING, TT.BOOL,
                        TT.RPAREN, TT.RBRACKET, TT.RBRACE, TT.TYPE, TT.NONE}
        _last_is_value = bool(self.tokens and self.tokens[-1].type in _value_types)
        if ch == '/' and self.peek(1) == '/' and not _last_is_value:
            while self.pos < len(self.source) and self.source[self.pos] != '\n':
                self.advance()
            return
        if ch == '#':
            while self.pos < len(self.source) and self.source[self.pos] != '\n':
                self.advance()
            return

        # Comentarios multilínea /* ... */
        if ch == '/' and self.peek(1) == '*':
            self.advance(); self.advance()
            while self.pos < len(self.source):
                if self.source[self.pos] == '*' and self.peek(1) == '/':
                    self.advance(); self.advance()
                    break
                self.advance()
            return

        # Strings multilínea """ o '''
        if ch in ('"', "'") and self.peek(1) == ch and self.peek(2) == ch:
            self._scan_multiline_string(ch)
            return

        # Strings normales
        if ch in ('"', "'"):
            self._scan_string(ch)
            return

        # Números
        if ch.isdigit() or (ch == '.' and self.peek(1).isdigit()):
            self._scan_number()
            return

        # Identificadores / keywords
        if ch.isalpha() or ch == '_':
            self._scan_ident()
            return

        # Arrow unicode →
        if ch == '→':
            self.advance()
            self.tokens.append(Token(TT.ARROW, '→', self.line, self.col))
            return

        # Elipsis ...
        if ch == '.' and self.peek(1) == '.' and self.peek(2) == '.':
            self.advance(); self.advance(); self.advance()
            self.tokens.append(Token(TT.ELLIPSIS, '...', self.line, self.col))
            return

        self.advance()
        line, col = self.line, self.col

        # Operadores compuestos de 2 caracteres
        next_ch = self.source[self.pos] if self.pos < len(self.source) else ''

        two_char = {
            ('=', '='): (TT.EQEQ,   '=='),
            ('!', '='): (TT.NEQ,    '!='),
            ('<', '='): (TT.LTE,    '<='),
            ('>', '='): (TT.GTE,    '>='),
            ('-', '>'): (TT.ARROW,  '->'),
            ('*', '*'): (TT.POWER,  '**'),
            ('/', '/'): (TT.FLOORDIV, '//'),
            ('+', '='): (TT.PLUS_EQ, '+='),
            ('-', '='): (TT.MINUS_EQ, '-='),
            ('*', '='): (TT.STAR_EQ, '*='),
            ('/', '='): (TT.SLASH_EQ, '/='),
            ('%', '='): (TT.PERCENT_EQ, '%='),
        }

        if (ch, next_ch) in two_char:
            tt, val = two_char[(ch, next_ch)]
            self.advance()
            self.tokens.append(Token(tt, val, line, col))
            return

        # Un carácter
        one_char = {
            '+': TT.PLUS,   '-': TT.MINUS,  '*': TT.STAR,
            '/': TT.SLASH,  '%': TT.PERCENT, '=': TT.EQ,
            '<': TT.LT,     '>': TT.GT,
            '.': TT.DOT,    ',': TT.COMMA,   ':': TT.COLON,
            ';': TT.SEMICOLON,
            '(': TT.LPAREN, ')': TT.RPAREN,
            '[': TT.LBRACKET, ']': TT.RBRACKET,
            '{': TT.LBRACE,   '}': TT.RBRACE,
            '@': TT.AT,
        }
        if ch in one_char:
            self.tokens.append(Token(one_char[ch], ch, line, col))
        else:
            # Ignorar caracteres desconocidos silenciosamente (BOM, etc.)
            pass

    def _scan_multiline_string(self, quote: str):
        q3 = quote * 3
        # saltar las 3 comillas de apertura
        for _ in range(3):
            self.advance()
        start_line, start_col = self.line, self.col
        buf = []
        fstring = False
        while self.pos < len(self.source):
            if self.source[self.pos:self.pos+3] == q3:
                for _ in range(3):
                    self.advance()
                value = ''.join(buf)
                tt = TT.FSTRING if fstring else TT.STRING
                self.tokens.append(Token(tt, value, start_line, start_col))
                return
            ch = self.source[self.pos]
            if ch == '{':
                fstring = True
            if ch == '\\':
                self.advance()
                esc = {'n': '\n', 't': '\t', '\\': '\\', '"': '"', "'": "'", 'r': '\r'}
                buf.append(esc.get(self.source[self.pos], self.source[self.pos]))
                self.advance()
            else:
                buf.append(self.advance())
        self.error('String multilínea no cerrado')

    def _scan_string(self, quote: str):
        self.advance()  # skip opening quote
        start_line, start_col = self.line, self.col
        buf = []
        fstring = False
        while self.pos < len(self.source):
            ch = self.source[self.pos]
            if ch == quote:
                self.advance()
                value = ''.join(buf)
                tt = TT.FSTRING if fstring else TT.STRING
                self.tokens.append(Token(tt, value, start_line, start_col))
                return
            if ch == '\n':
                self.error('String no puede tener salto de línea (usa triple comillas)')
            if ch == '{':
                fstring = True
            if ch == '\\':
                self.advance()
                esc = {'n': '\n', 't': '\t', '\\': '\\', '"': '"',
                       "'": "'", 'r': '\r', '0': '\0'}
                if self.pos < len(self.source):
                    buf.append(esc.get(self.source[self.pos], self.source[self.pos]))
                    self.advance()
            else:
                buf.append(self.advance())
        self.error('String no cerrado')

    def _scan_number(self):
        start = self.pos
        start_line, start_col = self.line, self.col
        is_float = False

        # Hex 0x...
        if self.source[self.pos] == '0' and self.peek(1) in ('x', 'X'):
            self.advance(); self.advance()
            while self.pos < len(self.source) and self.source[self.pos] in '0123456789abcdefABCDEF_':
                self.advance()
            raw = self.source[start:self.pos].replace('_', '')
            self.tokens.append(Token(TT.INT, int(raw, 16), start_line, start_col))
            return

        # Binario 0b...
        if self.source[self.pos] == '0' and self.peek(1) in ('b', 'B'):
            self.advance(); self.advance()
            while self.pos < len(self.source) and self.source[self.pos] in '01_':
                self.advance()
            raw = self.source[start:self.pos].replace('_', '')
            self.tokens.append(Token(TT.INT, int(raw, 2), start_line, start_col))
            return

        # Decimal
        while self.pos < len(self.source) and (self.source[self.pos].isdigit() or self.source[self.pos] == '_'):
            self.advance()
        if (self.pos < len(self.source) and self.source[self.pos] == '.' and
                self.pos + 1 < len(self.source) and self.source[self.pos+1].isdigit()):
            is_float = True
            self.advance()
            while self.pos < len(self.source) and (self.source[self.pos].isdigit() or self.source[self.pos] == '_'):
                self.advance()
        # Notación científica
        if self.pos < len(self.source) and self.source[self.pos] in ('e', 'E'):
            is_float = True
            self.advance()
            if self.pos < len(self.source) and self.source[self.pos] in ('+', '-'):
                self.advance()
            while self.pos < len(self.source) and self.source[self.pos].isdigit():
                self.advance()
        raw = self.source[start:self.pos].replace('_', '')
        if is_float:
            self.tokens.append(Token(TT.FLOAT, float(raw), start_line, start_col))
        else:
            self.tokens.append(Token(TT.INT, int(raw), start_line, start_col))

    def _scan_ident(self):
        start = self.pos
        start_line, start_col = self.line, self.col
        while self.pos < len(self.source) and (self.source[self.pos].isalnum() or self.source[self.pos] == '_'):
            self.advance()
        word = self.source[start:self.pos]
        if word in ('True', 'False'):
            self.tokens.append(Token(TT.BOOL, word == 'True', start_line, start_col))
        elif word == 'None':
            self.tokens.append(Token(TT.NONE, None, start_line, start_col))
        elif word in KEYWORDS:
            self.tokens.append(Token(TT.KEYWORD, word, start_line, start_col))
        elif word in TYPES:
            self.tokens.append(Token(TT.TYPE, word, start_line, start_col))
        else:
            self.tokens.append(Token(TT.IDENT, word, start_line, start_col))


def tokenize(source: str) -> list[Token]:
    return Lexer(source).tokenize()
