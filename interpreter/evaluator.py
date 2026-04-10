"""
evaluator.py — Evaluador del AST de DeepCore Lang v2.0
Ejecuta el árbol sintáctico directamente (modo intérprete).
"""
from __future__ import annotations
import re
import os
import sys
import json
import math
import time
import datetime
import traceback
from typing import Any
from .parser import (
    Program, LetStmt, FnDef, ClassDef, AppDef, ReturnStmt, YieldStmt,
    RaiseStmt, DelStmt, IfStmt, ForStmt, WhileStmt, TryCatchStmt,
    UseStmt, ImportStmt, GlobalStmt, OnStmt, ExprStmt,
    BinOp, UnaryOp, IfExpr, CallExpr, AttrAccess, Ident, Literal,
    FString, ListLiteral, TupleLiteral, SetLiteral, MapLiteral,
    Assign, AugAssign, IndexExpr, SliceExpr, LambdaExpr, ListComp,
    PassStmt, BreakStmt, ContinueStmt, Node, parse,
)


# ── Señales de control de flujo ────────────────────────────────────────────────

class ReturnSignal(Exception):
    def __init__(self, value): self.value = value

class YieldSignal(Exception):
    def __init__(self, value): self.value = value

class BreakSignal(Exception): pass
class ContinueSignal(Exception): pass

class DCError(Exception):
    """Error lanzado desde código DC con 'raise'."""
    def __init__(self, value):
        self.value = value
        super().__init__(str(value))


# ── Tipos de DC ───────────────────────────────────────────────────────────────

class DCFunction:
    def __init__(self, name, params, body, env, decorators=None, is_async=False):
        self.name       = name
        self.params     = params       # list of (name, type, default)
        self.body       = body
        self.env        = env
        self.decorators = decorators or []
        self.is_async   = is_async
        self._evaluator = None   # set by Evaluator after creation

    def __repr__(self):
        return f'<fn {self.name}>'

    def __call__(self, *args, **kwargs):
        """Permite que funciones DC sean llamadas desde Python (e.g., sorted key=)."""
        if self._evaluator is None:
            raise RuntimeError(f'DCFunction {self.name} no tiene evaluador enlazado')
        return self._evaluator._call_function(self, list(args), kwargs)


class DCClass:
    def __init__(self, name, parents, attrs, methods, env, evaluator):
        self.name      = name
        self.parents   = parents
        self.attrs     = attrs
        self.methods   = methods
        self.env       = env
        self._eval     = evaluator

    def __call__(self, *args, **kwargs):
        inst = DCInstance(self)
        # Inicializar atributos de clase con defaults
        for aname, _, adefault in self.attrs:
            if adefault is not None:
                inst._attrs[aname] = self._eval.eval(adefault, self.env)
            else:
                inst._attrs[aname] = None
        # Heredar métodos de padres
        for parent_name in self.parents:
            try:
                parent_cls = self.env.get(parent_name)
                if isinstance(parent_cls, DCClass):
                    for mname, mfn in parent_cls.methods.items():
                        if mname not in self.methods:
                            self.methods[mname] = mfn
            except Exception:
                pass
        # Llamar __init__ si existe
        if '__init__' in self.methods:
            init_fn = self.methods['__init__']
            fn_env  = Environment(init_fn.env)
            fn_env.set('self', inst)
            for i, (pname, _, pdefault) in enumerate(init_fn.params):
                if pname == 'self': continue
                real_i = i - 1  # compensar 'self'
                if real_i < len(args):
                    fn_env.set(pname, args[real_i])
                elif pname in kwargs:
                    fn_env.set(pname, kwargs[pname])
                elif pdefault is not None:
                    fn_env.set(pname, self._eval.eval(pdefault, self.env))
                else:
                    fn_env.set(pname, None)
            try:
                self._eval.exec_block(init_fn.body, fn_env)
            except ReturnSignal:
                pass
        return inst

    def __repr__(self):
        return f'<clase {self.name}>'


class DCInstance:
    def __init__(self, cls: DCClass):
        self._class = cls
        self._attrs: dict = {}

    def __repr__(self):
        if '__repr__' in self._class.methods:
            try:
                fn = self._class.methods['__repr__']
                fn_env = Environment(fn.env)
                fn_env.set('self', self)
                result = [None]
                try:
                    self._class._eval.exec_block(fn.body, fn_env)
                except ReturnSignal as r:
                    result[0] = r.value
                return str(result[0]) if result[0] is not None else f'<{self._class.name}>'
            except Exception:
                pass
        return f'<{self._class.name}>'

    def __str__(self):
        return self.__repr__()


class DCModule:
    """Módulo importado de un archivo .dc"""
    def __init__(self, name: str, env: 'Environment'):
        self.name  = name
        self._env  = env

    def __repr__(self):
        return f'<módulo {self.name}>'


# ── Entorno de variables ───────────────────────────────────────────────────────

class Environment:
    def __init__(self, parent: 'Environment | None' = None):
        self._vars:  dict = {}
        self._const: set  = set()
        self.parent: 'Environment | None' = parent

    def get(self, name: str) -> Any:
        if name in self._vars:
            return self._vars[name]
        if self.parent:
            return self.parent.get(name)
        raise NameError(f"'{name}' no está definido")

    def set(self, name: str, value: Any, constant: bool = False):
        self._vars[name] = value
        if constant:
            self._const.add(name)

    def assign(self, name: str, value: Any):
        if name in self._vars:
            if name in self._const:
                raise RuntimeError(f"No se puede reasignar la constante '{name}'")
            self._vars[name] = value
        elif self.parent:
            self.parent.assign(name, value)
        else:
            self._vars[name] = value

    def set_global(self, name: str, value: Any):
        """Asigna en el scope raíz."""
        env = self
        while env.parent:
            env = env.parent
        env._vars[name] = value

    def get_root(self) -> 'Environment':
        env = self
        while env.parent:
            env = env.parent
        return env


# ── Error de evaluación ───────────────────────────────────────────────────────

class EvalError(Exception):
    def __init__(self, msg, line=0):
        super().__init__(f'[Línea {line}] {msg}')
        self.line = line
        self.original = msg


# ── Evaluador principal ───────────────────────────────────────────────────────

