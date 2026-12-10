// Panel de administración del taller.
// Consume la API con un JWT guardado en sessionStorage. Los datos de clientes
// se insertan siempre con textContent (nunca innerHTML) para evitar XSS.

const API = "/api";
const $ = (id) => document.getElementById(id);
const POR_PAGINA = 15;

const ACCIONES = {
  pendiente: [["confirmada", "Confirmar"], ["cancelada", "Cancelar"]],
  confirmada: [["completada", "Completar"], ["cancelada", "Cancelar"]],
  completada: [],
  cancelada: [],
};
const NOMBRES_ESTADO = {
  pendiente: "Pendientes",
  confirmada: "Confirmadas",
  completada: "Completadas",
  cancelada: "Canceladas",
};

// ================= Utilidades =================
// Fecha local en formato AAAA-MM-DD. (toISOString() usaría UTC y en Chile
// devolvería el día siguiente después de las 21:00.)
const isoLocal = (d) => d.toLocaleDateString("sv-SE");
const desdeIso = (iso) => new Date(iso + "T12:00");
const sumarDias = (d, n) => { const r = new Date(d); r.setDate(r.getDate() + n); return r; };
const clp = (n) => n.toLocaleString("es-CL", { style: "currency", currency: "CLP" });
const fechaCorta = (iso) => desdeIso(iso).toLocaleDateString("es-CL", { weekday: "short", day: "numeric", month: "short" });
const fechaLarga = (d) => d.toLocaleDateString("es-CL", { weekday: "long", day: "numeric", month: "long" });

// Crea un elemento: el("span", { className: "x" }, "texto", otroNodo)
function el(tag, props = {}, ...hijos) {
  const nodo = Object.assign(document.createElement(tag), props);
  nodo.append(...hijos.filter((h) => h !== null && h !== undefined));
  return nodo;
}

function toast(mensaje, tipo = "ok") {
  const t = el("div", { className: `toast ${tipo}`, textContent: mensaje });
  $("toasts").append(t);
  setTimeout(() => t.remove(), 3200);
}

// ================= Tema claro / oscuro =================
function pintarBotonTema() {
  const oscuro = document.documentElement.dataset.tema === "oscuro";
  $("btn-tema").querySelector(".ico").textContent = oscuro ? "☀️" : "🌙";
  $("btn-tema").querySelector(".txt").textContent = oscuro ? "Modo claro" : "Modo oscuro";
}
$("btn-tema").addEventListener("click", () => {
  const nuevo = document.documentElement.dataset.tema === "oscuro" ? "claro" : "oscuro";
  document.documentElement.dataset.tema = nuevo;
  localStorage.setItem("tema", nuevo);
  pintarBotonTema();
  if (estado.seccion === "estadisticas") cargarEstadisticas();
});
pintarBotonTema();

// ================= Sesión y API =================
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

function mostrarApp(logueado) {
  $("vista-login").hidden = logueado;
  $("vista-app").hidden = !logueado;
}

function cerrarSesion() {
  token.borrar();
  mostrarApp(false);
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
  mostrarApp(true);
  irA(location.hash.slice(1) || "hoy");
});

$("btn-salir").addEventListener("click", cerrarSesion);

// ================= Navegación entre secciones =================
const estado = { seccion: "hoy", mes: new Date(), pagina: 1 };
const CARGADORES = {
  hoy: () => cargarHoy(),
  calendario: () => cargarCalendario(),
  reservas: () => cargarReservas(),
  estadisticas: () => cargarEstadisticas(),
};

function irA(seccion) {
  if (!CARGADORES[seccion]) seccion = "hoy";
  estado.seccion = seccion;
  document.querySelectorAll(".seccion").forEach((s) => (s.hidden = s.dataset.seccion !== seccion));
  document.querySelectorAll(".nav a").forEach((a) => a.classList.toggle("activo", a.dataset.seccion === seccion));
  if (location.hash !== `#${seccion}`) history.replaceState(null, "", `#${seccion}`);
  recargar();
}

function recargar() {
  CARGADORES[estado.seccion]().catch((err) => toast(err.message, "error"));
}

window.addEventListener("hashchange", () => irA(location.hash.slice(1)));
document.querySelectorAll("[data-recargar]").forEach((b) => b.addEventListener("click", recargar));

