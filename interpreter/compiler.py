"""
compiler.py — Transpilador DeepCore Lang → Python v2.0
Convierte AST de DC a código Python ejecutable.
DeepCore Systems · Guayaquil, Ecuador
"""
from __future__ import annotations
from .parser import (
    Program, LetStmt, FnDef, ClassDef, AppDef, ReturnStmt, YieldStmt,
    RaiseStmt, DelStmt, IfStmt, ForStmt, WhileStmt, TryCatchStmt,
    UseStmt, ImportStmt, GlobalStmt, OnStmt, ExprStmt,
    BinOp, UnaryOp, IfExpr, CallExpr, AttrAccess, Ident, Literal,
    FString, ListLiteral, TupleLiteral, SetLiteral, MapLiteral,
    Assign, AugAssign, IndexExpr, SliceExpr, LambdaExpr, ListComp,
    PassStmt, BreakStmt, ContinueStmt, Node, parse,
)

# Mapa de operadores DC → Python
_OP_MAP = {
    'and': 'and', 'or': 'or', 'not': 'not',
    '→': '->', 'mod': '%',
    '**': '**', '//': '//',
}

_RUNTIME = '''\
# ── Runtime mínimo de DeepCore Lang ─────────────────────────────────────
import sys, os, math, json, time, random

class _AI:
    def say(self, t, *a, **kw):
        msg = str(t).format(*a, **kw) if a or kw else str(t)
        print(f"\\033[36m🤖 Aria:\\033[0m {msg}")
    def ask(self, q):
        self.say(q)
        return input("\\033[33mTú:\\033[0m ")
    def chat(self, msg):
        self.say(f"(procesando) {msg}")
        return msg
    def complete(self, p, **kw): return p
    def explain(self, e): print(f"\\033[31mError explicado: {e}\\033[0m")
    def fix(self, *a): pass
    def optimize(self, fn): return fn
    def deploy(self): print("🚀 Deploy iniciado")
    def analizar(self, t): return f"Análisis: {t}"
    def traducir(self, t, idioma="inglés"): return t
    def resumir(self, t): return t[:100] + "..." if len(str(t)) > 100 else str(t)
    def clasificar(self, t, cats): return cats[0] if cats else ""
    def generar(self, prompt, **kw): return f"[generado: {prompt}]"
    def test(self, fn): return fn

ai = Aria = _AI()

class _UI:
    def titulo(self, t, nivel=1):
        sep = "═" * (len(str(t)) + 4)
        print(f"\\n{sep}\\n  {t}\\n{sep}")
    def separador(self, c="─", n=50): print(c * n)
    def say(self, t): print(t)
    def alerta(self, t): print(f"\\033[33m⚠ {t}\\033[0m")
    def confirmar(self, q): return input(f"{q} (s/n): ").lower() in ("s","si","sí","y","yes")
    def menu(self, ops, titulo="Menú"):
        self.titulo(titulo)
        for i, o in enumerate(ops, 1): print(f"  {i}. {o}")
        try: return int(input("Opción: "))
        except: return 1
    def tabla(self, datos, columnas=None):
        if not datos: print("(sin datos)"); return
        if columnas is None: columnas = list(datos[0].keys()) if isinstance(datos[0], dict) else []
        if columnas: print(" | ".join(str(c) for c in columnas))
        for fila in datos:
            if isinstance(fila, dict): print(" | ".join(str(fila.get(c,"")) for c in columnas))
            else: print(" | ".join(str(x) for x in fila))
    def formulario(self, campos):
        resultado = {}
        for c in campos: resultado[c] = input(f"{c}: ")
        return resultado
    def grafico(self, datos, tipo="barras", titulo=""):
        if titulo: print(f"\\n{titulo}")
        if isinstance(datos, dict):
            mx = max(datos.values()) if datos else 1
            for k, v in datos.items():
                barra = "█" * int(v / mx * 20)
                print(f"  {str(k):15} {barra} {v}")
    def progreso(self, valor, maximo=100, ancho=30):
        pct = valor / maximo
        done = int(pct * ancho)
        print(f"  [{'█'*done}{'░'*(ancho-done)}] {int(pct*100)}%")
    def input(self, prompt=""): return input(prompt)

UI = _UI()

class _Math:
    PI = math.pi; E = math.e; INF = math.inf; NAN = math.nan
    def raiz(self, x): return math.sqrt(x)
    def sqrt(self, x): return math.sqrt(x)
    def abs(self, x): return abs(x)
    def redondear(self, x, n=0): return round(x, n)
    def potencia(self, b, e): return b ** e
    def log(self, x, base=math.e): return math.log(x, base)
    def log10(self, x): return math.log10(x)
    def sin(self, x): return math.sin(x)
    def cos(self, x): return math.cos(x)
    def tan(self, x): return math.tan(x)
    def asin(self, x): return math.asin(x)
    def acos(self, x): return math.acos(x)
    def atan(self, x): return math.atan(x)
    def atan2(self, y, x): return math.atan2(y, x)
    def piso(self, x): return math.floor(x)
    def techo(self, x): return math.ceil(x)
    def floor(self, x): return math.floor(x)
    def ceil(self, x): return math.ceil(x)
    def factorial(self, n): return math.factorial(n)
    def mcd(self, a, b): return math.gcd(a, b)
    def mcm(self, a, b): return abs(a*b) // math.gcd(a, b)
    def aleatorio(self): return random.random()
    def random(self): return random.random()
    def entero_aleatorio(self, a, b): return random.randint(a, b)
    def randint(self, a, b): return random.randint(a, b)
    def max(self, *a): return max(*a) if len(a)>1 else max(a[0])
    def min(self, *a): return min(*a) if len(a)>1 else min(a[0])
    def suma(self, lst): return sum(lst)
    def promedio(self, lst): return sum(lst)/len(lst) if lst else 0
    def entero(self, x): return int(x)
    def decimal(self, x): return float(x)
    def es_par(self, n): return n % 2 == 0
    def es_impar(self, n): return n % 2 != 0
    def es_primo(self, n):
        if n < 2: return False
        for i in range(2, int(n**0.5)+1):
            if n % i == 0: return False
        return True
    def combinaciones(self, n, k): return math.comb(n, k)
    def permutaciones(self, n, k): return math.perm(n, k)
    def truncar(self, x, n=0):
        f = 10**n; return int(x*f)/f

Math = _Math()
PI = math.pi; E = math.e; INF = math.inf; NAN = math.nan

class _Archivo:
    def leer(self, ruta, encoding="utf-8"):
        with open(ruta, encoding=encoding) as f: return f.read()
    def escribir(self, ruta, contenido, encoding="utf-8"):
        with open(ruta, "w", encoding=encoding) as f: f.write(str(contenido))
    def agregar(self, ruta, contenido, encoding="utf-8"):
        with open(ruta, "a", encoding=encoding) as f: f.write(str(contenido))
    def lineas(self, ruta, encoding="utf-8"):
        with open(ruta, encoding=encoding) as f: return f.readlines()
    def existe(self, ruta): return os.path.exists(ruta)
    def eliminar(self, ruta):
        if os.path.exists(ruta): os.remove(ruta)
    def tamaño(self, ruta): return os.path.getsize(ruta)
    def listar(self, ruta="."): return os.listdir(ruta)
    def crear_carpeta(self, ruta): os.makedirs(ruta, exist_ok=True)

Archivo = _Archivo()

class _JSON:
    def parsear(self, texto): return json.loads(texto)
    def texto(self, obj, bonito=False):
        return json.dumps(obj, ensure_ascii=False, indent=2 if bonito else None)
    def leer_archivo(self, ruta):
        with open(ruta, encoding="utf-8") as f: return json.load(f)
    def escribir_archivo(self, ruta, obj, bonito=False):
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2 if bonito else None)

JSON = _JSON()

class _Tiempo:
    def ahora(self):
        import datetime; return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    def fecha(self):
        import datetime; return datetime.date.today().isoformat()
    def hora(self):
        import datetime; return datetime.datetime.now().strftime("%H:%M:%S")
    def timestamp(self): return time.time()
    def dormir(self, s): time.sleep(s)

Tiempo = _Tiempo()

class _Sistema:
    def variable(self, nombre, defecto=None): return os.environ.get(nombre, defecto)
    def ejecutar(self, cmd): return os.system(cmd)
    def directorio_actual(self): return os.getcwd()
    def salir(self, codigo=0): sys.exit(codigo)

Sistema = _Sistema()

# Funciones globales
def longitud(x): return len(x)
def rango(*a): return list(range(*a))
def imprimir(*a, **kw): print(*a, **kw)
def entrada(prompt=""): return input(prompt)
def entero(x): return int(x)
def decimal(x): return float(x)
def texto(x): return str(x)
def booleano(x): return bool(x)
def lista(*a): return list(a) if a else []
def ordenar(lst, key=None, reverso=False): return sorted(lst, key=key, reverse=reverso)
def redondear(x, n=0): return round(x, n)
def sumar(lst): return sum(lst)
def maximo(*a): return max(*a) if len(a)>1 else max(a[0])
def minimo(*a): return min(*a) if len(a)>1 else min(a[0])
def tipo(x): return type(x).__name__
def repr_dc(x): return repr(x)
True_ = True; False_ = False
Verdadero = True; Falso = False; Nulo = None

print = imprimir  # alias

# ─────────────────────────────────────────────────────────────────────────────
'''