class Evaluator:
    def __init__(self, voice_engine=None, aria_engine=None, root_dir: str = '.'):
        self.voice = voice_engine
        self.aria  = aria_engine
        self.root_dir = root_dir
        self.env   = Environment()
        self._on_handlers: dict[str, list] = {}
        self._module_cache: dict[str, DCModule] = {}
        self._setup_builtins()

    def _setup_builtins(self):
        e = self.env

        # I/O básico
        e.set('imprimir', lambda *a, sep=' ', fin='\n': print(*['' if x is None else x for x in a], sep=sep, end=fin))
        e.set('print',    lambda *a, sep=' ', fin='\n': print(*['' if x is None else x for x in a], sep=sep, end=fin))
        e.set('entrada',  lambda p='': input(p))
        e.set('input',    lambda p='': input(p))

        # Conversiones
        e.set('texto',  lambda x='': '' if x is None else str(x))
        e.set('entero', lambda x: int(float(x) if isinstance(x, str) else x))
        e.set('decimal',lambda x: float(x))
        e.set('booleano',lambda x: bool(x))
        e.set('lista',  lambda x=None: list(x) if x is not None else [])
        e.set('mapa',   lambda: {})
        e.set('conjunto',lambda x=None: set(x) if x is not None else set())
        e.set('str',    lambda x='': '' if x is None else str(x))
        e.set('int',    lambda x=0: int(float(x) if isinstance(x, str) else x))
        e.set('float',  lambda x=0.0: float(x))
        e.set('bool',   lambda x=False: bool(x))
        e.set('list',   lambda x=None: list(x) if x is not None else [])
        e.set('dict',   lambda **kw: dict(**kw))
        e.set('set',    lambda x=None: set(x) if x is not None else set())
        e.set('tuple',  lambda x=None: tuple(x) if x is not None else ())

        # Funciones de colección
        e.set('longitud', lambda x: len(x))
        e.set('len',      lambda x: len(x))
        e.set('rango',    lambda *a: list(range(*[int(x) for x in a])))
        e.set('range',    lambda *a: list(range(*[int(x) for x in a])))
        e.set('enumerar', lambda x, start=0: list(enumerate(x, start)))
        e.set('enumerate',lambda x, start=0: list(enumerate(x, start)))
        e.set('zip',      lambda *a: list(zip(*a)))
        e.set('invertir', lambda x: list(reversed(x)))
        e.set('reversed', lambda x: list(reversed(x)))
        e.set('ordenar',  lambda x, key=None, reverso=False: sorted(x, key=key, reverse=reverso))
        e.set('sorted',   lambda x, key=None, reverse=False: sorted(x, key=key, reverse=reverse))
        e.set('mapear',   lambda f, x: list(map(f, x)))
        e.set('map',      lambda f, x: list(map(f, x)))
        e.set('filtrar',  lambda f, x: list(filter(f, x)))
        e.set('filter',   lambda f, x: list(filter(f, x)))
        e.set('reducir',  self._builtin_reduce)
        e.set('todos',    lambda x: all(x))
        e.set('alguno',   lambda x: any(x))
        e.set('all',      lambda x: all(x))
        e.set('any',      lambda x: any(x))
        e.set('sumar',    lambda x: sum(x))
        e.set('sum',      lambda x: sum(x))

        # Matemáticas
        e.set('absoluto', lambda x: abs(x))
        e.set('abs',      lambda x: abs(x))
        e.set('maximo',   lambda *a: max(*a) if len(a) > 1 else max(a[0]))
        e.set('minimo',   lambda *a: min(*a) if len(a) > 1 else min(a[0]))
        e.set('max',      lambda *a: max(*a) if len(a) > 1 else max(a[0]))
        e.set('min',      lambda *a: min(*a) if len(a) > 1 else min(a[0]))
        e.set('redondear',lambda x, n=0: round(x, n))
        e.set('round',    lambda x, n=0: round(x, n))
        e.set('piso',     lambda x: math.floor(x))
        e.set('techo',    lambda x: math.ceil(x))
        e.set('floor',    lambda x: math.floor(x))
        e.set('ceil',     lambda x: math.ceil(x))
        e.set('potencia', lambda x, y: x ** y)
        e.set('pow',      lambda x, y: x ** y)
        e.set('raiz',     lambda x: math.sqrt(x))
        e.set('sqrt',     lambda x: math.sqrt(x))

        # String
        e.set('unir',     lambda sep, lst: sep.join(str(x) for x in lst))
        e.set('join',     lambda sep, lst: sep.join(str(x) for x in lst))
        e.set('formatear',lambda tmpl, *a, **kw: tmpl.format(*a, **kw))
        e.set('format',   lambda tmpl, *a, **kw: tmpl.format(*a, **kw))
        e.set('repr',     lambda x: repr(x))

        # Sistema
        e.set('tipo',     lambda x: type(x).__name__)
        e.set('type',     lambda x: type(x).__name__)
        e.set('es_instancia', lambda x, t: isinstance(x, t) if not isinstance(t, str) else type(x).__name__ == t)
        e.set('isinstance', lambda x, t: isinstance(x, t) if not isinstance(t, str) else type(x).__name__ == t)
        e.set('salir',    lambda code=0: sys.exit(code))
        e.set('exit',     lambda code=0: sys.exit(code))
        e.set('id',       lambda x: id(x))
        e.set('hash',     lambda x: hash(x) if not isinstance(x, (list, dict)) else id(x))
        e.set('callable', lambda x: callable(x))
        e.set('dir',      lambda x=None: dir(x) if x is not None else [])

        # Constantes
        e.set('True',     True)
        e.set('False',    False)
        e.set('None',     None)
        e.set('Verdadero', True)
        e.set('Falso',    False)
        e.set('Nulo',     None)
        e.set('PI',       math.pi)
        e.set('E',        math.e)
        e.set('INF',      math.inf)
        e.set('NAN',      math.nan)

        # Módulos de stdlib
        e.set('Math',     _MathModule())
        e.set('Texto',    _TextModule())
        e.set('Archivo',  _ArchivoModule(self.root_dir))
        e.set('JSON',     _JSONModule())
        e.set('Tiempo',   _TiempoModule())
        e.set('Sistema',  _SistemaModule())
        e.set('Http',     _HttpModule())
        e.set('UI',       _UIObject())
        e.set('DB',       _DBObject())
        e.set('Web',      _WebObject())

        # Objetos AI y Voice
        ai = _AIObject(self.aria, self.voice)
        e.set('ai',    ai)
        e.set('Aria',  ai)
        e.set('voice', _VoiceObject(self.voice))

        # Tipos de excepción
        for exc_name in ['Error', 'ErrorTipo', 'ErrorValor', 'ErrorIndice',
                         'ErrorNombre', 'ErrorIO', 'ErrorRed']:
            e.set(exc_name, type(exc_name, (Exception,), {}))

    def _builtin_reduce(self, fn, lst, initial=None):
        it = iter(lst)
        if initial is None:
            acc = next(it)
        else:
            acc = initial
        for item in it:
            acc = self._call(fn, [acc, item], {})
        return acc

    # ── Ejecución ─────────────────────────────────────────────────────────────

    def run(self, program: Program) -> Any:
        return self.exec_block(program.body, self.env)

    def exec_block(self, stmts: list[Node], env: Environment) -> Any:
        result = None
        for stmt in stmts:
            result = self.exec(stmt, env)
        return result

    def exec(self, node: Node, env: Environment) -> Any:
        try:
            return self._exec(node, env)
        except (ReturnSignal, BreakSignal, ContinueSignal, YieldSignal, DCError, SystemExit):
            raise
        except EvalError:
            raise
        except Exception as e:
            line = getattr(node, 'line', 0)
            raise EvalError(str(e), line) from e

    def _exec(self, node: Node, env: Environment) -> Any:
        t = type(node)

        if t == Program:
            return self.exec_block(node.body, env)

        if t == LetStmt:
            val = self.eval(node.value, env) if node.value is not None else None
            env.set(node.name, val, constant=node.constant)
            return val

        if t == AugAssign:
            current = self._resolve_target(node.target, env)
            new_val = self.eval(node.value, env)
            op = node.op
            if   op == '+=': result = current + new_val
            elif op == '-=': result = current - new_val
            elif op == '*=': result = current * new_val
            elif op == '/=': result = current / new_val
            elif op == '%=': result = current % new_val
            else: result = current
            self._assign_target(node.target, result, env)
            return result

        if t == Assign:
            val = self.eval(node.value, env)
            self._assign_target(node.target, val, env)
            return val

        if t == DelStmt:
            target = node.target
            if isinstance(target, Ident):
                env._vars.pop(target.name, None)
            elif isinstance(target, IndexExpr):
                obj = self.eval(target.obj, env)
                idx = self.eval(target.index, env)
                del obj[idx]
            elif isinstance(target, AttrAccess):
                obj = self.eval(target.obj, env)
                if isinstance(obj, DCInstance):
                    obj._attrs.pop(target.attr, None)
            return None

        if t == GlobalStmt:
            # Marca nombres como globales — en nuestro evaluador,
            # simplemente hacemos que assign use el scope raíz
            for name in node.names:
                try:
                    val = env.get_root().get(name)
                except NameError:
                    val = None
                env.set(name, val)
            return None

        if t == FnDef:
            fn = self._make_fn(node.name, node.params, node.body, env,
                               node.decorators, node.is_async)
            env.set(node.name, fn)
            for dec in node.decorators:
                if dec.startswith('voice:'):
                    phrase = dec[6:]
                    self._on_handlers.setdefault('voice', []).append((phrase, fn))
            return fn

        if t == ClassDef:
            methods = {}
            for m in node.methods:
                methods[m.name] = self._make_fn(m.name, m.params, m.body, env,
                                                m.decorators, m.is_async)
            cls = DCClass(node.name, node.parents, node.attrs, methods, env, self)
            env.set(node.name, cls)
            return cls

        if t == AppDef:
            app_env = Environment(env)
            app_env.set('__app_name__', node.name)
            app_env.set('__targets__',  node.targets)
            # Registrar funciones y handlers del app
            self.exec_block(node.body, app_env)
            # Disparar on start
            for _, handler_fn in self._on_handlers.get('start', []):
                fn_env = Environment(handler_fn.env)
                try:
                    self.exec_block(handler_fn.body, fn_env)
                except ReturnSignal:
                    pass
                except EvalError as e:
                    for _, err_fn in self._on_handlers.get('error', []):
                        err_env = Environment(err_fn.env)
                        err_env.set('error', str(e))
                        try:
                            self.exec_block(err_fn.body, err_env)
                        except (ReturnSignal, EvalError):
                            pass
                    raise
            return None

        if t == ReturnStmt:
            val = self.eval(node.value, env) if node.value else None
            raise ReturnSignal(val)

        if t == YieldStmt:
            val = self.eval(node.value, env) if node.value else None
            raise YieldSignal(val)

        if t == RaiseStmt:
            val = self.eval(node.value, env) if node.value else None
            if isinstance(val, Exception):
                raise val
            raise DCError(val)

        if t == IfStmt:
            if self.eval(node.condition, env):
                return self.exec_block(node.then_body, Environment(env))
            for cond, body in node.elif_clauses:
                if self.eval(cond, env):
                    return self.exec_block(body, Environment(env))
            if node.else_body:
                return self.exec_block(node.else_body, Environment(env))
            return None

        if t == ForStmt:
            iterable = self.eval(node.iterable, env)
            loop_env = Environment(env)
            ran = False
            for item in iterable:
                ran = True
                if isinstance(node.var, list):
                    # Unpacking: for x, y in items
                    try:
                        vals = list(item)
                        for vname, vval in zip(node.var, vals):
                            loop_env.set(vname, vval)
                    except Exception:
                        loop_env.set(node.var[0], item)
                else:
                    loop_env.set(node.var, item)
                try:
                    self.exec_block(node.body, loop_env)
                except BreakSignal:
                    ran = True
                    break
                except ContinueSignal:
                    continue
            if not ran and node.else_body:
                self.exec_block(node.else_body, Environment(env))
            return None

        if t == WhileStmt:
            loop_env = Environment(env)
            ran = False
            while self.eval(node.condition, env):
                ran = True
                try:
                    self.exec_block(node.body, loop_env)
                except BreakSignal:
                    ran = True
                    break
                except ContinueSignal:
                    continue
            if not ran and node.else_body:
                self.exec_block(node.else_body, Environment(env))
            return None

        if t == TryCatchStmt:
            try:
                result = self.exec_block(node.try_body, Environment(env))
            except (EvalError, DCError, Exception) as exc:
                # Ver si algún catch captura este error
                caught = False
                for exc_type, exc_alias, catch_body in node.catches:
                    # Matching de tipo
                    if exc_type is None:
                        # catch genérico
                        catch_env = Environment(env)
                        if exc_alias:
                            err_val = exc.value if isinstance(exc, DCError) else str(exc)
                            catch_env.set(exc_alias, err_val)
                        result = self.exec_block(catch_body, catch_env)
                        caught = True
                        break
                    else:
                        type_name = exc_type.lower()
                        exc_msg = exc.value if isinstance(exc, DCError) else str(exc)
                        exc_class = type(exc).__name__.lower()
                        if (type_name in exc_class or
                                type_name in str(exc_msg).lower() or
                                type_name == 'error'):
                            catch_env = Environment(env)
                            if exc_alias:
                                catch_env.set(exc_alias, exc_msg)
                            result = self.exec_block(catch_body, catch_env)
                            caught = True
                            break
                if not caught:
                    if node.finally_body:
                        self.exec_block(node.finally_body, Environment(env))
                    raise
            finally:
                if node.finally_body:
                    self.exec_block(node.finally_body, Environment(env))
            return result if 'result' in dir() else None

        if t == UseStmt:
            return None  # módulos ya en el entorno

        if t == ImportStmt:
            return self._import(node, env)

        if t == OnStmt:
            handler_fn = self._make_fn(f'on_{node.event}', [], node.body, env)
            self._on_handlers.setdefault(node.event, []).append((node.arg, handler_fn))
            return None

        if t == ExprStmt:
            return self.eval(node.expr, env)

        if t == PassStmt:    return None
        if t == BreakStmt:   raise BreakSignal()
        if t == ContinueStmt: raise ContinueSignal()

        return None

    # ── Importación ───────────────────────────────────────────────────────────

    def _import(self, node: ImportStmt, env: Environment) -> Any:
        path = node.path  # e.g. "mimodulo" o "subcarpeta.mod"
        file_path = os.path.join(self.root_dir, path.replace('.', os.sep) + '.dc')

        # Módulo ya cacheado
        if path in self._module_cache:
            mod = self._module_cache[path]
        else:
            if not os.path.exists(file_path):
                # Buscar en stdlib
                stdlib_path = os.path.join(os.path.dirname(__file__), '..', 'stdlib',
                                           path.replace('.', os.sep) + '.dc')
                if os.path.exists(stdlib_path):
                    file_path = stdlib_path
                else:
                    raise EvalError(f"Módulo '{path}' no encontrado", node.line)

            with open(file_path, 'r', encoding='utf-8') as f:
                source = f.read()

            mod_env  = Environment(self.env.get_root())
            mod_eval = Evaluator(self.voice, self.aria, os.path.dirname(file_path))
            mod_eval.env   = mod_env
            mod_eval._module_cache = self._module_cache
            ast = parse(source)
            mod_eval.run(ast)
            mod = DCModule(path, mod_env)
            self._module_cache[path] = mod

        if not node.names:
            # import X o import X as Y
            alias = node.alias or path.split('.')[-1]
            env.set(alias, mod)
        elif node.names == ['*']:
            # from X import *
            for k, v in mod._env._vars.items():
                if not k.startswith('_'):
                    env.set(k, v)
        else:
            # from X import a, b
            for name in node.names:
                try:
                    env.set(name, mod._env.get(name))
                except NameError:
                    raise EvalError(f"'{name}' no encontrado en módulo '{path}'", node.line)
        return mod

    # ── Evaluación de expresiones ─────────────────────────────────────────────

    def eval(self, node: Node, env: Environment) -> Any:
        if node is None:
            return None
        try:
            return self._eval(node, env)
        except (ReturnSignal, BreakSignal, ContinueSignal, YieldSignal, DCError, SystemExit):
            raise
        except EvalError:
            raise
        except Exception as e:
            line = getattr(node, 'line', 0)
            raise EvalError(str(e), line) from e

    def _eval(self, node: Node, env: Environment) -> Any:
        t = type(node)

        if t == Literal:
            return node.value

        if t == FString:
            return self._interpolate(node.template, env)

        if t == Ident:
            try:
                return env.get(node.name)
            except NameError:
                raise EvalError(f"'{node.name}' no está definido", node.line)

        if t == IfExpr:
            if self.eval(node.condition, env):
                return self.eval(node.then_val, env)
            return self.eval(node.else_val, env)

        if t == BinOp:
            # Lazy evaluation para and/or
            if node.op == 'and':
                left = self.eval(node.left, env)
                return left and self.eval(node.right, env)
            if node.op == 'or':
                left = self.eval(node.left, env)
                return left or self.eval(node.right, env)
            left  = self.eval(node.left, env)
            right = self.eval(node.right, env)
            return self._binop(node.op, left, right, node.line)

        if t == UnaryOp:
            right = self.eval(node.right, env)
            if node.op == '-':   return -right
            if node.op == 'not': return not right
            if node.op == '+':   return +right

        if t == CallExpr:
            callee = self.eval(node.callee, env)
            args   = [self.eval(a, env) for a in node.args]
            if node.star_args:
                args.extend(self.eval(node.star_args, env))
            kwargs = {k: self.eval(v, env) for k, v in node.kwargs.items()}
            return self._call(callee, args, kwargs, node.line)

        if t == AttrAccess:
            obj = self.eval(node.obj, env)
            return self._getattr(obj, node.attr, node.line)

        if t == IndexExpr:
            obj = self.eval(node.obj, env)
            idx = self.eval(node.index, env)
            try:
                return obj[idx]
            except (KeyError, IndexError) as e:
                raise EvalError(str(e), node.line)

        if t == SliceExpr:
            obj   = self.eval(node.obj, env)
            start = self.eval(node.start, env) if node.start else None
            stop  = self.eval(node.stop,  env) if node.stop  else None
            step  = self.eval(node.step,  env) if node.step  else None
            return obj[start:stop:step]

        if t == LambdaExpr:
            params = [(p, None, None) for p in node.params]
            return self._make_fn('<lambda>', params, [ExprStmt(expr=node.body, line=node.line)], env)

        if t == ListComp:
            result  = []
            iterable = self.eval(node.iterable, env)
            for item in iterable:
                comp_env = Environment(env)
                comp_env.set(node.var, item)
                if node.condition is None or self.eval(node.condition, comp_env):
                    result.append(self.eval(node.expr, comp_env))
            return result

        if t == ListLiteral:
            return [self.eval(e, env) for e in node.elements]

        if t == TupleLiteral:
            return tuple(self.eval(e, env) for e in node.elements)

        if t == SetLiteral:
            return {self.eval(e, env) for e in node.elements}

        if t == MapLiteral:
            return {self.eval(k, env): self.eval(v, env) for k, v in node.pairs}

        if t in (Assign, AugAssign):
            return self._exec(node, env)

        return None

    def _binop(self, op: str, left, right, line=0) -> Any:
        try:
            ops = {
                '+':   lambda a, b: a + b,
                '-':   lambda a, b: a - b,
                '*':   lambda a, b: a * b,
                '/':   lambda a, b: a / b,
                '%':   lambda a, b: a % b,
                '**':  lambda a, b: a ** b,
                '//':  lambda a, b: a // b,
                '==':  lambda a, b: a == b,
                '!=':  lambda a, b: a != b,
                '<':   lambda a, b: a < b,
                '>':   lambda a, b: a > b,
                '<=':  lambda a, b: a <= b,
                '>=':  lambda a, b: a >= b,
                'in':  lambda a, b: a in b,
            }
            if op in ops:
                return ops[op](left, right)
            raise EvalError(f"Operador desconocido: '{op}'", line)
        except ZeroDivisionError:
            raise EvalError("División por cero", line)
        except TypeError as e:
            raise EvalError(f"Tipos incompatibles para '{op}': {type(left).__name__} y {type(right).__name__}", line)

    def _interpolate(self, template: str, env: Environment) -> str:
        """Interpola {expr} y {expr:fmt} dentro de f-strings."""
        result = []
        i = 0
        while i < len(template):
            if template[i] == '{' and i + 1 < len(template) and template[i+1] != '{':
                # Buscar cierre balanceado
                depth = 0
                j = i + 1
                while j < len(template):
                    if template[j] in ('{', '[', '('):   depth += 1
                    elif template[j] in ('}', ']', ')'):
                        if depth == 0: break
                        depth -= 1
                    j += 1
                inner = template[i+1:j]
                val = self._eval_interpolation(inner, env)
                result.append(val)
                i = j + 1
            elif template[i] == '{' and i + 1 < len(template) and template[i+1] == '{':
                result.append('{')
                i += 2
            elif template[i] == '}' and i + 1 < len(template) and template[i+1] == '}':
                result.append('}')
                i += 2
            else:
                result.append(template[i])
                i += 1
        return ''.join(result)

    def _eval_interpolation(self, inner: str, env: Environment) -> str:
        """Evalúa una expresión de interpolación, extrayendo formato si existe."""
        import re as _re
        # Separar formato: buscar ':fmt' al final fuera de brackets
        expr_src = inner
        fmt_spec = None
        depth = 0
        for k, ch in enumerate(inner):
            if ch in ('{', '[', '('): depth += 1
            elif ch in ('}', ']', ')'): depth -= 1
            elif ch == ':' and depth == 0:
                fmt_candidate = inner[k+1:]
                # Si el formato parece un formato Python (no un dict)
                if _re.match(r'^[<>^]?[0-9]*\.?[0-9]*[sdfg%]?$', fmt_candidate):
                    expr_src = inner[:k]
                    fmt_spec = fmt_candidate
                break
        try:
            mini_ast = parse(expr_src)
            if mini_ast and mini_ast.body:
                from .parser import ExprStmt as ES
                node_expr = mini_ast.body[0]
                if isinstance(node_expr, ES):
                    node_expr = node_expr.expr
                val = self.eval(node_expr, env)
                if val is None: val = ''
                if fmt_spec:
                    try:
                        return format(val, fmt_spec)
                    except Exception:
                        return str(val)
                return str(val)
            return f'{{{inner}}}'
        except Exception:
            try:
                val = env.get(expr_src.strip())
                if fmt_spec:
                    try: return format(val, fmt_spec)
                    except: return str(val)
                return '' if val is None else str(val)
            except Exception:
                return f'{{{inner}}}'

    def _resolve_target(self, target, env) -> Any:
        """Obtiene el valor actual del target para operaciones de augmented assign."""
        if isinstance(target, Ident):
            return env.get(target.name)
        if isinstance(target, IndexExpr):
            obj = self.eval(target.obj, env)
            idx = self.eval(target.index, env)
            return obj[idx]
        if isinstance(target, AttrAccess):
            obj = self.eval(target.obj, env)
            return self._getattr(obj, target.attr)
        return None

    def _assign_target(self, target, value, env):
        if isinstance(target, Ident):
            env.assign(target.name, value)
        elif isinstance(target, AttrAccess):
            obj = self.eval(target.obj, env)
            if isinstance(obj, DCInstance):
                obj._attrs[target.attr] = value
            elif isinstance(obj, DCModule):
                obj._env.set(target.attr, value)
            else:
                setattr(obj, target.attr, value)
        elif isinstance(target, IndexExpr):
            obj = self.eval(target.obj, env)
            idx = self.eval(target.index, env)
            obj[idx] = value
        elif isinstance(target, TupleLiteral):
            # Unpacking: a, b = 1, 2
            vals = list(value) if not isinstance(value, tuple) else value
            for sub_target, val in zip(target.elements, vals):
                self._assign_target(sub_target, val, env)

    # ── Llamadas ──────────────────────────────────────────────────────────────

    def _call_function(self, fn: DCFunction, args, kwargs):
        """Punto de entrada para llamar DCFunction desde Python (e.g., sorted key=)."""
        return self._call(fn, args, kwargs)

    def _make_fn(self, name, params, body, env, decorators=None, is_async=False) -> DCFunction:
        """Crea un DCFunction y enlaza el evaluador para que sea callable desde Python."""
        fn = DCFunction(name, params, body, env, decorators, is_async)
        fn._evaluator = self
        return fn

    def _call(self, callee, args, kwargs, line=0):
        if isinstance(callee, DCFunction):
            fn_env = Environment(callee.env)
            for i, (pname, _, pdefault) in enumerate(callee.params):
                if i < len(args):
                    fn_env.set(pname, args[i])
                elif pname in kwargs:
                    fn_env.set(pname, kwargs[pname])
                elif pdefault is not None:
                    fn_env.set(pname, self.eval(pdefault, callee.env))
                else:
                    fn_env.set(pname, None)
            try:
                last = self.exec_block(callee.body, fn_env)
            except ReturnSignal as r:
                return r.value
            # Para lambdas (cuerpo = ExprStmt), devolver el resultado de la expresión
            return last if callee.name == '<lambda>' else None

        if isinstance(callee, DCClass):
            return callee(*args, **kwargs)

        if isinstance(callee, type) and issubclass(callee, Exception):
            msg = args[0] if args else ''
            raise callee(msg)

        if callable(callee):
            try:
                # Separar kwargs reservados de Python
                safe_kwargs = {}
                for k, v in kwargs.items():
                    if k in ('sep', 'end', 'file', 'flush', 'fin'):
                        continue  # ya los maneja el lambda
                    safe_kwargs[k] = v
                return callee(*args, **kwargs)
            except TypeError:
                try:
                    return callee(*args)
                except TypeError as e:
                    raise EvalError(str(e), line)

        raise EvalError(f'{callee!r} no es una función', line)

    # ── Acceso a atributos ────────────────────────────────────────────────────

    def _getattr(self, obj, attr: str, line=0):
        # DCModule
        if isinstance(obj, DCModule):
            try:
                return obj._env.get(attr)
            except NameError:
                raise EvalError(f"Módulo '{obj.name}' no tiene '{attr}'", line)

        # DCInstance
        if isinstance(obj, DCInstance):
            if attr in obj._attrs:
                return obj._attrs[attr]
            if attr in obj._class.methods:
                fn = obj._class.methods[attr]
                evaluator = self
                def method(*args, **kwargs):
                    fn_env = Environment(fn.env)
                    fn_env.set('self', obj)
                    for i, (pname, _, pdefault) in enumerate(fn.params):
                        if pname == 'self': continue
                        real_i = i - 1
                        if real_i < len(args):
                            fn_env.set(pname, args[real_i])
                        elif pname in kwargs:
                            fn_env.set(pname, kwargs[pname])
                        elif pdefault is not None:
                            fn_env.set(pname, evaluator.eval(pdefault, fn.env))
                        else:
                            fn_env.set(pname, None)
                    try:
                        evaluator.exec_block(fn.body, fn_env)
                    except ReturnSignal as r:
                        return r.value
                    return None
                return method
            raise EvalError(f"'{obj._class.name}' no tiene atributo '{attr}'", line)

        # DCClass
        if isinstance(obj, DCClass):
            if attr in obj.methods:
                return self._make_fn(attr, obj.methods[attr].params,
                                     obj.methods[attr].body, obj.env)
            raise EvalError(f"Clase '{obj.name}' no tiene atributo '{attr}'", line)

        # Listas
        if isinstance(obj, list):
            methods = {
                'agregar':   lambda x: obj.append(x),
                'append':    lambda x: obj.append(x),
                'quitar':    lambda x: obj.remove(x),
                'remove':    lambda x: obj.remove(x),
                'sacar':     lambda i=-1: obj.pop(i),
                'pop':       lambda i=-1: obj.pop(i),
                'insertar':  lambda i, x: obj.insert(i, x),
                'insert':    lambda i, x: obj.insert(i, x),
                'limpiar':   lambda: obj.clear(),
                'clear':     lambda: obj.clear(),
                'copiar':    lambda: obj.copy(),
                'copy':      lambda: obj.copy(),
                'extender':  lambda x: obj.extend(x),
                'extend':    lambda x: obj.extend(x),
                'ordenar':   lambda key=None, reverso=False: obj.sort(key=key, reverse=reverso),
                'sort':      lambda key=None, reverse=False: obj.sort(key=key, reverse=reverse),
                'invertir':  lambda: obj.reverse(),
                'reverse':   lambda: obj.reverse(),
                'indice':    lambda x, start=0: obj.index(x, start),
                'index':     lambda x, start=0: obj.index(x, start),
                'contar':    lambda x: obj.count(x),
                'count':     lambda x: obj.count(x),
                'contiene':  lambda x: x in obj,
                'longitud':  lambda: len(obj),
                'unir':      lambda sep='': sep.join(str(x) for x in obj),
                'primero':   lambda: obj[0] if obj else None,
                'ultimo':    lambda: obj[-1] if obj else None,
                'esta_vacio':lambda: len(obj) == 0,
            }
            if attr in methods:
                return methods[attr]

        # Strings
        if isinstance(obj, str):
            methods = {
                'mayusculas':   lambda: obj.upper(),
                'upper':        lambda: obj.upper(),
                'minusculas':   lambda: obj.lower(),
                'lower':        lambda: obj.lower(),
                'limpiar':      lambda: obj.strip(),
                'strip':        lambda: obj.strip(),
                'lstrip':       lambda: obj.lstrip(),
                'rstrip':       lambda: obj.rstrip(),
                'dividir':      lambda sep=None, maxsplit=-1: obj.split(sep, maxsplit),
                'split':        lambda sep=None, maxsplit=-1: obj.split(sep, maxsplit),
                'reemplazar':   lambda old, new, count=-1: obj.replace(old, new, count) if count >= 0 else obj.replace(old, new),
                'replace':      lambda old, new, count=-1: obj.replace(old, new, count) if count >= 0 else obj.replace(old, new),
                'contiene':     lambda s: s in obj,
                'empieza_con':  lambda s: obj.startswith(s),
                'startswith':   lambda s: obj.startswith(s),
                'termina_con':  lambda s: obj.endswith(s),
                'endswith':     lambda s: obj.endswith(s),
                'encontrar':    lambda s, start=0: obj.find(s, start),
                'find':         lambda s, start=0: obj.find(s, start),
                'indice':       lambda s, start=0: obj.index(s, start),
                'index':        lambda s, start=0: obj.index(s, start),
                'contar':       lambda s: obj.count(s),
                'count':        lambda s: obj.count(s),
                'formatear':    lambda *a, **kw: obj.format(*a, **kw),
                'format':       lambda *a, **kw: obj.format(*a, **kw),
                'centrar':      lambda w, fill=' ': obj.center(w, fill),
                'center':       lambda w, fill=' ': obj.center(w, fill),
                'rellenar_izq': lambda w, fill='0': obj.zfill(w),
                'zfill':        lambda w: obj.zfill(w),
                'ljust':        lambda w, fill=' ': obj.ljust(w, fill),
                'rjust':        lambda w, fill=' ': obj.rjust(w, fill),
                'titulo':       lambda: obj.title(),
                'title':        lambda: obj.title(),
                'capitalizar':  lambda: obj.capitalize(),
                'capitalize':   lambda: obj.capitalize(),
                'es_numero':    lambda: obj.isnumeric(),
                'isnumeric':    lambda: obj.isnumeric(),
                'es_alfa':      lambda: obj.isalpha(),
                'isalpha':      lambda: obj.isalpha(),
                'es_alfanum':   lambda: obj.isalnum(),
                'isalnum':      lambda: obj.isalnum(),
                'longitud':     lambda: len(obj),
                'unir':         lambda lst: obj.join(str(x) for x in lst),
                'join':         lambda lst: obj.join(str(x) for x in lst),
                'encode':       lambda enc='utf-8': obj.encode(enc),
                'lineas':       lambda: obj.splitlines(),
                'splitlines':   lambda: obj.splitlines(),
            }
            if attr in methods:
                return methods[attr]

        # Diccionarios
        if isinstance(obj, dict):
            methods = {
                'obtener':  lambda k, default=None: obj.get(k, default),
                'get':      lambda k, default=None: obj.get(k, default),
                'claves':   lambda: list(obj.keys()),
                'keys':     lambda: list(obj.keys()),
                'valores':  lambda: list(obj.values()),
                'values':   lambda: list(obj.values()),
                'items':    lambda: list(obj.items()),
                'pares':    lambda: list(obj.items()),
                'tiene':    lambda k: k in obj,
                'eliminar': lambda k: obj.pop(k, None),
                'pop':      lambda k, default=None: obj.pop(k, default),
                'actualizar':lambda d: obj.update(d),
                'update':   lambda d: obj.update(d),
                'limpiar':  lambda: obj.clear(),
                'clear':    lambda: obj.clear(),
                'copiar':   lambda: obj.copy(),
                'copy':     lambda: obj.copy(),
                'longitud': lambda: len(obj),
                'esta_vacio':lambda: len(obj) == 0,
                'setdefault': lambda k, v=None: obj.setdefault(k, v),
            }
            if attr in methods:
                return methods[attr]
            if attr in obj:
                return obj[attr]

        # Sets
        if isinstance(obj, set):
            methods = {
                'agregar':    lambda x: obj.add(x),
                'add':        lambda x: obj.add(x),
                'quitar':     lambda x: obj.discard(x),
                'discard':    lambda x: obj.discard(x),
                'remove':     lambda x: obj.remove(x),
                'union':      lambda s: obj | s,
                'interseccion': lambda s: obj & s,
                'intersection': lambda s: obj & s,
                'diferencia': lambda s: obj - s,
                'difference': lambda s: obj - s,
                'contiene':   lambda x: x in obj,
                'lista':      lambda: list(obj),
            }
            if attr in methods:
                return methods[attr]

        # Atributo Python nativo
        if hasattr(obj, attr):
            val = getattr(obj, attr)
            return val

        raise EvalError(f"'{type(obj).__name__}' no tiene atributo '{attr}'", line)


