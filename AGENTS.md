# AGENTS.md — Reglas para Claude Code en proyectos DeepCore Lang

## Identidad del proyecto

**DeepCore Lang** es un lenguaje de programación creado por Michael Jordan Pozo Andrade,
DeepCore Systems, Guayaquil, Ecuador. Extensión de archivos: `.dc`. Open Source MIT.

## Reglas obligatorias

1. **Usar sintaxis DC** — nunca generar Python puro en archivos .dc
2. **Tipos con mayúscula** — `Text`, `Int`, `Float`, `Bool`, `List`, `Map`, `Void`
3. **Funciones con `fn`** — `fn nombre(param: Tipo) → RetornoTipo:`
4. **Variables con `let`** — `let nombre: Tipo = valor`
5. **Apps con `app`** — `app Nombre @target(web, desktop, mobile):`
6. **IA nativa** — usar `ai.say()`, `ai.ask()` en vez de `print()` cuando es UI
7. **Decoradores de voz** — `@voice "descripción"` en funciones activables por voz
8. **Manejo de errores** — `on error: ai.explain(error) → ai.fix()`
9. **Indentación** — 4 espacios (igual que Python)
10. **Comentarios** — `// texto` (no `#` ni `/* */`)

## Ejemplos correctos

```dc
// Correcto ✅
fn saludar(nombre: Text) → Text:
    let msg: Text = "¡Hola, {nombre}!"
    ai.say(msg)
    return msg

// Incorrecto ❌
def saludar(nombre):
    print(f"Hola, {nombre}")
    return nombre
```

## Estructura de proyecto DC

```
mi_app/
├── main.dc          # Punto de entrada
├── models/          # Clases y datos
│   └── producto.dc
├── views/           # UI y pantallas
│   └── inventario.dc
└── README.md
```

## Comandos del CLI

```bash
dc run main.dc           # Ejecutar
dc run main.dc --voice   # Con voz
dc compile main.dc       # Transpile a Python
dc repl                  # REPL interactivo
dc new mi_app            # Nuevo proyecto
dc deploy main.dc        # Publicar
```

## Variables de entorno

```bash
DEEPCORE_API_KEY=sk-ant-...    # Para Aria completa (Claude)
ELEVENLABS_KEY=...             # Para voz premium
```