class Compiler:
    def __init__(self):
        self._indent = 0
        self._lines: list[str] = []

    def _emit(self, line: str = ''):
        self._lines.append('    ' * self._indent + line)

    def _indent_in(self):  self._indent += 1
    def _indent_out(self): self._indent -= 1

    def compile(self, source: str) -> str:
        ast = parse(source)
        self._emit('# Compilado por DeepCore Lang v2.0 → Python')
        self._emit('# DeepCore Systems · Guayaquil, Ecuador')
        self._emit('from __future__ import annotations')
        self._emit('')
        # Inline the runtime
        for ln in _RUNTIME.strip().splitlines():
            self._lines.append(ln)
        self._emit('')

        for node in ast.body:
            self._compile_stmt(node)

        return '\n'.join(self._lines)

    # ── Statements ────────────────────────────────────────────────────────────

    def _compile_stmt(self, node: Node):
        t = type(node)

        if t == LetStmt:
            val = self._expr(node.value) if node.value is not None else 'None'
            self._emit(f'{node.name} = {val}')

        elif t == Assign:
            self._emit(f'{self._expr(node.target)} = {self._expr(node.value)}')

        elif t == AugAssign:
            op = node.op  # +=, -=, *=, /=, %=
            self._emit(f'{self._expr(node.target)} {op} {self._expr(node.value)}')

        elif t == DelStmt:
            self._emit(f'del {self._expr(node.target)}')

        elif t == GlobalStmt:
            self._emit(f'global {", ".join(node.names)}')

        elif t == FnDef:
            prefix = 'async ' if node.is_async else ''
            param_parts = []
            for name, _, default in node.params:
                if default is not None:
                    param_parts.append(f'{name}={self._expr(default)}')
                else:
                    param_parts.append(name)
            params = ', '.join(param_parts)
            for d in (node.decorators or []):
                self._emit(f'# @{d}')
            self._emit(f'{prefix}def {node.name}({params}):')
            self._indent_in()
            if not node.body:
                self._emit('pass')
            else:
                for s in node.body:
                    self._compile_stmt(s)
            self._indent_out()
            self._emit('')

        elif t == ClassDef:
            parents = ', '.join(node.parents) if node.parents else ''
            paren = f'({parents})' if parents else ''
            self._emit(f'class {node.name}{paren}:')
            self._indent_in()
            has_content = bool(node.attrs or node.methods)
            for attr, typ, default in node.attrs:
                val = self._expr(default) if default is not None else 'None'
                self._emit(f'{attr} = {val}  # {typ or "Any"}')
            for method in node.methods:
                self._compile_stmt(method)
            if not has_content:
                self._emit('pass')
            self._indent_out()
            self._emit('')

        elif t == AppDef:
            self._emit(f'# App: {node.name} — targets: {node.targets}')
            self._emit(f'def _run_{node.name}():')
            self._indent_in()
            _handlers: list[str] = []
            for s in node.body:
                if type(s) == OnStmt and s.event == 'start':
                    _handlers.append(f'_on_{node.name}_start()')
                self._compile_stmt(s)
            self._indent_out()
            self._emit(f'_run_{node.name}()')
            self._emit('')

        elif t == ReturnStmt:
            val = self._expr(node.value) if node.value else 'None'
            self._emit(f'return {val}')

        elif t == YieldStmt:
            val = self._expr(node.value) if node.value else ''
            self._emit(f'yield {val}')

        elif t == RaiseStmt:
            val = self._expr(node.value) if node.value else ''
            self._emit(f'raise Exception({val})' if val else 'raise')

        elif t == IfStmt:
            self._emit(f'if {self._expr(node.condition)}:')
            self._indent_in()
            for s in node.then_body or [PassStmt()]:
                self._compile_stmt(s)
            self._indent_out()
            for cond, body in node.elif_clauses:
                self._emit(f'elif {self._expr(cond)}:')
                self._indent_in()
                for s in body: self._compile_stmt(s)
                self._indent_out()
            if node.else_body:
                self._emit('else:')
                self._indent_in()
                for s in node.else_body: self._compile_stmt(s)
                self._indent_out()

        elif t == ForStmt:
            if isinstance(node.var, list):
                var_str = ', '.join(node.var)
            else:
                var_str = node.var
            self._emit(f'for {var_str} in {self._expr(node.iterable)}:')
            self._indent_in()
            for s in node.body or [PassStmt()]:
                self._compile_stmt(s)
            self._indent_out()
            if node.else_body:
                self._emit('else:')
                self._indent_in()
                for s in node.else_body: self._compile_stmt(s)
                self._indent_out()

        elif t == WhileStmt:
            self._emit(f'while {self._expr(node.condition)}:')
            self._indent_in()
            for s in node.body or [PassStmt()]:
                self._compile_stmt(s)
            self._indent_out()
            if node.else_body:
                self._emit('else:')
                self._indent_in()
                for s in node.else_body: self._compile_stmt(s)
                self._indent_out()

        elif t == TryCatchStmt:
            self._emit('try:')
            self._indent_in()
            for s in node.try_body or [PassStmt()]:
                self._compile_stmt(s)
            self._indent_out()
            if not node.catches:
                self._emit('except Exception:')
                self._indent_in()
                self._emit('pass')
                self._indent_out()
            for exc_type, alias, body in node.catches:
                if exc_type:
                    exc_py = f'Exception'  # map DC types to Python Exception
                    clause = f'except {exc_py}'
                    if alias:
                        clause += f' as {alias}'
                else:
                    clause = 'except Exception'
                    if alias:
                        clause += f' as {alias}'
                self._emit(f'{clause}:')
                self._indent_in()
                for s in body or [PassStmt()]:
                    self._compile_stmt(s)
                self._indent_out()
            if node.finally_body:
                self._emit('finally:')
                self._indent_in()
                for s in node.finally_body:
                    self._compile_stmt(s)
                self._indent_out()

        elif t == ImportStmt:
            path_py = node.path.replace('.', '/')
            if node.names:
                # from X import a, b
                mod = node.path.replace('/', '.')
                names = ', '.join(node.names)
                self._emit(f'# from {mod} import {names}')
                self._emit(f'import importlib as _il')
                self._emit(f'_mod_{node.path.replace(".", "_")} = _il.import_module("{mod}")')
                for n in node.names:
                    self._emit(f'{n} = getattr(_mod_{node.path.replace(".", "_")}, "{n}", None)')
            elif node.alias:
                self._emit(f'import {node.path} as {node.alias}')
            else:
                self._emit(f'import {node.path}')

        elif t == UseStmt:
            for mod in node.modules:
                self._emit(f'# use {mod}')

        elif t == OnStmt:
            arg_param = node.arg or ''
            self._emit(f'def _on_{node.event}({arg_param}):')
            self._indent_in()
            for s in node.body or [PassStmt()]:
                self._compile_stmt(s)
            self._indent_out()
            self._emit('')

        elif t == ExprStmt:
            self._emit(self._expr(node.expr))

        elif t == PassStmt:     self._emit('pass')
        elif t == BreakStmt:    self._emit('break')
        elif t == ContinueStmt: self._emit('continue')

    # ── Expressions ───────────────────────────────────────────────────────────

    def _expr(self, node: Node) -> str:
        if node is None:
            return 'None'
        t = type(node)

        if t == Literal:
            if isinstance(node.value, str):
                escaped = node.value.replace('\\', '\\\\').replace('"', '\\"')
                return f'"{escaped}"'
            if isinstance(node.value, bool):
                return 'True' if node.value else 'False'
            if node.value is None:
                return 'None'
            return repr(node.value)

        if t == FString:
            # Template uses {expr} — convert to Python f-string
            return f'f"{node.template}"'

        if t == Ident:
            # Map DC constants to Python
            name_map = {'True': 'True', 'False': 'False', 'None': 'None',
                        'Verdadero': 'True', 'Falso': 'False', 'Nulo': 'None',
                        'PI': 'math.pi', 'E': 'math.e', 'INF': 'math.inf', 'NAN': 'math.nan'}
            return name_map.get(node.name, node.name)

        if t == BinOp:
            l = self._expr(node.left)
            r = self._expr(node.right)
            op = _OP_MAP.get(node.op, node.op)
            return f'({l} {op} {r})'

        if t == UnaryOp:
            r = self._expr(node.right)
            op = 'not ' if node.op == 'not' else node.op
            return f'({op}{r})'

        if t == IfExpr:
            c = self._expr(node.condition)
            t_ = self._expr(node.then_val)
            e_ = self._expr(node.else_val)
            return f'({t_} if {c} else {e_})'

        if t == CallExpr:
            callee = self._expr(node.callee)
            args = [self._expr(a) for a in node.args]
            if node.star_args:
                args.append(f'*{self._expr(node.star_args)}')
            kwargs = [f'{k}={self._expr(v)}' for k, v in node.kwargs.items()]
            all_args = ', '.join(args + kwargs)
            return f'{callee}({all_args})'

        if t == AttrAccess:
            return f'{self._expr(node.obj)}.{node.attr}'

        if t == IndexExpr:
            return f'{self._expr(node.obj)}[{self._expr(node.index)}]'

        if t == SliceExpr:
            start = self._expr(node.start) if node.start else ''
            stop = self._expr(node.stop) if node.stop else ''
            step = self._expr(node.step) if node.step else ''
            if step:
                return f'{self._expr(node.obj)}[{start}:{stop}:{step}]'
            return f'{self._expr(node.obj)}[{start}:{stop}]'

        if t == ListLiteral:
            elems = ', '.join(self._expr(e) for e in node.elements)
            return f'[{elems}]'

        if t == TupleLiteral:
            elems = ', '.join(self._expr(e) for e in node.elements)
            if len(node.elements) == 1:
                return f'({elems},)'
            return f'({elems})'

        if t == SetLiteral:
            elems = ', '.join(self._expr(e) for e in node.elements)
            return '{' + elems + '}'

        if t == MapLiteral:
            pairs = ', '.join(f'{self._expr(k)}: {self._expr(v)}' for k, v in node.pairs)
            return '{' + pairs + '}'

        if t == Assign:
            return f'({self._expr(node.target)} := {self._expr(node.value)})'

        if t == AugAssign:
            # In expression context, treat as walrus-like — unusual but possible
            return f'{self._expr(node.target)}'

        if t == LambdaExpr:
            params = ', '.join(node.params)
            body = self._expr(node.body)
            return f'(lambda {params}: {body})'

        if t == ListComp:
            expr = self._expr(node.expr)
            if isinstance(node.var, list):
                var_str = ', '.join(node.var)
            else:
                var_str = node.var
            iter_ = self._expr(node.iterable)
            if node.condition:
                cond = f' if {self._expr(node.condition)}'
            else:
                cond = ''
            return f'[{expr} for {var_str} in {iter_}{cond}]'

        return 'None'


def compile_to_python(source: str) -> str:
    return Compiler().compile(source)


def compile_file(input_path: str, output_path: str | None = None) -> str:
    with open(input_path, 'r', encoding='utf-8') as f:
        source = f.read()
    python_code = compile_to_python(source)
    if output_path is None:
        output_path = input_path.replace('.dc', '.py')
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(python_code)
    return output_path