# ── Módulos de stdlib nativos ─────────────────────────────────────────────────

class _MathModule:
    pi    = math.pi
    e     = math.e
    inf   = math.inf
    tau   = math.tau

    def __getattr__(self, name):
        fn_map = {
            'raiz': math.sqrt, 'sqrt': math.sqrt,
            'seno': math.sin,  'sin':  math.sin,
            'coseno': math.cos,'cos':  math.cos,
            'tangente': math.tan, 'tan': math.tan,
            'log':  math.log,  'log10': math.log10, 'log2': math.log2,
            'piso': math.floor,'techo': math.ceil,
            'floor': math.floor,'ceil': math.ceil,
            'abs':  abs,       'potencia': math.pow, 'pow': math.pow,
            'factorial': math.factorial,
            'gcd': math.gcd,   'lcm': getattr(math, 'lcm', lambda a, b: abs(a*b)//math.gcd(a,b)),
            'radianes': math.radians, 'radians': math.radians,
            'grados': math.degrees,   'degrees': math.degrees,
            'hipotenusa': math.hypot, 'hypot': math.hypot,
            'asin': math.asin, 'acos': math.acos, 'atan': math.atan, 'atan2': math.atan2,
            'exp': math.exp,   'expm1': math.expm1,
            'isnan': math.isnan, 'isinf': math.isinf, 'isfinite': math.isfinite,
            'truncar': math.trunc, 'trunc': math.trunc,
            'redondear': round, 'round': round,
            'suma': sum,
            'aleatorio': __import__('random').random,
            'random': __import__('random').random,
            'entero_aleatorio': __import__('random').randint,
            'randint': __import__('random').randint,
            'eleccion': __import__('random').choice,
            'choice': __import__('random').choice,
            'mezclar': __import__('random').shuffle,
            'shuffle': __import__('random').shuffle,
            'semilla': __import__('random').seed,
            'seed': __import__('random').seed,
        }
        if name in fn_map:
            return fn_map[name]
        raise AttributeError(f"Math no tiene '{name}'")


class _TextModule:
    def __getattr__(self, name):
        fn_map = {
            'longitud':      len,
            'len':           len,
            'mayusculas':    str.upper,
            'minusculas':    str.lower,
            'capitalizar':   str.capitalize,
            'titulo':        str.title,
            'invertir':      lambda s: s[::-1],
            'reverse':       lambda s: s[::-1],
            'repetir':       lambda s, n: s * n,
            'contiene':      lambda s, sub: sub in s,
            'contar':        str.count,
            'reemplazar':    str.replace,
            'dividir':       str.split,
            'unir':          lambda sep, lst: sep.join(str(x) for x in lst),
            'limpiar':       str.strip,
            'encode':        lambda s, enc='utf-8': s.encode(enc),
            'decode':        lambda b, enc='utf-8': b.decode(enc),
            'es_numero':     str.isnumeric,
            'es_alfa':       str.isalpha,
            'format':        str.format,
            'plantilla':     lambda tmpl, **kw: tmpl.format(**kw),
            'ascii':         lambda s: s.encode('ascii', 'replace').decode(),
            'unicode':       chr,
            'ord':           ord,
            'chr':           chr,
            'hex':           hex,
            'bin':           bin,
            'oct':           oct,
        }
        if name in fn_map:
            return fn_map[name]
        raise AttributeError(f"Texto no tiene '{name}'")


class _ArchivoModule:
    def __init__(self, root_dir='.'):
        self._root = root_dir

    def _path(self, p):
        if os.path.isabs(p):
            return p
        return os.path.join(self._root, p)

    def leer(self, path: str, encoding='utf-8') -> str:
        with open(self._path(path), 'r', encoding=encoding) as f:
            return f.read()

    def read(self, path: str, encoding='utf-8') -> str:
        return self.leer(path, encoding)

    def escribir(self, path: str, content: str, encoding='utf-8'):
        with open(self._path(path), 'w', encoding=encoding) as f:
            f.write(str(content))

    def write(self, path: str, content: str, encoding='utf-8'):
        self.escribir(path, content, encoding)

    def agregar(self, path: str, content: str, encoding='utf-8'):
        with open(self._path(path), 'a', encoding=encoding) as f:
            f.write(str(content))

    def append(self, path: str, content: str, encoding='utf-8'):
        self.agregar(path, content, encoding)

    def existe(self, path: str) -> bool:
        return os.path.exists(self._path(path))

    def exists(self, path: str) -> bool:
        return self.existe(path)

    def eliminar(self, path: str):
        os.remove(self._path(path))

    def delete(self, path: str):
        self.eliminar(path)

    def listar(self, path: str = '.') -> list:
        return os.listdir(self._path(path))

    def listdir(self, path: str = '.') -> list:
        return self.listar(path)

    def crear_carpeta(self, path: str):
        os.makedirs(self._path(path), exist_ok=True)

    def mkdir(self, path: str):
        self.crear_carpeta(path)

    def es_carpeta(self, path: str) -> bool:
        return os.path.isdir(self._path(path))

    def es_archivo(self, path: str) -> bool:
        return os.path.isfile(self._path(path))

    def renombrar(self, src: str, dst: str):
        os.rename(self._path(src), self._path(dst))

    def rename(self, src: str, dst: str):
        self.renombrar(src, dst)

    def lineas(self, path: str) -> list:
        with open(self._path(path), 'r', encoding='utf-8') as f:
            return f.read().splitlines()

    def readlines(self, path: str) -> list:
        return self.lineas(path)

    def leer_bytes(self, path: str) -> bytes:
        with open(self._path(path), 'rb') as f:
            return f.read()

    def escribir_bytes(self, path: str, data: bytes):
        with open(self._path(path), 'wb') as f:
            f.write(data)

    def tamaño(self, path: str) -> int:
        return os.path.getsize(self._path(path))

    def size(self, path: str) -> int:
        return self.tamaño(path)


class _JSONModule:
    def parsear(self, text: str):
        return json.loads(text)

    def parse(self, text: str):
        return json.loads(text)

    def texto(self, obj, bonito=False) -> str:
        return json.dumps(obj, ensure_ascii=False, indent=2 if bonito else None)

    def stringify(self, obj, pretty=False) -> str:
        return json.dumps(obj, ensure_ascii=False, indent=2 if pretty else None)

    def leer_archivo(self, path: str):
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)

    def load(self, path: str):
        return self.leer_archivo(path)

    def escribir_archivo(self, path: str, obj, bonito=True):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=2 if bonito else None)

    def dump(self, path: str, obj, pretty=True):
        self.escribir_archivo(path, obj, pretty)


