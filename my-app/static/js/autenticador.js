/* Autenticador de TecnoTech: guarda la llave en el teléfono y calcula el código sin internet.
   SHA-1 está escrito aquí para que funcione también sin HTTPS. */
(function () {
  "use strict";

  var raiz = document.querySelector("[data-autenticador]");
  if (!raiz) { return; }

  var DIGITOS = parseInt(raiz.getAttribute("data-digitos"), 10) || 4;
  var INTERVALO = parseInt(raiz.getAttribute("data-intervalo"), 10) || 120;
  var CLAVE_ALMACEN = "tecnotech.autenticador.v1";

  /* --- SHA-1 y HMAC --- */
  function rotl(x, n) { return (x << n) | (x >>> (32 - n)); }

  function sha1(bytes) {
    var ml = bytes.length * 8;
    var con = bytes.slice();
    con.push(0x80);
    while (con.length % 64 !== 56) { con.push(0); }
    for (var i = 7; i >= 0; i--) { con.push(i >= 4 ? 0 : (ml >>> (i * 8)) & 0xff); }
    var h0 = 0x67452301, h1 = 0xEFCDAB89, h2 = 0x98BADCFE, h3 = 0x10325476, h4 = 0xC3D2E1F0;
    var w = new Array(80);
    for (var bloque = 0; bloque < con.length; bloque += 64) {
      for (var t = 0; t < 16; t++) {
        w[t] = (con[bloque + t * 4] << 24) | (con[bloque + t * 4 + 1] << 16) |
               (con[bloque + t * 4 + 2] << 8) | con[bloque + t * 4 + 3];
      }
      for (t = 16; t < 80; t++) { w[t] = rotl(w[t - 3] ^ w[t - 8] ^ w[t - 14] ^ w[t - 16], 1); }
      var a = h0, b = h1, c = h2, d = h3, e = h4;
      for (t = 0; t < 80; t++) {
        var f, k;
        if (t < 20) { f = (b & c) | (~b & d); k = 0x5A827999; }
        else if (t < 40) { f = b ^ c ^ d; k = 0x6ED9EBA1; }
        else if (t < 60) { f = (b & c) | (b & d) | (c & d); k = 0x8F1BBCDC; }
        else { f = b ^ c ^ d; k = 0xCA62C1D6; }
        var temp = (rotl(a, 5) + f + e + k + w[t]) | 0;
        e = d; d = c; c = rotl(b, 30); b = a; a = temp;
      }
      h0 = (h0 + a) | 0; h1 = (h1 + b) | 0; h2 = (h2 + c) | 0; h3 = (h3 + d) | 0; h4 = (h4 + e) | 0;
    }
    var salida = [];
    [h0, h1, h2, h3, h4].forEach(function (h) {
      salida.push((h >>> 24) & 0xff, (h >>> 16) & 0xff, (h >>> 8) & 0xff, h & 0xff);
    });
    return salida;
  }

  function hmacSha1(llave, mensaje) {
    if (llave.length > 64) { llave = sha1(llave); }
    var relleno = llave.slice();
    while (relleno.length < 64) { relleno.push(0); }
    var interno = relleno.map(function (x) { return x ^ 0x36; });
    var externo = relleno.map(function (x) { return x ^ 0x5c; });
    return sha1(externo.concat(sha1(interno.concat(mensaje))));
  }

  /* --- TOTP --- */
  var ALFABETO = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

  function base32(texto) {
    var limpio = texto.toUpperCase().replace(/[^A-Z2-7]/g, "");
    var bits = 0, valor = 0, salida = [];
    for (var i = 0; i < limpio.length; i++) {
      valor = (valor << 5) | ALFABETO.indexOf(limpio[i]);
      bits += 5;
      if (bits >= 8) { salida.push((valor >>> (bits - 8)) & 0xff); bits -= 8; }
    }
    return salida;
  }

  function codigoTotp(secreto, ahora) {
    var paso = Math.floor(ahora / 1000 / INTERVALO);
    var mensaje = [0, 0, 0, 0, 0, 0, 0, 0];
    for (var i = 7; i >= 0; i--) { mensaje[i] = paso & 0xff; paso = Math.floor(paso / 256); }
    var h = hmacSha1(base32(secreto), mensaje);
    var desplazamiento = h[19] & 0x0f;
    var binario = ((h[desplazamiento] & 0x7f) << 24) | (h[desplazamiento + 1] << 16) |
                  (h[desplazamiento + 2] << 8) | h[desplazamiento + 3];
    return String(binario % Math.pow(10, DIGITOS)).padStart(DIGITOS, "0");
  }
  window.TTTotp = { codigo: codigoTotp };          // usado en las pruebas

  /* --- almacenamiento --- */
  function leer() {
    try { return JSON.parse(window.localStorage.getItem(CLAVE_ALMACEN)) || []; }
    catch (e) { return []; }
  }
  function escribir(cuentas) {
    try { window.localStorage.setItem(CLAVE_ALMACEN, JSON.stringify(cuentas)); return true; }
    catch (e) { return false; }
  }
  function agregar(cuenta) {
    var cuentas = leer().filter(function (c) { return c.cedula !== cuenta.cedula; });
    cuentas.push(cuenta);
    return escribir(cuentas);
  }

  /* --- pantalla --- */
  var lista = raiz.querySelector("[data-lista]");
  var plantilla = raiz.querySelector("[data-plantilla-cuenta]");
  var vacio = raiz.querySelector("[data-vacio]");
  var seccionCuentas = raiz.querySelector("[data-cuentas]");
  var tarjetas = [];

  function pintar() {
    var cuentas = leer();
    lista.textContent = "";
    tarjetas = [];
    vacio.classList.toggle("oculto", cuentas.length > 0);
    seccionCuentas.classList.toggle("oculto", cuentas.length === 0);
    cuentas.forEach(function (cuenta) {
      var nodo = plantilla.content.firstElementChild.cloneNode(true);
      nodo.querySelector("[data-nombre]").textContent = cuenta.nombre || "Usuario";
      nodo.querySelector("[data-cedula]").textContent = cuenta.cedula;
      nodo.querySelector("[data-quitar]").addEventListener("click", function () {
        if (window.confirm("¿Quitar la llave de " + (cuenta.nombre || cuenta.cedula) + " de este teléfono?")) {
          escribir(leer().filter(function (c) { return c.cedula !== cuenta.cedula; }));
          pintar();
        }
      });
      lista.appendChild(nodo);
      tarjetas.push({ cuenta: cuenta, nodo: nodo });
    });
    actualizar();
  }

  function actualizar() {
    var ahora = Date.now();
    var restante = INTERVALO - Math.floor(ahora / 1000) % INTERVALO;
    tarjetas.forEach(function (t) {
      t.nodo.querySelector("[data-codigo]").textContent = codigoTotp(t.cuenta.secreto, ahora);
      t.nodo.querySelector("[data-barra]").style.width = (restante * 100 / INTERVALO) + "%";
      t.nodo.querySelector("[data-restante]").textContent = "Cambia en " + window.TT.formatoTiempo(restante);
      t.nodo.classList.toggle("autenticador__cuenta--final", restante <= 10);
    });
  }

  /* --- activación desde el código QR: #t=TICKET --- */
  var secciones = {
    activar: raiz.querySelector("[data-activar]"),
    confirmar: raiz.querySelector("[data-confirmar]")
  };
  var ticket = "";
  var pendiente = null;              // llave recibida, aún sin confirmar
  var relojNuevo = null;

  function mostrarPaso(nombre) {
    secciones.activar.classList.toggle("oculto", nombre !== "activar");
    secciones.confirmar.classList.toggle("oculto", nombre !== "confirmar");
    if (nombre) {
      vacio.classList.add("oculto");
      seccionCuentas.classList.add("oculto");
    }
  }

  function error(selector, texto) {
    var p = raiz.querySelector(selector);
    p.textContent = texto || "";
    p.classList.toggle("oculto", !texto);
  }

  function leerTicket() {
    if (!window.location.hash || window.location.hash.length < 3) { return ""; }
    var valor = new URLSearchParams(window.location.hash.slice(1)).get("t") || "";
    // El ticket no debe quedar en la barra de direcciones ni en el historial
    window.history.replaceState(null, "", window.location.pathname);
    return valor.slice(0, 100);
  }

  raiz.querySelector("[data-form-activar]").addEventListener("submit", function (e) {
    e.preventDefault();
    var formulario = e.target;
    var cedula = formulario.querySelector("#cedula").value.replace(/\D/g, "");
    var password = formulario.querySelector("#password").value;
    if (cedula.length !== 10 || !password) {
      error("[data-error-activar]", "Escriba su cédula (10 dígitos) y su contraseña.");
      return;
    }
    error("[data-error-activar]", "");
    var boton = formulario.querySelector("button[type=submit]");
    boton.disabled = true;
    window.TT.post("/autenticador/activar", { ticket: ticket, cedula: cedula, password: password })
      .then(function (r) {
        if (!r.ok) { error("[data-error-activar]", r.error); return; }
        formulario.reset();
        pendiente = { secreto: r.secreto, cedula: r.cedula, nombre: r.nombre };
        mostrarPaso("confirmar");
        var pintarNuevo = function () {
          raiz.querySelector("[data-codigo-nuevo]").textContent = codigoTotp(pendiente.secreto, Date.now());
        };
        pintarNuevo();
        relojNuevo = window.setInterval(pintarNuevo, 1000);
        raiz.querySelector("#codigo").focus();
      })
      .finally(function () { boton.disabled = false; });
  });

  raiz.querySelector("[data-form-confirmar]").addEventListener("submit", function (e) {
    e.preventDefault();
    var campo = e.target.querySelector("#codigo");
    if (!/^\d{4}$/.test(campo.value)) {
      error("[data-error-confirmar]", "El código tiene 4 dígitos.");
      return;
    }
    var boton = e.target.querySelector("button[type=submit]");
    boton.disabled = true;
    window.TT.post("/autenticador/confirmar", { ticket: ticket, codigo: campo.value })
      .then(function (r) {
        if (!r.ok) { error("[data-error-confirmar]", r.error); campo.value = ""; return; }
        window.clearInterval(relojNuevo);
        agregar(pendiente);                  // recién confirmada se guarda en el teléfono
        pendiente = null;
        ticket = "";
        mostrarPaso(null);
        pintar();
      })
      .finally(function () { boton.disabled = false; });
  });

  ticket = leerTicket();
  pintar();
  if (ticket) { mostrarPaso("activar"); }
  window.setInterval(actualizar, 1000);
})();
