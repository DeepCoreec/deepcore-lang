"""
runtime.py — Runtime principal de DeepCore Lang
Coordina el intérprete, Aria, la voz y el REPL.
"""
from __future__ import annotations
import sys
import os
import traceback
import threading

_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_DIR)


class DeepCoreRuntime:
    """
    Runtime principal. Punto de entrada para ejecutar archivos .dc.
    """

    def __init__(self, api_key: str = None, voice_enabled: bool = False,
                 elevenlabs_key: str = None):
        self.voice_enabled = voice_enabled
        self._voice  = None
        self._aria   = None
        self._ev     = None
        self._setup(api_key, elevenlabs_key)

    def _setup(self, api_key: str, elevenlabs_key: str):
        # Aria
        from .aria import AriaEngine
        self._aria = AriaEngine(api_key=api_key)

        # Voz
        if self.voice_enabled:
            from .voice import VoiceEngine
            self._voice = VoiceEngine(elevenlabs_key=elevenlabs_key)
            self._voice.initialize()
            if self._voice.tts_disponible:
                self._voice.say('DeepCore Lang iniciado. Soy Aria, tu asistente.')

        # Evaluador
        from .evaluator import Evaluator
        self._ev = Evaluator(voice_engine=self._voice, aria_engine=self._aria)

    def run_file(self, path: str) -> int:
        """Ejecuta un archivo .dc. Retorna 0 si éxito, 1 si error."""
        if not os.path.exists(path):
            print(f'❌ Archivo no encontrado: {path}')
            return 1
        if not path.endswith('.dc'):
            print(f'⚠ El archivo debería tener extensión .dc')

        try:
            with open(path, 'r', encoding='utf-8') as f:
                source = f.read()
        except Exception as e:
            print(f'❌ No se pudo leer el archivo: {e}')
            return 1

        return self._execute(source, path)

    def run_source(self, source: str) -> int:
        return self._execute(source, '<repl>')

    def _execute(self, source: str, filename: str) -> int:
        from .parser import parse, ParseError
        from .evaluator import EvalError

        try:
            ast = parse(source)
            self._ev.run(ast)
            return 0
        except ParseError as e:
            print(f'\n❌ Error de sintaxis en {filename}:')
            print(f'   {e}')
            if self._aria:
                exp = self._aria.explain(str(e))
                self._say_aria(exp)
            return 1
        except EvalError as e:
            print(f'\n❌ Error en {filename}:')
            print(f'   {e}')
            return 1
        except KeyboardInterrupt:
            print('\n\n⏹ Programa interrumpido.')
            return 0
        except SystemExit as e:
            return int(e.code) if e.code else 0
        except Exception as e:
            print(f'\n❌ Error inesperado:')
            print(f'   {e}')
            if self._aria:
                exp = self._aria.explain(str(e))
                self._say_aria(exp)
            return 1

    def _say_aria(self, text: str):
        print(f'\n🤖 Aria: {text}')
        if self._voice:
            self._voice.say(text)

    def start_repl(self):
        """Inicia el REPL interactivo."""
        try:
            from rich.console import Console
            from rich.syntax  import Syntax
            console = Console()
            USE_RICH = True
        except ImportError:
            USE_RICH = False

        greeting = self._aria.greet() if self._aria else '¡Bienvenido a DeepCore Lang!'
        self._say_aria(greeting)

        print('\n╔══════════════════════════════════════╗')
        print('║   DeepCore Lang REPL v0.1.0          ║')
        print('║   DeepCore Systems · Ecuador 🇪🇨       ║')
        print('╚══════════════════════════════════════╝')
        print('  Comandos: .exit .help .voice .clear .compile <code>')
        prompt = 'DC (🎤) > ' if self.voice_enabled else 'DC > '
        print()

        buffer = []
        in_block = False

        # Modo voz
        if self.voice_enabled and self._voice:
            running = [True]
            def on_voice(text):
                print(f'\n🎤 Tú dijiste: {text}')
                result = self.run_source(text)
            self._voice.listen_keyword(on_voice, running)

        while True:
            try:
                line = input(prompt if not in_block else '...   ')
            except (EOFError, KeyboardInterrupt):
                print('\n👋 ¡Hasta luego!')
                if self._voice:
                    self._voice.say('¡Hasta luego!')
                    self._voice.stop()
                break

            # Comandos especiales
            stripped = line.strip()
            if stripped == '.exit':
                print('👋 ¡Hasta luego!')
                break
            if stripped == '.clear':
                buffer.clear()
                in_block = False
                print('✓ Buffer limpiado')
                continue
            if stripped == '.help':
                self._print_help()
                continue
            if stripped == '.voice':
                self.voice_enabled = not self.voice_enabled
                print(f'🎤 Voz: {"activada" if self.voice_enabled else "desactivada"}')
                continue
            if stripped.startswith('.compile '):
                code = stripped[9:]
                from .compiler import compile_to_python
                py = compile_to_python(code)
                print(f'\nPython generado:\n{py}\n')
                continue
            if stripped.startswith('.aria '):
                msg = stripped[6:]
                resp = self._aria.chat(msg) if self._aria else '(sin Aria)'
                self._say_aria(resp)
                continue

            # Acumulación de bloques multilínea
            buffer.append(line)
            ends_with_colon = stripped.endswith(':')
            if ends_with_colon:
                in_block = True
                continue
            if in_block and stripped == '':
                source = '\n'.join(buffer)
                buffer.clear()
                in_block = False
                code_ok = self.run_source(source) == 0
                if code_ok and self._aria:
                    cel = self._aria.celebrate()
                    print(f'🤖 Aria: {cel}')
                continue

            if not in_block:
                source = '\n'.join(buffer)
                buffer.clear()
                self.run_source(source)

    def _print_help(self):
        print("""
┌─ DeepCore Lang REPL ────────────────────────────────────┐
│  .exit            Salir                                  │
│  .clear           Limpiar buffer                         │
│  .voice           Toggle modo voz                        │
│  .aria <msg>      Chatear con Aria                       │
│  .compile <code>  Ver Python generado                    │
│                                                          │
│  Sintaxis básica:                                        │
│    let x: Int = 5                                        │
│    fn hola(nombre: Text):                                │
│        ai.say("Hola, {nombre}!")                         │
│    hola("mundo")                                         │
└──────────────────────────────────────────────────────────┘
""")