class _TiempoModule:
    def ahora(self):
        return datetime.datetime.now().isoformat()

    def now(self):
        return datetime.datetime.now().isoformat()

    def fecha(self):
        return datetime.date.today().isoformat()

    def today(self):
        return datetime.date.today().isoformat()

    def hora(self):
        return datetime.datetime.now().strftime('%H:%M:%S')

    def timestamp(self):
        return time.time()

    def dormir(self, segundos: float):
        time.sleep(segundos)

    def sleep(self, seconds: float):
        time.sleep(seconds)

    def cronometro(self):
        return time.perf_counter()

    def perf_counter(self):
        return time.perf_counter()

    def formatear(self, formato: str):
        return datetime.datetime.now().strftime(formato)

    def strftime(self, fmt: str):
        return datetime.datetime.now().strftime(fmt)

    def año(self):
        return datetime.datetime.now().year

    def mes(self):
        return datetime.datetime.now().month

    def dia(self):
        return datetime.datetime.now().day


class _SistemaModule:
    def variable(self, name: str, default='') -> str:
        return os.environ.get(name, default)

    def getenv(self, name: str, default='') -> str:
        return os.environ.get(name, default)

    def establecer_variable(self, name: str, value: str):
        os.environ[name] = str(value)

    def setenv(self, name: str, value: str):
        os.environ[name] = str(value)

    def directorio_actual(self) -> str:
        return os.getcwd()

    def getcwd(self) -> str:
        return os.getcwd()

    def cambiar_directorio(self, path: str):
        os.chdir(path)

    def chdir(self, path: str):
        os.chdir(path)

    def ejecutar(self, cmd: str) -> int:
        return os.system(cmd)

    def system(self, cmd: str) -> int:
        return os.system(cmd)

    def ejecutar_capturar(self, cmd: str) -> str:
        import subprocess
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return result.stdout

    def platform(self) -> str:
        return sys.platform

    def version_python(self) -> str:
        return sys.version

    def argumentos(self) -> list:
        return sys.argv[1:]

    def argv(self) -> list:
        return sys.argv

    def salir(self, code=0):
        sys.exit(code)

    def exit(self, code=0):
        sys.exit(code)

    def limpiar_pantalla(self):
        os.system('cls' if sys.platform == 'win32' else 'clear')

    def clear(self):
        self.limpiar_pantalla()


