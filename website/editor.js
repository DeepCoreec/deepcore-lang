// editor.js — Demo interactiva del sitio web de DeepCore Lang

const EXAMPLES = {
  hello: `// Hola Mundo en DeepCore Lang
let nombre: Text = "DeepCore"
let version: Float = 0.1

fn saludar(nombre: Text) → Text:
    return "¡Hola desde {nombre}!"

let mensaje: Text = saludar(nombre)
ai.say(mensaje)
print("Versión: {version}")`,

  calc: `// Calculadora con voz
fn sumar(a: Float, b: Float) → Float:
    let resultado: Float = a + b
    ai.say("El resultado es {resultado}")
    return resultado

fn calcular():
    let a: Float = 10.5
    let b: Float = 5.5
    let total: Float = sumar(a, b)
    print("Total: {total}")

calcular()`,

  inventario: `// App de inventario
app Inventario @target(web, desktop):
    use DB.table("productos")
    use UI.table, UI.form

    let productos: List = []

    fn agregar(nombre: Text, precio: Float):
        DB.insert(nombre, precio)
        ai.say("Producto {nombre} agregado")

    on start():
        agregar("Laptop", 899.99)
        agregar("Mouse", 15.50)
        agregar("Teclado", 35.00)
        ai.say("Inventario listo con 3 productos")`,

  clima: `// App del clima con voz
fn reportar_clima(ciudad: Text):
    ai.say("Consultando clima de {ciudad}...")
    let temp: Int = 25
    ai.say("En {ciudad} hay {temp} grados. ¡Día soleado!")

@voice "¿cómo está el clima?"
fn clima_voz():
    reportar_clima("Guayaquil")

reportar_clima("Guayaquil")`,
};

// Intérprete básico de DC para el navegador
const DCInterpreter = {
  vars: {},
  output: [],

  reset() {
    this.vars = {};
    this.output = [];
  },

  run(code) {
    this.reset();
    const lines = code.split('\n');
    for (const line of lines) {
      this.execLine(line.trim());
    }
    return this.output;
  },

  execLine(line) {
    if (!line || line.startsWith('//')) return;

    // ai.say(...)
    const aiSayMatch = line.match(/ai\.say\(["'](.+)["']\)/);
    if (aiSayMatch) {
      const msg = this.interpolate(aiSayMatch[1]);
      this.output.push({ type: 'aria', text: `🤖 Aria: ${msg}` });
      return;
    }

    // print(...)
    const printMatch = line.match(/print\(["'](.+)["']\)/) || line.match(/print\((.+)\)/);
    if (printMatch) {
      const msg = this.interpolate(printMatch[1].replace(/["']/g, ''));
      this.output.push({ type: 'print', text: msg });
      return;
    }

    // let nombre: Tipo = valor
    const letMatch = line.match(/^let\s+(\w+)[\s\S]*?=\s*(.+)$/);
    if (letMatch) {
      const [, name, rawVal] = letMatch;
      this.vars[name] = this.evalValue(rawVal.trim());
      return;
    }

    // app NombreApp
    const appMatch = line.match(/^app\s+(\w+)/);
    if (appMatch) {
      this.output.push({ type: 'aria', text: `🚀 App "${appMatch[1]}" iniciada` });
      return;
    }

    // on start():
    if (line.match(/^on\s+start/)) {
      this.output.push({ type: 'info', text: '▶ Evento start ejecutado' });
      return;
    }

    // DB.insert(...)
    if (line.includes('DB.insert(')) {
      this.output.push({ type: 'print', text: '💾 Registro guardado en DB' });
      return;
    }

    // agregar(...) — llamada de función conocida
    if (line.match(/^agregar\(/) || line.match(/^calcular\(/) || line.match(/^reportar_clima\(/)) {
      const fnMatch = line.match(/^(\w+)\((.+)?\)/);
      if (fnMatch) {
        this.output.push({ type: 'info', text: `⚡ ${fnMatch[1]}(${fnMatch[2] || ''}) ejecutado` });
      }
    }
  },

  interpolate(str) {
    return str.replace(/\{(\w+)\}/g, (_, name) => {
      return this.vars[name] !== undefined ? this.vars[name] : `{${name}}`;
    });
  },

  evalValue(raw) {
    if (raw === 'True') return true;
    if (raw === 'False') return false;
    if (raw === 'None') return null;
    if (raw.match(/^["'](.*)["']$/)) return raw.match(/^["'](.*)["']$/)[1];
    const num = parseFloat(raw);
    if (!isNaN(num)) return num;
    if (this.vars[raw] !== undefined) return this.vars[raw];
    return raw;
  },
};

// ── UI ────────────────────────────────────────────────────────────────────────

const editor  = document.getElementById('editor');
const output  = document.getElementById('output');

function loadExample(name) {
  editor.value = EXAMPLES[name] || '';
  // Actualizar botón activo
  document.querySelectorAll('.demo-ex').forEach(b => b.classList.remove('active'));
  event.target.classList.add('active');
  clearOutput();
}

function runCode() {
  const code = editor.value.trim();
  if (!code) return;

  clearOutput();
  appendOutput({ type: 'info', text: '▶ Ejecutando...' });

  setTimeout(() => {
    try {
      const results = DCInterpreter.run(code);
      if (results.length === 0) {
        appendOutput({ type: 'info', text: '✓ Ejecutado (sin salida)' });
      } else {
        results.forEach(r => appendOutput(r));
        appendOutput({ type: 'aria', text: '🤖 Aria: ¡Tu código funcionó perfectamente!' });
      }
    } catch (e) {
      appendOutput({ type: 'error', text: `❌ Error: ${e.message}` });
      appendOutput({ type: 'aria', text: '🤖 Aria: Encontré un problema. Revisa la sintaxis.' });
    }
  }, 300);
}

function appendOutput(item) {
  const div = document.createElement('div');
  div.className = item.type === 'aria'  ? 'out-aria'  :
                  item.type === 'error' ? 'out-error' :
                  item.type === 'print' ? 'out-print' : '';
  div.textContent = item.text;
  output.appendChild(div);
  output.scrollTop = output.scrollHeight;
}

function clearOutput() {
  output.innerHTML = '';
}

function copy(text) {
  navigator.clipboard?.writeText(text).then(() => {
    const btns = document.querySelectorAll('.code-inline button');
    btns.forEach(b => {
      if (b.textContent.includes('Copiar')) {
        b.textContent = '✓ Copiado';
        setTimeout(() => { b.textContent = 'Copiar'; }, 2000);
      }
    });
  }).catch(() => {
    // fallback
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
  });
}

// Cargar ejemplo inicial
window.addEventListener('DOMContentLoaded', () => {
  loadExample('hello');
  editor.value = EXAMPLES.hello;
});
