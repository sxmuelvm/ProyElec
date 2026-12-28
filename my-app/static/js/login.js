/* Pantalla de inicio de sesión: red de nodos animada en el lado de la marca.
   No interviene en el formulario ni envía datos. */
(function () {
  "use strict";
  /* ---- Enter en la cédula pasa a la contraseña; Enter en la contraseña inicia sesión ----
     Solo ayuda visual: el servidor vuelve a validar todo. */
  var formulario = document.querySelector("form[data-login]");
  if (formulario) {
    var cedula = formulario.querySelector("#cedula");
    var clave = formulario.querySelector("#password");

    var marcar = function (campo, idError, mensaje) {
      var error = document.getElementById(idError);
      campo.setAttribute("aria-invalid", mensaje ? "true" : "false");
      if (error) { error.textContent = mensaje || ""; error.classList.toggle("oculto", !mensaje); }
    };
    var revisarCedula = function () {
      var valor = cedula.value.trim();
      var mensaje = !valor ? "Ingrese su cédula." : (/^\d{10}$/.test(valor) ? "" : "La cédula debe tener 10 dígitos.");
      marcar(cedula, "error-cedula", mensaje);
      return !mensaje;
    };
    var revisarClave = function () {
      var mensaje = clave.value ? "" : "Ingrese su contraseña.";
      marcar(clave, "error-password", mensaje);
      return !mensaje;
    };

    cedula.addEventListener("keydown", function (evento) {
      if (evento.key !== "Enter") { return; }
      evento.preventDefault();
      if (revisarCedula()) { clave.focus(); }
    });
    cedula.addEventListener("input", function () { if (cedula.getAttribute("aria-invalid") === "true") { revisarCedula(); } });
    clave.addEventListener("input", function () { if (clave.getAttribute("aria-invalid") === "true") { revisarClave(); } });

    /* Se ejecuta antes que el estado "Verificando…" para no bloquear el botón si falta un dato. */
    document.addEventListener("submit", function (evento) {
      if (evento.target !== formulario) { return; }
      var cedulaBien = revisarCedula();
      var claveBien = revisarClave();
      if (cedulaBien && claveBien) { return; }
      evento.preventDefault();
      evento.stopImmediatePropagation();
      (cedulaBien ? clave : cedula).focus();
    }, true);
  }

  var quieto = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- Red de nodos en movimiento lento ---- */
  var lienzo = document.querySelector("[data-red]");
  if (!lienzo || !lienzo.getContext) { return; }
  var ctx = lienzo.getContext("2d");
  var nodos = [];
  var ancho = 0, alto = 0, escala = 1;

  function medir() {
    var caja = lienzo.getBoundingClientRect();
    if (!caja.width) { return false; }
    escala = Math.min(window.devicePixelRatio || 1, 2);
    ancho = caja.width; alto = caja.height;
    lienzo.width = ancho * escala; lienzo.height = alto * escala;
    ctx.setTransform(escala, 0, 0, escala, 0, 0);
    var total = Math.round(ancho * alto / 16000);
    nodos = [];
    for (var i = 0; i < total; i++) {
      nodos.push({ x: Math.random() * ancho, y: Math.random() * alto, vx: (Math.random() - 0.5) * 0.18, vy: (Math.random() - 0.5) * 0.18, r: Math.random() * 1.4 + 0.6 });
    }
    return true;
  }

  function dibujar() {
    ctx.clearRect(0, 0, ancho, alto);
    for (var i = 0; i < nodos.length; i++) {
      var a = nodos[i];
      for (var j = i + 1; j < nodos.length; j++) {
        var b = nodos[j], dx = a.x - b.x, dy = a.y - b.y, d = dx * dx + dy * dy;
        if (d < 15000) {
          ctx.strokeStyle = "rgba(92, 207, 188," + (0.16 * (1 - d / 15000)).toFixed(3) + ")";
          ctx.lineWidth = 1;
          ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
        }
      }
      ctx.fillStyle = "rgba(255, 255, 255, 0.45)";
      ctx.beginPath(); ctx.arc(a.x, a.y, a.r, 0, Math.PI * 2); ctx.fill();
    }
  }

  function mover() {
    nodos.forEach(function (n) {
      n.x += n.vx; n.y += n.vy;
      if (n.x < 0 || n.x > ancho) { n.vx *= -1; }
      if (n.y < 0 || n.y > alto) { n.vy *= -1; }
    });
    dibujar();
    if (!document.hidden) { window.requestAnimationFrame(mover); }
  }

  if (!medir()) { return; }
  if (quieto) { dibujar(); }
  else {
    window.requestAnimationFrame(mover);
    document.addEventListener("visibilitychange", function () { if (!document.hidden) { window.requestAnimationFrame(mover); } });
  }
  var espera;
  window.addEventListener("resize", function () {
    clearTimeout(espera);
    espera = setTimeout(function () { if (medir() && quieto) { dibujar(); } }, 150);
  });
})();