class _HttpModule:
    def obtener(self, url: str, headers=None, timeout=10):
        try:
            import urllib.request
            import urllib.error
            req = urllib.request.Request(url, headers=headers or {})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return {
                    'status': resp.status,
                    'cuerpo': resp.read().decode('utf-8', errors='replace'),
                    'headers': dict(resp.headers),
                }
        except Exception as e:
            return {'status': 0, 'error': str(e), 'cuerpo': ''}

    def get(self, url: str, headers=None, timeout=10):
        return self.obtener(url, headers, timeout)

    def publicar(self, url: str, datos=None, headers=None, timeout=10):
        try:
            import urllib.request
            import urllib.parse
            body = json.dumps(datos).encode() if datos else b''
            hdrs = {'Content-Type': 'application/json'}
            if headers:
                hdrs.update(headers)
            req = urllib.request.Request(url, data=body, headers=hdrs, method='POST')
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return {
                    'status': resp.status,
                    'cuerpo': resp.read().decode('utf-8', errors='replace'),
                }
        except Exception as e:
            return {'status': 0, 'error': str(e), 'cuerpo': ''}

    def post(self, url: str, data=None, headers=None, timeout=10):
        return self.publicar(url, data, headers, timeout)

    def json(self, url: str, headers=None) -> Any:
        resp = self.obtener(url, headers)
        try:
            return json.loads(resp.get('cuerpo', '{}'))
        except Exception:
            return {}


