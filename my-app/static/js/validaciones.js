/* Utilidades compartidas: peticiones con CSRF, filtros de campos, confirmaciones,
   menú móvil y cuentas regresivas. Solo ayuda visual: el servidor valida de nuevo. */
(function () {
  "use strict";

  var meta = document.querySelector('meta[name="csrf-token"]');
  var csrf = meta ? meta.getAttribute("content") : "";

  function formatoTiempo(segundos) {
    var s = Math.max(0, Math.floor(segundos));
    return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
  }

  function post(url, datos) {
    return fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "Accept": "application/json", "X-CSRF-Token": csrf },
      body: JSON.stringify(datos || {})
    }).then(function (respuesta) {
      if (respuesta.status === 401) { window.location.assign("/login"); }
      return respuesta.json().catch(function () { return {}; }).then(function (cuerpo) {
        cuerpo.estadoHttp = respuesta.status;
        return cuerpo;
      });
    }).catch(function () {
      return { ok: false, error: "Sin conexión con el servidor. Intente de nuevo." };
    });
  }

  window.TT = { post: post, formatoTiempo: formatoTiempo };

  /* ---- Filtros de escritura ---- */
  var filtros = {
    digitos: function (v) { return v.replace(/\D/g, ""); },
    hex: function (v) { return v.toUpperCase().replace(/[^0-9A-F]/g, ""); },
    clave: function (v) { return v.replace(/\D/g, ""); },
    letras: function (v) { return v.replace(/[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ' ]/g, ""); },
    busqueda: function (v) {
      return /^\s*\d/.test(v) ? v.replace(/\D/g, "").slice(0, 10) : v.replace(/[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ' ]/g, "");
    }
  };
  window.TT.filtros = filtros;

  document.addEventListener("input", function (evento) {
    var campo = evento.target;
    var filtro = campo.getAttribute && filtros[campo.getAttribute("data-filtro")];
    if (!filtro) { return; }
    var limpio = filtro(campo.value);
    if (limpio !== campo.value) { campo.value = limpio; }
  });

  /* ---- Confirmación de acciones destructivas ---- */
  document.addEventListener("submit", function (evento) {
    var formulario = evento.target;
    var texto = formulario.getAttribute("data-confirmar");
    if (texto && !window.confirm(texto)) { evento.preventDefault(); return; }
    var boton = formulario.querySelector('button[type="submit"]');
    if (boton && !formulario.hasAttribute("data-acceso-formulario")) {
      window.setTimeout(function () { boton.disabled = true; }, 0);
    }
  });

  /* ---- Menú móvil ---- */
  var botonMenu = document.querySelector("[data-menu-boton]");
  var menu = document.getElementById("menu");
  var velo = document.querySelector("[data-velo]");
  function abrirMenu(abrir) {
    if (!menu || !botonMenu) { return; }
    menu.classList.toggle("menu--abierto", abrir);
    velo.classList.toggle("oculto", !abrir);
    botonMenu.setAttribute("aria-expanded", String(abrir));
    if (abrir) { var primero = menu.querySelector("a, button"); if (primero) { primero.focus(); } }
    else { botonMenu.focus(); }
  }
  if (botonMenu) {
    botonMenu.addEventListener("click", function () { abrirMenu(!menu.classList.contains("menu--abierto")); });
    velo.addEventListener("click", function () { abrirMenu(false); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && menu.classList.contains("menu--abierto")) { abrirMenu(false); }
    });
  }

  /* ---- Ojito: muestra u oculta la contraseña ---- */
  document.querySelectorAll("[data-ver-clave]").forEach(function (boton) {
    var campo = boton.parentElement.querySelector("input");
    boton.addEventListener("click", function () {
      var mostrar = campo.type === "password";
      campo.type = mostrar ? "text" : "password";
      boton.setAttribute("aria-pressed", String(mostrar));
      boton.setAttribute("aria-label", mostrar ? "Ocultar contraseña" : "Mostrar contraseña");
      campo.focus();
    });
  });

  /* ---- Ventana de aviso: se abre como modal sobre la página ---- */
  var modal = document.querySelector("dialog[data-modal]");
  if (modal && typeof modal.showModal === "function") {
    modal.close();
    modal.showModal();
  }

  /* ---- Cuenta regresiva de la clave (pantalla del administrador) ---- */
  document.querySelectorAll("[data-cuenta]").forEach(function (elemento) {
    var restante = parseInt(elemento.getAttribute("data-cuenta"), 10) || 0;
    var tarjeta = elemento.closest("[data-clave-admin]");
    var insignia = tarjeta ? tarjeta.querySelector("[data-cuenta-estado]") : null;
    elemento.textContent = formatoTiempo(restante);
    var reloj = window.setInterval(function () {
      restante -= 1;
      elemento.textContent = formatoTiempo(restante);
      if (restante <= 0) {
        window.clearInterval(reloj);
        if (tarjeta) { tarjeta.classList.add("clave--inactiva"); }
        if (insignia) { insignia.textContent = "Expirada"; insignia.className = "insignia insignia--expirada"; }
      }
    }, 1000);
  });
})();
