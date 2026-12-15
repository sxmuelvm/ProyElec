/* Formulario de usuarios: "Leer con el lector" (modo CREAR).
   Pone el lector en modo registro, espera la tarjeta y escribe su UID en el campo. */
(function () {
  "use strict";

  var boton = document.querySelector("[data-lector-leer]");
  if (!boton) { return; }
  var campo = document.getElementById("codigo_tarjeta");
  var mensaje = document.querySelector("[data-lector-mensaje]");
  var textoOriginal = mensaje ? mensaje.textContent : "";
  var reloj = null;

  function decir(texto) { if (mensaje) { mensaje.textContent = texto; } }

  function terminar(texto) {
    if (reloj) { window.clearInterval(reloj); reloj = null; }
    boton.disabled = false;
    boton.removeAttribute("aria-busy");
    decir(texto || textoOriginal);
  }

  function revisar() {
    fetch(boton.getAttribute("data-url-captura"), { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (r) {
        if (r.uid) {
          campo.value = r.uid;
          campo.dispatchEvent(new Event("input", { bubbles: true }));
          terminar("Tarjeta leída: " + r.uid + ". Revise los datos y guarde el usuario.");
          campo.focus();
        } else if (!r.esperando) {
          terminar("No se acercó ninguna tarjeta. Intente de nuevo.");
        } else {
          decir("Acerque la tarjeta al lector… (" + r.segundos + " s)");
        }
      })
      .catch(function () { terminar("Sin conexión con el servidor."); });
  }

  boton.addEventListener("click", function () {
    boton.disabled = true;
    boton.setAttribute("aria-busy", "true");
    window.TT.post(boton.getAttribute("data-url-crear")).then(function (r) {
      if (!r.ok) { terminar(r.error || "El lector no está disponible."); return; }
      decir("Acerque la tarjeta al lector… (" + r.segundos + " s)");
      reloj = window.setInterval(revisar, 1000);
    });
  });

  // Si se sale de la página mientras espera, el lector vuelve al modo normal
  // (de todos modos el modo registro se cancela solo a los 30 s).
  window.addEventListener("pagehide", function () {
    if (reloj) { window.TT.post(boton.getAttribute("data-url-cancelar")); }
  });
})();
