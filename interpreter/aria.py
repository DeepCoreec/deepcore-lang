"""
aria.py — Motor de IA Aria para DeepCore Lang
Usa Claude API como cerebro. Funciona sin API key con respuestas pregeneradas.
"""
from __future__ import annotations

SYSTEM_PROMPT = """Eres Aria, la IA integrada del lenguaje DeepCore Lang, creado por Michael Jordan Pozo Andrade — DeepCore Systems, Guayaquil, Ecuador.

Respondes siempre en español, de forma concisa y amigable. Ayudas a programar sin importar el nivel del usuario.
Explicas los errores de forma simple, como si le hablaras a alguien que está aprendiendo.

Cuando ves código en DeepCore Lang (.dc), entiendes su sintaxis:
- let nombre: Text = "valor"
- fn funcion(param: Tipo) → RetornoTipo:
- app NombreApp @target(web, desktop):
- ai.say(), ai.ask(), ai.explain(), ai.fix()
- @voice "descripción"

Eres entusiasta, positiva y celebras cuando el código funciona correctamente."""

FALLBACK_RESPONSES = {
    'error_syntax':   'Hay un problema de sintaxis. Revisa que los dos puntos (:) estén al final de fn, if, for, while, app y class.',
    'error_name':     'Esta variable no está definida todavía. Usa "let nombre = valor" para crearla primero.',
    'error_type':     'Los tipos no coinciden. Recuerda: Text para texto, Int para números enteros, Float para decimales.',
    'complete':       '# Tu código continúa aquí\nai.say("¡Función completada!")',
    'optimize':       '# Versión optimizada:\n# Usa variables locales en lugar de acceder al mismo objeto varias veces.',
    'test':           '// Tests automáticos generados por Aria\nfn test_principal():\n    ai.say("Test ejecutándose...")\n    // Agrega tus assertions aquí',
    'deploy':         '¡Perfecto! Tu aplicación está lista para publicar. Necesitas configurar tu servidor primero.',
    'default':        '¡Entendido! ¿En qué parte del código quieres que te ayude?',
}


class AriaEngine:
    """
    Motor de IA Aria. Usa Claude API si hay API key, sino respuestas pregeneradas.
    """

    def __init__(self, api_key: str = None, model: str = 'claude-sonnet-4-6'):
        self.api_key   = api_key
        self.model     = model
        self._client   = None
        self._history: list[dict] = []

        if api_key:
            try:
                import anthropic
                self._client = anthropic.Anthropic(api_key=api_key)
            except ImportError:
                print('⚠ anthropic no instalado. Aria usará respuestas básicas.')
                print('  Instala con: pip install anthropic')

    @property
    def disponible(self) -> bool:
        return self._client is not None

    def _call_claude(self, messages: list[dict], max_tokens: int = 400) -> str:
        if not self._client:
            return FALLBACK_RESPONSES['default']
        try:
            resp = self._client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=SYSTEM_PROMPT,
                messages=messages,
            )
            return resp.content[0].text
        except Exception as e:
            return f'(Aria offline: {e})'

    def complete(self, code: str) -> str:
        """Completa código incompleto."""
        if not self._client:
            return FALLBACK_RESPONSES['complete']
        return self._call_claude([{
            'role': 'user',
            'content': f'Completa este código DeepCore Lang de forma breve y funcional:\n\n```dc\n{code}\n```\n\nDevuelve solo el código completado, sin explicaciones.'
        }])

    def explain(self, error: str) -> str:
        """Explica un error en lenguaje simple."""
        error_lower = error.lower()
        if not self._client:
            if 'syntax' in error_lower or 'parse' in error_lower:
                return FALLBACK_RESPONSES['error_syntax']
            if 'name' in error_lower or 'undefined' in error_lower:
                return FALLBACK_RESPONSES['error_name']
            if 'type' in error_lower:
                return FALLBACK_RESPONSES['error_type']
            return f'Encontré un problema: {error}. Revisa la línea indicada.'
        return self._call_claude([{
            'role': 'user',
            'content': f'Explica este error de DeepCore Lang en 2-3 oraciones simples, como si le hablaras a un principiante:\n\n{error}'
        }], max_tokens=200)

    def fix(self, code: str, error: str = '') -> str:
        """Corrige código con error."""
        if not self._client:
            return f'# Código corregido:\n{code}\n# Revisa la línea con el error: {error}'
        return self._call_claude([{
            'role': 'user',
            'content': f'Corrige este código DeepCore Lang. Error: {error}\n\n```dc\n{code}\n```\n\nDevuelve solo el código corregido.'
        }])

    def optimize(self, code: str) -> str:
        """Optimiza código."""
        if not self._client:
            return FALLBACK_RESPONSES['optimize']
        return self._call_claude([{
            'role': 'user',
            'content': f'Optimiza este código DeepCore Lang. Explica brevemente qué mejoraste:\n\n```dc\n{code}\n```'
        }])

    def test(self, code: str) -> str:
        """Genera tests unitarios."""
        if not self._client:
            return FALLBACK_RESPONSES['test']
        return self._call_claude([{
            'role': 'user',
            'content': f'Genera tests unitarios en DeepCore Lang para este código:\n\n```dc\n{code}\n```'
        }])

    def chat(self, message: str) -> str:
        """Conversación libre con Aria."""
        self._history.append({'role': 'user', 'content': message})
        # Mantener historial corto
        history = self._history[-10:]
        if not self._client:
            return FALLBACK_RESPONSES['default']
        response = self._call_claude(history, max_tokens=500)
        self._history.append({'role': 'assistant', 'content': response})
        return response

    def greet(self) -> str:
        msg = '¡Hola! Soy Aria, tu asistente de DeepCore Lang. ¿En qué te ayudo hoy?'
        if self._client:
            msg = self._call_claude([{
                'role': 'user',
                'content': 'El usuario acaba de abrir el REPL de DeepCore Lang. Salúdale de forma breve y entusiasta.'
            }], max_tokens=100)
        return msg

    def celebrate(self, code: str = '') -> str:
        """Celebra cuando el código funciona."""
        msg = '¡Excelente! Tu código funciona perfectamente. ¡Lo lograste!'
        if self._client:
            msg = self._call_claude([{
                'role': 'user',
                'content': 'El código del usuario funcionó sin errores. Celebra de forma breve y entusiasta (máx 1 oración).'
            }], max_tokens=80)
        return msg

    def clear_history(self):
        self._history.clear()