# ── Objetos AI, Voice, UI, DB ─────────────────────────────────────────────────

class _AIObject:
    def __init__(self, aria, voice):
        self._aria  = aria
        self._voice = voice

    def say(self, text: str):
        text = '' if text is None else str(text)
        print(f'🤖 Aria: {text}')
        if self._voice:
            try: self._voice.say(text)
            except Exception: pass

    def ask(self, question: str) -> str:
        self.say(question)
        try:
            return input('Tú: ')
        except EOFError:
            return ''

    def complete(self, code: str) -> str:
        if self._aria:
            return self._aria.complete(code)
        return f'# completado: {code}'

    def explain(self, error: str) -> str:
        if self._aria:
            exp = self._aria.explain(str(error))
            self.say(exp)
            return exp
        return f'Error: {error}'

    def fix(self, code: str = '', error: str = '') -> str:
        if self._aria:
            return self._aria.fix(code, error)
        return code

    def optimize(self, code: str) -> str:
        if self._aria:
            return self._aria.optimize(code)
        return code

    def test(self, fn) -> str:
        if self._aria:
            return self._aria.test(str(fn))
        return f'# tests para {fn}'

    def chat(self, msg: str) -> str:
        if self._aria:
            return self._aria.chat(msg)
        return f'(sin API key — respuesta simulada para: {msg})'

    def deploy(self, target: str = 'web'):
        self.say(f'Iniciando despliegue en {target}...')
        print('🚀 Deploy iniciado')

    def analizar(self, datos) -> str:
        if self._aria:
            return self._aria.chat(f'Analiza estos datos: {datos}')
        return f'Datos: {datos}'

    def traducir(self, texto: str, idioma: str = 'español') -> str:
        if self._aria:
            return self._aria.chat(f'Traduce al {idioma}: {texto}')
        return texto

    def resumir(self, texto: str) -> str:
        if self._aria:
            return self._aria.chat(f'Resume en 3 puntos: {texto}')
        return texto[:200] + '...' if len(texto) > 200 else texto

    def clasificar(self, texto: str, categorias: list) -> str:
        if self._aria:
            cats = ', '.join(categorias)
            return self._aria.chat(f'Clasifica en [{cats}]: {texto}')
        return categorias[0] if categorias else 'desconocido'

    def generar(self, prompt: str) -> str:
        if self._aria:
            return self._aria.complete(prompt)
        return f'(generado: {prompt[:50]}...)'


