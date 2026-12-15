/* Centro de notificaciones: consulta la API cada 15 s y muestra
   al administrador las solicitudes de clave y al usuario su clave vigente. */
(function () {
  "use strict";

  var raiz = document.querySelector("[data-notificaciones]");
  if (!raiz) { return; }

  var boton = raiz.querySelector("[data-notificaciones-boton]");
  var panel = raiz.querySelector("[data-notificaciones-panel]");
  var lista = raiz.querySelector("[data-notificaciones-lista]");
  var contador = raiz.querySelector("[data-notificaciones-contador]");
  var esAdmin = raiz.getAttribute("data-rol") === "admin";
  var relojClave = null;
  var botonPedir = document.querySelector("[data-pedir-clave]");

  function crear(etiqueta, clase, texto) {
    var el = document.createElement(etiqueta);
    if (clase) { el.className = clase; }
    if (texto !== undefined) { el.textContent = texto; }
    return el;
  }

  function vacio(texto) { return crear("p", "notificaciones__vacio", texto); }

  function pintarAdmin(datos) {
    var nodos = [];
    if (!datos.solicitudes.length) { return [vacio("No hay solicitudes pendientes.")]; }
    datos.solicitudes.forEach(function (s) {
      var enlace = crear("a", "notificacion");
      enlace.href = raiz.getAttribute("data-generar") + "?id=" + encodeURIComponent(s.id_usuario);
      enlace.appendChild(crear("strong", "", s.nombre));
      enlace.appendChild(crear("span", "", "Pidió una clave nueva · " + s.cedula));
      enlace.appendChild(crear("span", "notificacion__fecha", s.fecha));
      nodos.push(enlace);
    });
    return nodos;
  }

  function pintarUsuario(datos) {
    var nodos = [];
    if (relojClave) { window.clearInterval(relojClave); relojClave = null; }
    var c = datos.clave;
    if (c && c.estado === "Vigente") {
      var caja = crear("div", "notificacion notificacion--clave");
      caja.appendChild(crear("span", "", "Su clave de acceso"));
      caja.appendChild(crear("span", "notificacion__clave", c.valor));
      var tiempo = crear("span", "notificacion__fecha");
      var restante = c.segundos;
      var actualizar = function () { tiempo.textContent = "Vence a las " + c.vence + " · quedan " + window.TT.formatoTiempo(restante); };
      actualizar();
      relojClave = window.setInterval(function () {
        restante -= 1;
        actualizar();
        if (restante <= 0) { window.clearInterval(relojClave); cargar(); }
      }, 1000);
      caja.appendChild(tiempo);
      nodos.push(caja);
    } else {
      var aviso = crear("div", "notificacion");
      var estados = { Expirada: "Clave expirada", Usada: "Su última clave ya fue usada", Bloqueada: "Clave bloqueada por intentos" };
      aviso.appendChild(crear("strong", "", c ? estados[c.estado] : "No tiene una clave vigente"));
      aviso.appendChild(crear("span", "notificacion__fecha", datos.solicitud_pendiente
        ? "Solicitud enviada. Espere a que el administrador genere su clave."
        : "Use el botón Pedir nueva clave de la barra superior."));
      nodos.push(aviso);
    }
    datos.eventos.forEach(function (e) {
      var item = crear("div", "notificacion");
      item.appendChild(crear("span", "", e.texto));
      item.appendChild(crear("span", "notificacion__fecha", e.fecha));
      nodos.push(item);
    });
    return nodos;
  }

  function actualizarBotonPedir(datos) {
    if (!botonPedir) { return; }
    botonPedir.disabled = !datos.puede_pedir;
    botonPedir.title = datos.puede_pedir ? "Pedir una clave nueva al administrador" : datos.motivo_no_pedir;
  }

  function aviso(texto, tipo) {
    var caja = crear("div", "toast toast--" + tipo, texto);
    caja.setAttribute("role", "status");
    document.body.appendChild(caja);
    window.setTimeout(function () { caja.remove(); }, 4000);
  }

  if (botonPedir) {
    botonPedir.addEventListener("click", function () {
      botonPedir.disabled = true;
      window.TT.post(botonPedir.getAttribute("data-url")).then(function (r) {
        aviso(r.ok ? r.mensaje : r.error, r.ok ? "exito" : "error");
        cargar();
      });
    });
  }

  function pintar(datos) {
    if (!esAdmin) { actualizarBotonPedir(datos); }
    var nodos = esAdmin ? pintarAdmin(datos) : pintarUsuario(datos);
    lista.replaceChildren.apply(lista, nodos);
    contador.textContent = datos.total > 9 ? "9+" : String(datos.total);
    contador.classList.toggle("oculto", !datos.total);
  }

  function cargar() {
    fetch(raiz.getAttribute("data-url"), { credentials: "same-origin", headers: { "Accept": "application/json" } })
      .then(function (r) {
        if (r.status === 401) { window.location.assign("/login"); return null; }
        return r.ok ? r.json() : null;
      })
      .then(function (datos) { if (datos) { pintar(datos); } })
      .catch(function () { /* sin conexión: se reintenta en la próxima consulta */ });
  }

  function abrir(estado) {
    panel.classList.toggle("oculto", !estado);
    boton.setAttribute("aria-expanded", String(estado));
    if (estado) { cargar(); }
  }

  boton.addEventListener("click", function (e) {
    e.stopPropagation();
    abrir(panel.classList.contains("oculto"));
  });
  document.addEventListener("click", function (e) {
    if (!raiz.contains(e.target)) { abrir(false); }
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && !panel.classList.contains("oculto")) { abrir(false); boton.focus(); }
  });

  cargar();
  window.setInterval(cargar, 15000);
  window.TTNotificaciones = { cargar: cargar };
})();
