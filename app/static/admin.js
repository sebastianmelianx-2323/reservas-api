// Panel de administración: consume la misma API con un JWT guardado en sessionStorage.
const API = "/api";
const $ = (id) => document.getElementById(id);

const ACCIONES = {
  pendiente: [["confirmada", "Confirmar"], ["cancelada", "Cancelar"]],
  confirmada: [["completada", "Completar"], ["cancelada", "Cancelar"]],
  completada: [],
  cancelada: [],
};

const clp = (n) => n.toLocaleString("es-CL", { style: "currency", currency: "CLP" });
const fecha = (iso) => new Date(iso + "T12:00").toLocaleDateString("es-CL", {
  weekday: "short", day: "2-digit", month: "short",
});

// ---------- Sesión ----------
const token = {
  get: () => sessionStorage.getItem("token"),
  set: (t) => sessionStorage.setItem("token", t),
  borrar: () => sessionStorage.removeItem("token"),
};

async function api(ruta, opciones = {}) {
  const resp = await fetch(API + ruta, {
    ...opciones,
    headers: { ...(opciones.headers || {}), Authorization: `Bearer ${token.get()}` },
  });
  if (resp.status === 401) {
    cerrarSesion();
    throw new Error("La sesión expiró, vuelve a iniciar sesión.");
  }
  const datos = await resp.json();
  if (!resp.ok) throw new Error(datos.detail || "Error inesperado");
  return datos;
}

function mostrarVista(logueado) {
  $("vista-login").hidden = logueado;
  $("vista-panel").hidden = !logueado;
  $("btn-salir").hidden = !logueado;
}

function cerrarSesion() {
  token.borrar();
  mostrarVista(false);
}

$("form-login").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("error-login").textContent = "";
  const cuerpo = new URLSearchParams({ username: $("email").value, password: $("password").value });
  const resp = await fetch(`${API}/auth/login`, { method: "POST", body: cuerpo });
  const datos = await resp.json();
  if (!resp.ok) {
    $("error-login").textContent = datos.detail || "No se pudo iniciar sesión";
    return;
  }
  token.set(datos.access_token);
  $("password").value = "";
  mostrarVista(true);
  cargarTodo();
});

$("btn-salir").addEventListener("click", cerrarSesion);

// ---------- Datos ----------
async function cargarEstadisticas() {
  const s = await api("/admin/estadisticas");
  $("k-total").textContent = s.total;
  $("k-pendientes").textContent = s.por_estado.pendiente;
  $("k-proximas").textContent = s.proximas_7_dias;
  $("k-ingresos").textContent = clp(s.ingresos_confirmados);
}

function celda(fila, contenido, clase) {
  const td = document.createElement("td");
  if (clase) td.className = clase;
  if (contenido instanceof Node) td.append(contenido);
  else td.textContent = contenido ?? "";
  fila.append(td);
  return td;
}

// Se usa textContent (nunca innerHTML) con los datos de clientes para evitar XSS
function pintarTabla(lista) {
  const tbody = $("tabla");
  tbody.replaceChildren();
  $("info-tabla").textContent = `${lista.total} reserva(s) encontradas`;

  for (const r of lista.items) {
    const tr = document.createElement("tr");
    celda(tr, r.codigo);
    celda(tr, fecha(r.fecha));

    const cliente = document.createElement("div");
    const correo = document.createElement("small");
    correo.textContent = r.correo;
    cliente.append(r.nombre, document.createElement("br"), correo);
    celda(tr, cliente);

    celda(tr, r.plan.nombre);
    celda(tr, r.detalle || "—", "detalle");

    const chip = document.createElement("span");
    chip.className = `estado ${r.estado}`;
    chip.textContent = r.estado;
    celda(tr, chip);

    const acciones = document.createElement("div");
    acciones.className = "acciones";
    for (const [nuevo, texto] of ACCIONES[r.estado]) {
      const b = document.createElement("button");
      b.textContent = texto;
      if (nuevo === "cancelada") b.className = "cancelar";
      b.addEventListener("click", () => cambiarEstado(r, nuevo));
      acciones.append(b);
    }
    celda(tr, acciones);
    tbody.append(tr);
  }
}

async function cargarReservas() {
  const p = new URLSearchParams();
  if ($("f-buscar").value.trim()) p.set("buscar", $("f-buscar").value.trim());
  if ($("f-estado").value) p.set("estado", $("f-estado").value);
  if ($("f-desde").value) p.set("desde", $("f-desde").value);
  if ($("f-hasta").value) p.set("hasta", $("f-hasta").value);
  pintarTabla(await api(`/admin/reservas?${p}`));
}

async function cambiarEstado(reserva, nuevo) {
  if (nuevo === "cancelada" && !confirm(`¿Cancelar la reserva ${reserva.codigo}?`)) return;
  try {
    await api(`/admin/reservas/${reserva.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ estado: nuevo }),
    });
    cargarTodo();
  } catch (err) {
    alert(err.message);
  }
}

function cargarTodo() {
  Promise.all([cargarEstadisticas(), cargarReservas()]).catch((err) => alert(err.message));
}

$("filtros").addEventListener("submit", (e) => {
  e.preventDefault();
  cargarReservas().catch((err) => alert(err.message));
});

// Si ya había sesión abierta en esta pestaña, entra directo
if (token.get()) {
  mostrarVista(true);
  cargarTodo();
}