class _VoiceObject:
    def __init__(self, voice):
        self._voice = voice

    def decir(self, text: str):
        if self._voice:
            self._voice.say(str(text))
        else:
            print(f'🔊 {text}')

    def say(self, text: str):
        self.decir(text)

    def escuchar(self) -> str:
        if self._voice:
            return self._voice.listen()
        return input('🎙 Habla (escribe): ')

    def listen(self) -> str:
        return self.escuchar()

    def idioma(self, lang: str):
        if self._voice:
            try: self._voice.set_language(lang)
            except Exception: pass


class _UIObject:
    def tabla(self, data=None, columnas=None, **kw):
        if data is None:
            return
        try:
            from rich.table import Table
            from rich.console import Console
            console = Console()
            table = Table(show_header=True, header_style='bold cyan')
            if columnas:
                for col in columnas:
                    table.add_column(str(col))
            elif data and isinstance(data[0], dict):
                for col in data[0].keys():
                    table.add_column(str(col))
            elif data and isinstance(data[0], (list, tuple)):
                for i in range(len(data[0])):
                    table.add_column(f'Col {i+1}')
            for row in data:
                if isinstance(row, dict):
                    table.add_row(*[str(v) for v in row.values()])
                elif isinstance(row, (list, tuple)):
                    table.add_row(*[str(x) for x in row])
                else:
                    table.add_row(str(row))
            console.print(table)
        except ImportError:
            print('┌─ Tabla ────────────────────┐')
            for row in (data if isinstance(data, list) else [data]):
                print(f'│ {row}')
            print('└────────────────────────────┘')

    def table(self, data=None, **kw):
        self.tabla(data, **kw)

    def formulario(self, campos: list) -> dict:
        result = {}
        print('═' * 40)
        for campo in campos:
            val = input(f'  {campo}: ')
            result[campo] = val
        print('═' * 40)
        return result

    def form(self, fields: list) -> dict:
        return self.formulario(fields)

    def grafico(self, data=None, tipo='barras', titulo=''):
        if titulo:
            print(f'\n📊 {titulo}')
        if data and isinstance(data, dict):
            max_val = max(data.values()) if data else 1
            for label, val in data.items():
                bar = '█' * int(40 * val / max_val)
                print(f'  {label:20} {bar} {val}')
        else:
            print('📊 Gráfico generado')

    def chart(self, data=None, **kw):
        self.grafico(data, **kw)

    def progreso(self, actual: int, total: int, ancho=40):
        pct = int(100 * actual / total) if total > 0 else 0
        filled = int(ancho * actual / total) if total > 0 else 0
        bar = '█' * filled + '░' * (ancho - filled)
        print(f'\r  [{bar}] {pct}%', end='', flush=True)
        if actual >= total:
            print()

    def progress(self, current: int, total: int, width=40):
        self.progreso(current, total, width)

    def titulo(self, text: str, nivel=1):
        chars = {1: '═', 2: '─', 3: '·'}
        ch = chars.get(nivel, '─')
        print(f'\n  {ch * 50}')
        print(f'  {text}')
        print(f'  {ch * 50}\n')

    def header(self, text: str, level=1):
        self.titulo(text, level)

    def separador(self, char='─', ancho=50):
        print(f'  {char * ancho}')

    def divider(self, char='─', width=50):
        self.separador(char, width)

    def alerta(self, msg: str, tipo='info'):
        icons = {'info': 'ℹ️', 'exito': '✅', 'error': '❌', 'advertencia': '⚠️'}
        icon = icons.get(tipo, 'ℹ️')
        print(f'\n  {icon} {msg}\n')

    def alert(self, msg: str, type='info'):
        self.alerta(msg, type)

    def confirmar(self, pregunta: str) -> bool:
        resp = input(f'  {pregunta} [s/n]: ').strip().lower()
        return resp in ('s', 'si', 'sí', 'y', 'yes', '1', 'true')

    def confirm(self, question: str) -> bool:
        return self.confirmar(question)

    def menu(self, opciones: list, titulo='Selecciona una opción') -> int:
        print(f'\n  {titulo}')
        print('  ' + '─' * 40)
        for i, opt in enumerate(opciones, 1):
            print(f'  {i}. {opt}')
        print('  ' + '─' * 40)
        while True:
            try:
                sel = int(input('  > '))
                if 1 <= sel <= len(opciones):
                    return sel
                print(f'  Por favor ingresa entre 1 y {len(opciones)}')
            except ValueError:
                print('  Número inválido')

    def __getattr__(self, name):
        return lambda *a, **kw: print(f'UI.{name}({a})')


