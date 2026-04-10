# DeepCore Lang v0.1.0

**El primer lenguaje de programación con IA y voz bidireccional integradas.**

Creado por **Michael Jordan Pozo Andrade** — DeepCore Systems, Guayaquil, Ecuador 🇪🇨

[![Licencia MIT](https://img.shields.io/badge/Licencia-MIT-green)](LICENSE)
[![Open Source](https://img.shields.io/badge/Open%20Source-💚-brightgreen)](https://github.com/deepcore-systems/deepcore-lang)

---

## Instalación en 3 pasos

```bash
# 1. Instalar
pip install deepcore-lang

# 2. Crear proyecto
dc new mi_app

# 3. Ejecutar
dc run mi_app/main.dc
```

## Hola Mundo

```dc
// hello.dc
let nombre: Text = "DeepCore"

fn saludar(nombre: Text) → Text:
    return "¡Hola desde {nombre}!"

ai.say(saludar(nombre))
```

```bash
dc run hello.dc
🤖 Aria: ¡Hola desde DeepCore!
```

## Con voz

```bash
dc run hello.dc --voice
```

## Sintaxis básica

```dc
// Variables
let nombre: Text = "Michael"
let edad: Int = 28
let precio: Float = 9.99
let activo: Bool = True

// Funciones
fn calcular(precio: Float, cantidad: Int) → Float:
    return precio * cantidad

// Condicionales
if edad >= 18:
    ai.say("Mayor de edad")
else:
    ai.say("Menor de edad")

// Bucles
for item in lista:
    print(item)

// Apps multiplataforma
app MiApp @target(web, desktop, mobile):
    use DB.table("datos")
    use UI.table, UI.form

    on start():
        ai.say("¡App iniciada!")

    on error:
        ai.explain(error)
        ai.fix()

// Voz
@voice "agrega un producto"
fn agregar_producto():
    let nombre: Text = ai.ask("¿Nombre del producto?")
    DB.insert(nombre)
    ai.say("{nombre} agregado exitosamente")
```

## Comandos CLI

| Comando | Descripción |
|---------|-------------|
| `dc run app.dc` | Ejecutar archivo |
| `dc run app.dc --voice` | Ejecutar con voz |
| `dc repl` | REPL interactivo |
| `dc repl --voice` | REPL con voz |
| `dc compile app.dc` | Transpile a Python |
| `dc new nombre` | Nuevo proyecto |
| `dc deploy app.dc` | Publicar app |

## Aria — La IA integrada

```dc
ai.say("texto")        // Aria habla
ai.ask("pregunta")     // Aria pregunta y espera respuesta
ai.complete(fn)        // Completa código incompleto
ai.explain(error)      // Explica el error en español
ai.fix()               // Corrige el error automáticamente
ai.optimize(fn)        // Optimiza la función
ai.test(fn)            // Genera tests automáticos
ai.deploy()            // Publica la app
```

## Activar Aria completa (Claude API)

```bash
export DEEPCORE_API_KEY=sk-ant-...
dc run app.dc
```

Sin API key, Aria usa respuestas pregeneradas básicas. Con API key usa Claude como cerebro.

## Extensión VS Code

1. Abre VS Code
2. Busca "DeepCore Lang" en el marketplace
3. Instala y abre un archivo `.dc`

Incluye: syntax highlighting, snippets, Aria integrada, F5 para ejecutar.

## Ejemplos

- `examples/hello.dc` — Hola mundo
- `examples/inventario.dc` — App de inventario completa
- `examples/clima.dc` — App del clima con voz

## Licencia

MIT — libre para usar, modificar y distribuir.

---

**DeepCore Systems · Guayaquil, Ecuador 🇪🇨 · deepcore.ec**
