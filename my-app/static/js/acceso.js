/* Pantalla de acceso a una sala.
   Con lector: espera la tarjeta y el código del teclado físico y muestra el resultado.
   Sin lector: la tarjeta y la clave se escriben a mano (modo de prueba). */
(function () {
  "use strict";

  var raiz = document.querySelector("[data-acceso]");
  if (!raiz) { return; }

  var $ = function (selector) { return raiz.querySelector(selector); };
  var formulario = $("[data-acceso-formulario]");
  var campo = $("[data-acceso-campo]");
  var fila = campo.parentElement;
  var etiqueta = $("[data-acceso-etiqueta]");
  var paso = $("[data-acceso-paso]");
  var mensaje = $("[data-acceso-mensaje]");
  var cuenta = $("[data-acceso-cuenta]");
  var enviar = $("[data-acceso-enviar]");
  var pedir = $("[data-acceso-pedir]");
  var cancelar = $("[data-acceso-cancelar]");
  var reintentar = $("[data-acceso-reintentar]");
  var digitos = $("[data-acceso-digitos]");

  var idArea = parseInt(raiz.getAttribute("data-area"), 10);
  var longitudes = raiz.getAttribute("data-longitudes").split(",").map(Number);
  var modo = raiz.getAttribute("data-modo") || "2FA_TOTP";      // 1FA | 2FA_TOTP | 2FA_ADMIN
  var conLector = raiz.getAttribute("data-con-lector") === "1";
  var pasos = modo === "1FA" ? 1 : 2;
  var url = function (nombre) { return raiz.getAttribute("data-url-" + nombre); };

  // --- piezas comunes ---
  function aviso(texto, tipo) {
    mensaje.textContent = texto || "";
    mensaje.className = "acceso__mensaje" + (tipo && tipo !== "info" ? " acceso__mensaje--" + tipo : "");
  }

  function mostrar(elemento, visible) { elemento.classList.toggle("oculto", !visible); }

  function titulo(numero, texto) {
    paso.textContent = numero ? "Paso " + numero + " de " + pasos : texto;
    etiqueta.textContent = numero ? texto : "";
  }

  function puedePedirClave(codigo) {
    return modo === "2FA_ADMIN" && ["SIN_CLAVE", "EXPIRADA", "USADA", "BLOQUEADA"].indexOf(codigo) !== -1;
  }

  // Enciende el foco el tiempo que indica el servidor y luego lo apaga.
  function encender(segundos, alTerminar) {
    mostrar(fila, false);
    mostrar(digitos, false);
    mostrar(cancelar, false);
    mostrar(pedir, false);
    raiz.classList.add("acceso--encendido");
    titulo(0, "Acceso concedido");
    etiqueta.textContent = "Puede ingresar";
    aviso("", "");
    mostrar(cuenta, true);
    if (window.TTNotificaciones) { window.TTNotificaciones.cargar(); }
    var restante = segundos;
    cuenta.textContent = window.TT.formatoTiempo(restante);
    var reloj = window.setInterval(function () {
      restante -= 1;
      cuenta.textContent = window.TT.formatoTiempo(restante);
      if (restante <= 0) {
        window.clearInterval(reloj);
        raiz.classList.remove("acceso--encendido");
        mostrar(cuenta, false);
        aviso("Tiempo de acceso terminado.", "");
        alTerminar();
      }
    }, 1000);
  }

  pedir.addEventListener("click", function () {
    pedir.disabled = true;
    window.TT.post(url("solicitar")).then(function (r) {
      aviso(r.ok ? r.mensaje : r.error, r.ok ? "exito" : "error");
      if (r.ok || r.estadoHttp === 429) { mostrar(pedir, false); }
      if (window.TTNotificaciones) { window.TTNotificaciones.cargar(); }
    }).finally(function () { pedir.disabled = false; });
  });

  // =====================================================================
  //  Con lector físico
  // =====================================================================
  var consulta = null;

  function detenerConsulta() {
    if (consulta) { window.clearInterval(consulta); consulta = null; }
  }

  function pintarDigitos(cantidad) {
    var puntos = digitos.children;
    for (var i = 0; i < puntos.length; i++) { puntos[i].classList.toggle("lleno", i < cantidad); }
  }

  function terminado(texto, tipo, codigo) {
    detenerConsulta();
    mostrar(digitos, false);
    mostrar(cancelar, false);
    mostrar(cuenta, false);
    titulo(0, "Acceso no concedido");
    aviso(texto, tipo || "error");
    mostrar(pedir, puedePedirClave(codigo));
    mostrar(reintentar, true);
    reintentar.focus();
  }

  function pintar(e) {
    if (e.fase === "TARJETA" || e.fase === "CODIGO") {
      var esCodigo = e.fase === "CODIGO";
      titulo(esCodigo ? 2 : 1, esCodigo
        ? (modo === "2FA_TOTP" ? "Escriba el código de su autenticador" : "Escriba la clave del administrador")
        : "Acerque su tarjeta al lector");
      aviso(e.mensaje, e.tipo);
      mostrar(digitos, esCodigo);
      pintarDigitos(e.digitos);
      mostrar(cuenta, true);
      cuenta.textContent = window.TT.formatoTiempo(e.restante);
    } else if (e.fase === "CONCEDIDO") {
      detenerConsulta();
      encender(e.segundos, listoParaOtro);
    } else if (e.fase === "NINGUNO") {
      terminado("El ingreso ya no está activo.", "info");
    } else {
      terminado(e.mensaje, e.fase === "CANCELADO" ? "info" : "error", e.codigo);
    }
  }

  function consultar() {
    fetch(url("estado"), { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) {
        if (r.status === 401) { window.location.assign("/login"); return null; }
        return r.ok ? r.json() : null;
      })
      .then(function (e) { if (e) { pintar(e); } })
      .catch(function () { aviso("Sin conexión con el servidor.", "error"); });
  }

  function iniciarConLector() {
    mostrar(reintentar, false);
    mostrar(pedir, false);
    titulo(1, "Acerque su tarjeta al lector");
    aviso("Preparando el lector…", "");
    window.TT.post(url("iniciar"), { id_area: idArea }).then(function (r) {
      if (!r.ok) { terminado(r.error || "El lector no está disponible."); return; }
      mostrar(cancelar, true);
      consultar();
      consulta = window.setInterval(consultar, 700);
    });
  }

  function listoParaOtro() {
    titulo(0, "");
    mostrar(reintentar, true);
    reintentar.textContent = "Ingresar de nuevo";
  }

  // =====================================================================
  //  Sin lector: tarjeta y clave escritas a mano
  // =====================================================================
  var estado = "tarjeta";
  var tarjeta = "";
  var ocupado = false;

  function pasoTarjeta() {
    estado = "tarjeta";
    tarjeta = "";
    titulo(1, "Código de tarjeta");
    campo.type = "text";
    campo.value = "";
    campo.maxLength = Math.max.apply(null, longitudes);
    campo.placeholder = "Escriba su tarjeta";
    campo.setAttribute("inputmode", "text");
    mostrar(fila, true);
    mostrar(cuenta, false);
    mostrar(pedir, false);
    campo.focus();
  }

  function pasoClave() {
    estado = "clave";
    titulo(2, modo === "2FA_TOTP" ? "Código de su autenticador" : "Clave de acceso");
    campo.type = "password";
    campo.value = "";
    campo.maxLength = 4;
    campo.placeholder = "4 dígitos";
    campo.setAttribute("inputmode", "numeric");
    campo.focus();
  }

  function rechazo(r) {
    if (r.codigo === "INCORRECTA") {
      var n = r.intentos_restantes;
      aviso(r.error + " Le " + (n === 1 ? "queda 1 intento." : "quedan " + n + " intentos."), "error");
      campo.value = "";
      campo.focus();
      return;
    }
    aviso(r.error || "No se pudo validar.", "error");
    if (r.codigo === "SIN_ACCESO" || r.codigo === "TARJETA") { pasoTarjeta(); aviso(r.error, "error"); return; }
    campo.value = "";
    mostrar(pedir, puedePedirClave(r.codigo));
    if (modo === "2FA_TOTP" && r.codigo === "BLOQUEADA") { pasoTarjeta(); aviso(r.error, "error"); }
  }

  function validarLocal() {
    if (estado === "tarjeta") {
      var valor = window.TT.filtros.hex(campo.value);
      campo.value = valor;
      if (longitudes.indexOf(valor.length) === -1) {
        aviso("El código de tarjeta tiene " + longitudes.join(" o ") + " caracteres (0-9, A-F).", "error");
        return null;
      }
      return valor;
    }
    var clave = window.TT.filtros.clave(campo.value);
    if (clave.length !== 4) { aviso("La clave tiene 4 dígitos.", "error"); return null; }
    return clave;
  }

  formulario.addEventListener("submit", function (e) {
    e.preventDefault();
    if (conLector || ocupado || estado === "abierto") { return; }
    var valor = validarLocal();
    if (valor === null) { campo.focus(); return; }
    ocupado = true;
    enviar.disabled = true;
    var peticion = estado === "tarjeta"
      ? window.TT.post(url("tarjeta"), { id_area: idArea, tarjeta: valor })
      : window.TT.post(url("clave"), { id_area: idArea, tarjeta: tarjeta, clave: valor });
    peticion.then(function (r) {
      if (r.ok && r.segundos) {
        estado = "abierto";
        encender(r.segundos, pasoTarjeta);
      } else if (r.ok) {
        tarjeta = valor;
        aviso("Tarjeta correcta.", "exito");
        pasoClave();
      } else {
        rechazo(r);
      }
    }).finally(function () {
      ocupado = false;
      enviar.disabled = false;
    });
  });

  campo.addEventListener("input", function () {
    var filtro = estado === "clave" ? window.TT.filtros.clave : window.TT.filtros.hex;
    var limpio = filtro(campo.value);
    if (limpio !== campo.value) { campo.value = limpio; }
  });

  // =====================================================================
  //  Arranque
  // =====================================================================
  if (conLector) {
    cancelar.addEventListener("click", function () {
      window.TT.post(url("cancelar")).then(consultar);
    });
    reintentar.addEventListener("click", function () {
      reintentar.textContent = "Intentar de nuevo";
      iniciarConLector();
    });
    // Si sale de la página, el lector queda libre para otro usuario.
    window.addEventListener("pagehide", function () {
      if (consulta) { window.TT.post(url("cancelar")); }
    });
    iniciarConLector();
  } else {
    pasoTarjeta();
  }
})();