class _DBObject:
    def __init__(self):
        self._tables: dict = {}
        self._path: str | None = None

    def tabla(self, name: str) -> '_TableObj':
        if name not in self._tables:
            self._tables[name] = []
        return _TableObj(self._tables[name], name)

    def table(self, name: str) -> '_TableObj':
        return self.tabla(name)

    def conectar(self, path: str):
        """Conecta a un archivo JSON como base de datos simple."""
        self._path = path
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            for tname, rows in data.items():
                self._tables[tname] = rows
        print(f'💾 DB conectada: {path}')

    def connect(self, path: str):
        self.conectar(path)

    def guardar(self):
        if self._path:
            with open(self._path, 'w', encoding='utf-8') as f:
                json.dump(self._tables, f, ensure_ascii=False, indent=2)

    def save(self):
        self.guardar()

    def insertar(self, tabla: str, registro: dict):
        if tabla not in self._tables:
            self._tables[tabla] = []
        self._tables[tabla].append(registro)
        self.guardar()

    def insert(self, tabla: str, registro: dict):
        self.insertar(tabla, registro)

    def consultar(self, tabla: str, filtro=None) -> list:
        rows = self._tables.get(tabla, [])
        if filtro is None:
            return rows
        return [r for r in rows if all(r.get(k) == v for k, v in filtro.items())]

    def query(self, tabla: str, filtro=None) -> list:
        return self.consultar(tabla, filtro)

    def __getattr__(self, name):
        return lambda *a, **kw: print(f'DB.{name}({a})')


class _TableObj:
    def __init__(self, data: list, name: str):
        self._data = data
        self._name = name

    def insertar(self, **kwargs) -> dict:
        record = dict(kwargs)
        if 'id' not in record:
            record['id'] = len(self._data) + 1
        self._data.append(record)
        return record

    def insert(self, **kwargs) -> dict:
        return self.insertar(**kwargs)

    def todos(self) -> list:
        return list(self._data)

    def all(self) -> list:
        return self.todos()

    def buscar(self, **filtro) -> list:
        return [r for r in self._data if all(r.get(k) == v for k, v in filtro.items())]

    def find(self, **filtro) -> list:
        return self.buscar(**filtro)

    def primero(self, **filtro) -> dict | None:
        results = self.buscar(**filtro)
        return results[0] if results else None

    def first(self, **filtro) -> dict | None:
        return self.primero(**filtro)

    def actualizar(self, filtro: dict, cambios: dict) -> int:
        count = 0
        for r in self._data:
            if all(r.get(k) == v for k, v in filtro.items()):
                r.update(cambios)
                count += 1
        return count

    def update(self, filtro: dict, changes: dict) -> int:
        return self.actualizar(filtro, changes)

    def eliminar(self, **filtro) -> int:
        before = len(self._data)
        self._data[:] = [r for r in self._data
                         if not all(r.get(k) == v for k, v in filtro.items())]
        return before - len(self._data)

    def delete(self, **filtro) -> int:
        return self.eliminar(**filtro)

    def contar(self, **filtro) -> int:
        return len(self.buscar(**filtro)) if filtro else len(self._data)

    def count(self, **filtro) -> int:
        return self.contar(**filtro)

    def __len__(self):
        return len(self._data)


class _WebObject:
    def obtener(self, url: str) -> str:
        return _HttpModule().obtener(url).get('cuerpo', '')

    def get(self, url: str) -> str:
        return self.obtener(url)

    def json(self, url: str):
        return _HttpModule().json(url)

    def __getattr__(self, name):
        return lambda *a, **kw: print(f'Web.{name}({a})')