// ================= Acciones sobre una reserva =================
function botonesAccion(reserva) {
  const caja = el("div", { className: "acciones" });
  for (const [nuevo, texto] of ACCIONES[reserva.estado]) {
    const b = el("button", {
      type: "button",
      className: `btn ${nuevo === "cancelada" ? "cancelar" : "btn-primario"}`,
      textContent: texto,
    });
    b.addEventListener("click", (e) => {
      e.stopPropagation(); // no abrir la ficha al hacer clic en el botón
      cambiarEstado(reserva, nuevo);
    });
    caja.append(b);
  }
  return caja;
}

async function cambiarEstado(reserva, nuevo) {
  if (nuevo === "cancelada" && !confirm(`¿Cancelar la reserva ${reserva.codigo} de ${reserva.nombre}?`)) return;
  try {
    await api(`/admin/reservas/${reserva.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ estado: nuevo }),
    });
    toast(`Reserva ${reserva.codigo}: ${nuevo}`);
    $("ficha").close();
    recargar();
  } catch (err) {
    toast(err.message, "error");
  }
}

const chipEstado = (e) => el("span", { className: `estado ${e}`, textContent: e });

// ================= Ficha de detalle =================
function abrirFicha(r) {
  $("ficha-titulo").textContent = `Reserva ${r.codigo}`;
  const datos = [
    ["Cliente", r.nombre],
    ["Correo", r.correo],
    ["Plan", `${r.plan.nombre} · ${clp(r.plan.precio)}`],
    ["Fecha", fechaLarga(desdeIso(r.fecha))],
    ["Estado", chipEstado(r.estado)],
    ["Detalle", r.detalle || "Sin comentarios"],
    ["Creada", new Date(r.creada_en).toLocaleString("es-CL")],
  ];
  $("ficha-datos").replaceChildren(...datos.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]));
  $("ficha-acciones").replaceChildren(botonesAccion(r));
  $("ficha").showModal();
}

// ================= Hoy =================
function tarjetaReserva(r) {
  const t = el(
    "article",
    { className: "tarjeta-reserva", tabIndex: 0 },
    el("div", { className: "fila" }, el("strong", {}, r.nombre), chipEstado(r.estado)),
    el("span", { className: "plan" }, `${r.plan.nombre} · ${r.codigo}`),
    r.detalle ? el("p", { className: "detalle", textContent: `“${r.detalle}”`, style: "margin:0" }) : null,
    botonesAccion(r)
  );
  t.dataset.estado = r.estado;
  t.addEventListener("click", () => abrirFicha(r));
  t.addEventListener("keydown", (e) => e.key === "Enter" && abrirFicha(r));
  return t;
}

function pintarLista(contenedor, reservas, mensajeVacio) {
  contenedor.replaceChildren(
    ...(reservas.length ? reservas.map(tarjetaReserva) : [el("p", { className: "vacio", textContent: mensajeVacio })])
  );
}

async function cargarHoy() {
  const hoy = new Date();
  const manana = sumarDias(hoy, 1);
  $("hoy-fecha").textContent = fechaLarga(hoy);
  const hora = hoy.getHours();
  document.querySelector("#seccion-hoy h1").textContent =
    hora < 12 ? "Buenos días 👋" : hora < 20 ? "Buenas tardes 👋" : "Buenas noches 👋";

  const rango = (d) => `desde=${isoLocal(d)}&hasta=${isoLocal(d)}&limite=50`;
  const [stats, deHoy, deManana] = await Promise.all([
    api("/admin/estadisticas"),
    api(`/admin/reservas?${rango(hoy)}`),
    api(`/admin/reservas?${rango(manana)}`),
  ]);

  const activas = (lista) => lista.items.filter((r) => r.estado !== "cancelada");
  const hoyActivas = activas(deHoy);
  const mananaActivas = activas(deManana);

  $("k-hoy").textContent = hoyActivas.length;
  $("k-pendientes").textContent = stats.por_estado.pendiente;
  $("k-proximas").textContent = stats.proximas_7_dias;
  $("k-ingresos").textContent = clp(stats.ingresos_confirmados);

  // Avisos: reservas de hoy o mañana que siguen sin confirmar
  const avisos = [];
  const pendHoy = hoyActivas.filter((r) => r.estado === "pendiente").length;
  const pendManana = mananaActivas.filter((r) => r.estado === "pendiente").length;
  if (pendHoy) avisos.push([`⚠️ ${pendHoy} reserva(s) de hoy siguen pendientes de confirmar.`, isoLocal(hoy)]);
  if (pendManana) avisos.push([`🔔 ${pendManana} reserva(s) de mañana están pendientes: confírmalas hoy.`, isoLocal(manana)]);
  $("avisos").replaceChildren(
    ...avisos.map(([texto, fecha]) => {
      const b = el("button", { type: "button", className: "btn btn-secundario", textContent: "Ver" });
      b.addEventListener("click", () => verDia(fecha, "pendiente"));
      return el("div", { className: "aviso" }, el("span", {}, texto), b);
    })
  );

  const cerradoHoy = hoy.getDay() === 0;
  pintarLista($("lista-hoy"), hoyActivas, cerradoHoy ? "Hoy es domingo: el taller está cerrado 😴" : "No hay bicicletas agendadas para hoy 🎉");
  pintarLista($("lista-manana"), mananaActivas, manana.getDay() === 0 ? "Mañana el taller está cerrado." : "Sin reservas para mañana.");
}

// ================= Calendario =================
async function cargarCalendario() {
  const anio = estado.mes.getFullYear();
  const mes = estado.mes.getMonth() + 1;
  const titulo = estado.mes.toLocaleDateString("es-CL", { month: "long", year: "numeric" });
  $("cal-titulo").textContent = titulo.charAt(0).toUpperCase() + titulo.slice(1);

  const dias = await api(`/admin/calendario?anio=${anio}&mes=${mes}`);
  const hoyIso = isoLocal(new Date());

  // Celdas vacías antes del día 1 (la semana parte en lunes)
  const desfase = (desdeIso(dias[0].fecha).getDay() + 6) % 7;
  const celdas = Array.from({ length: desfase }, () => el("div", { className: "cal-dia relleno" }));

  for (const d of dias) {
    const ocupacion = d.reservas / d.cupos;
    const nivel = !d.abierto ? "cerrado" : ocupacion >= 1 ? "lleno" : ocupacion >= 0.5 ? "medio" : "libre";
    const clases = ["cal-dia", nivel];
    if (d.fecha === hoyIso) clases.push("hoy");
    if (d.fecha < hoyIso) clases.push("pasado");

    const celda = el(
      "button",
      { type: "button", className: clases.join(" "), disabled: !d.abierto },
      el("span", { className: "num", textContent: Number(d.fecha.slice(8)) }),
      d.abierto ? el("span", { className: "ocupacion", textContent: `${d.reservas}/${d.cupos} cupos` }) : el("span", { className: "ocupacion", textContent: "Cerrado" }),
      d.abierto ? el("div", { className: "barra" }, el("i", { style: `width:${Math.min(ocupacion, 1) * 100}%` })) : null,
      d.pendientes ? el("span", { className: "marca-pendiente", title: `${d.pendientes} pendiente(s)` }) : null
    );
    celda.setAttribute("aria-label", `${fechaLarga(desdeIso(d.fecha))}: ${d.abierto ? `${d.reservas} de ${d.cupos} cupos` : "cerrado"}`);
    if (d.abierto) celda.addEventListener("click", () => verDia(d.fecha));
    celdas.push(celda);
  }
  $("cal-grilla").replaceChildren(...celdas);
}

function moverMes(delta) {
  estado.mes = new Date(estado.mes.getFullYear(), estado.mes.getMonth() + delta, 1);
  recargar();
}
$("cal-anterior").addEventListener("click", () => moverMes(-1));
$("cal-siguiente").addEventListener("click", () => moverMes(1));
$("cal-hoy").addEventListener("click", () => { estado.mes = new Date(); recargar(); });

// Abre la tabla de reservas filtrada por un día (y opcionalmente un estado)
function verDia(fecha, estadoFiltro = "") {
  $("f-buscar").value = "";
  $("f-desde").value = fecha;
  $("f-hasta").value = fecha;
  $("f-estado").value = estadoFiltro;
  estado.pagina = 1;
  irA("reservas");
}

// ================= Reservas (tabla) =================
async function cargarReservas() {
  const p = new URLSearchParams({ limite: POR_PAGINA, pagina: estado.pagina });
  if ($("f-buscar").value.trim()) p.set("buscar", $("f-buscar").value.trim());
  if ($("f-estado").value) p.set("estado", $("f-estado").value);
  if ($("f-desde").value) p.set("desde", $("f-desde").value);
  if ($("f-hasta").value) p.set("hasta", $("f-hasta").value);

  const lista = await api(`/admin/reservas?${p}`);
  const paginas = Math.max(1, Math.ceil(lista.total / POR_PAGINA));

  $("info-tabla").textContent = `${lista.total} reserva(s) encontradas`;
  $("pag-info").textContent = `Página ${estado.pagina} de ${paginas}`;
  $("pag-anterior").disabled = estado.pagina <= 1;
  $("pag-siguiente").disabled = estado.pagina >= paginas;

  const filas = lista.items.map((r) => {
    const tr = el(
      "tr",
      {},
      el("td", {}, el("code", { textContent: r.codigo })),
      el("td", { textContent: fechaCorta(r.fecha) }),
      el("td", {}, r.nombre, el("small", { textContent: r.correo })),
      el("td", { textContent: r.plan.nombre }),
      el("td", {}, chipEstado(r.estado)),
      el("td", {}, botonesAccion(r))
    );
    tr.addEventListener("click", () => abrirFicha(r));
    return tr;
  });
  $("tabla").replaceChildren(
    ...(filas.length ? filas : [el("tr", {}, el("td", { colSpan: 6, className: "vacio", textContent: "No hay reservas con esos filtros." }))])
  );
}

$("filtros").addEventListener("submit", (e) => {
  e.preventDefault();
  estado.pagina = 1;
  recargar();
});
$("f-limpiar").addEventListener("click", () => {
  $("filtros").reset();
  estado.pagina = 1;
  recargar();
});
$("pag-anterior").addEventListener("click", () => { estado.pagina--; recargar(); });
$("pag-siguiente").addEventListener("click", () => { estado.pagina++; recargar(); });

// ================= Estadísticas =================
const graficos = {};

function colores() {
  const css = getComputedStyle(document.documentElement);
  const v = (n) => css.getPropertyValue(n).trim();
  return {
    texto: v("--suave"),
    borde: v("--borde"),
    primario: v("--primario"),
    acento: v("--acento"),
    planes: [v("--completada"), v("--confirmada"), v("--acento")],
  };
}

function dibujar(id, config) {
  graficos[id]?.destroy(); // evita gráficos duplicados al recargar
  graficos[id] = new Chart($(id), config);
}

async function cargarEstadisticas() {
  const [stats, semanas] = await Promise.all([api("/admin/estadisticas"), api("/admin/ingresos-semanales")]);
  const c = colores();
  Chart.defaults.color = c.texto;
  Chart.defaults.borderColor = c.borde;
  Chart.defaults.font.family = "Inter, system-ui, sans-serif";

  const lunesActual = isoLocal(sumarDias(new Date(), -((new Date().getDay() + 6) % 7)));
  dibujar("g-semanas", {
    data: {
      labels: semanas.map((s) => (s.inicio === lunesActual ? "Esta semana" : fechaCorta(s.inicio).replace(/^\w+\.?,?\s*/, ""))),
      datasets: [
        {
          type: "bar",
          label: "Ingresos (CLP)",
          data: semanas.map((s) => s.ingresos),
          backgroundColor: semanas.map((s) => (s.inicio > lunesActual ? c.borde : c.primario)),
          borderRadius: 6,
          yAxisID: "y",
        },
        {
          type: "line",
          label: "Reservas",
          data: semanas.map((s) => s.reservas),
          borderColor: c.acento,
          backgroundColor: c.acento,
          tension: 0.35,
          yAxisID: "y1",
        },
      ],
    },
    options: {
      responsive: true,
      interaction: { mode: "index", intersect: false },
      plugins: {
        tooltip: { callbacks: { label: (ctx) => (ctx.dataset.yAxisID === "y" ? `Ingresos: ${clp(ctx.raw)}` : `Reservas: ${ctx.raw}`) } },
      },
      scales: {
        y: { beginAtZero: true, ticks: { callback: (v) => `$${v / 1000}k` } },
        y1: { beginAtZero: true, position: "right", grid: { drawOnChartArea: false }, ticks: { precision: 0 } },
      },
    },
  });

  dibujar("g-planes", {
    type: "doughnut",
    data: {
      labels: Object.keys(stats.por_plan),
      datasets: [{ data: Object.values(stats.por_plan), backgroundColor: c.planes, borderWidth: 0 }],
    },
    options: { cutout: "62%", plugins: { legend: { position: "bottom" } } },
  });

  const total = Math.max(stats.total, 1);
  $("barras-estado").replaceChildren(
    ...Object.entries(stats.por_estado).map(([nombre, n]) => {
      const barra = el(
        "div",
        { className: "barra-estado" },
        el("div", { className: "fila" }, el("span", { textContent: NOMBRES_ESTADO[nombre] }), el("strong", { textContent: `${n} · ${Math.round((n / total) * 100)}%` })),
        el("div", { className: "pista" }, el("i", { style: `width:${(n / total) * 100}%` }))
      );
      barra.dataset.estado = nombre;
      return barra;
    })
  );
}

// ================= Inicio =================
if (token.get()) {
  mostrarApp(true);
  irA(location.hash.slice(1) || "hoy");
}
