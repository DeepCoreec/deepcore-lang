# DeepCore Lang — Integración con Claude Code

## MCP Server de DeepCore

El MCP server expone el compilador DC a Claude Code directamente.

### Instalación

```bash
# En Claude Code settings (settings.json):
{
  "mcpServers": {
    "deepcore": {
      "command": "python",
      "args": ["mcp_server.py"],
      "cwd": "/ruta/a/deepcore-lang"
    }
  }
}
```

### Tools disponibles via MCP

| Tool         | Descripción                              |
|--------------|------------------------------------------|
| `dc_run`     | Ejecuta un archivo .dc                   |
| `dc_compile` | Compila .dc a Python                     |
| `dc_explain` | Aria explica un error en español         |
| `dc_optimize`| Aria optimiza una función DC             |
| `dc_test`    | Genera tests automáticos para código DC  |

### Ejemplo de uso en Claude Code

```
Tengo este código DeepCore Lang, ayúdame a mejorar la función agregar():

fn agregar(nombre: Text, cantidad: Int):
    DB.insert(nombre, cantidad)
    ai.say("Guardado")
```

---

## .claude/commands/dc.md

Copia esto como comando personalizado en Claude Code:

```markdown
Estoy usando DeepCore Lang (.dc files). Entiende su sintaxis y ayúdame a escribir código DC.

Reglas de sintaxis:
- Variables: `let nombre: Tipo = valor`
- Funciones: `fn nombre(param: Tipo) → RetornoTipo:`
- Apps: `app Nombre @target(web, desktop):`
- IA nativa: `ai.say()`, `ai.ask()`, `ai.complete()`, `ai.fix()`
- Voz: `@voice "descripción"` encima de funciones
- Tipos con mayúscula: Text, Int, Float, Bool, List, Map, Void
- Indentación: 4 espacios (como Python)
- Comentarios: // texto

Cuando generes código DC, sigue exactamente esta sintaxis.
Cuando veas un error, explícalo en español simple.
```

---

## AGENTS.md

Reglas para agentes Claude Code en proyectos DeepCore Lang:

1. **Siempre usar sintaxis DC correcta** — no mezclar con Python
2. **Los tipos van con mayúscula** — Text, Int, Float, Bool, List, Map, Void
3. **Preferir ai.* sobre imports externos** — ai.say() en vez de print() cuando sea posible
4. **Usar @voice cuando el usuario habla** — marcar funciones activables por voz
5. **Los errores se explican en español** — nunca en inglés técnico
6. **Imports se hacen con `use`** — `use UI.table, DB.table("nombre")`
7. **Apps usan @target** — especificar plataformas: web, desktop, mobile
8. **Eventos con `on`** — `on start():`, `on error:`, `on voice("cmd"):`
9. **Aria siempre disponible** — ai.say(), ai.ask() funcionan sin imports

---

## Conversión bidireccional Python ↔ DeepCore Lang

Claude Code puede convertir código Python a DC con:

```
# Python
def calcular_total(precio: float, cantidad: int) -> float:
    return precio * cantidad

# DeepCore Lang equivalente:
fn calcular_total(precio: Float, cantidad: Int) → Float:
    return precio * cantidad
```

Mapeo de tipos:
| Python  | DeepCore Lang |
|---------|---------------|
| str     | Text          |
| int     | Int           |
| float   | Float         |
| bool    | Bool          |
| list    | List          |
| dict    | Map           |
| None    | Void          |
