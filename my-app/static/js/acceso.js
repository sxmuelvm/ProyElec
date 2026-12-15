/* Pantalla de acceso: un solo campo que pasa de "código de tarjeta" a "clave".
   Acceso correcto: la luz se enciende el tiempo indicado por el servidor y luego se apaga. */
(function () {
  "use strict";

  var raiz = document.querySelector("[data-acceso]");
  if (!raiz) { return; }

  var formulario = raiz.querySelector("[data-acceso-formulario]");
  var campo = raiz.querySelector("[data-acceso-campo]");
  var etiqueta = raiz.querySelector("[data-acceso-etiqueta]");
  var paso = raiz.querySelector("[data-acceso-paso]");
  var mensaje = raiz.querySelector("[data-acceso-mensaje]");
  var cuenta = raiz.querySelector("[data-acceso-cuenta]");
  var enviar = raiz.querySelector("[data-acceso-enviar]");
  var pedir = raiz.querySelector("[data-acceso-pedir]");
  var fila = campo.parentElement;

  var idArea = parseInt(raiz.getAttribute("data-area"), 10);
  var longitudes = raiz.getAttribute("data-longitudes").split(",").map(Number);
  var modo = raiz.getAttribute("data-modo") || "2FA_ADMIN";      // 1FA | 2FA_TOTP | 2FA_ADMIN
  var estado = "tarjeta";
  var tarjeta = "";
  var ocupado = false;

  function aviso(texto, tipo) {
    mensaje.textContent = texto || "";
    mensaje.className = "acceso__mensaje" + (tipo ? " acceso__mensaje--" + tipo : "");
  }

  function mostrarPedir(visible) { pedir.classList.toggle("oculto", !visible); }

  function pasoTarjeta() {
    estado = "tarjeta";
    tarjeta = "";
    paso.textContent = modo === "1FA" ? "Paso 1 de 1" : "Paso 1 de 2";
    etiqueta.textContent = "Código de tarjeta";
    campo.type = "text";
    campo.value = "";
    campo.maxLength = Math.max.apply(null, longitudes);
    campo.placeholder = "Escriba su tarjeta";
    campo.setAttribute("inputmode", "text");
    fila.classList.remove("oculto");
    cuenta.classList.add("oculto");
    mostrarPedir(false);
    campo.focus();
  }

  function pasoClave() {
    estado = "clave";
    paso.textContent = "Paso 2 de 2";
    etiqueta.textContent = modo === "2FA_TOTP" ? "Código de su autenticador" : "Clave de acceso";
    campo.type = "password";
    campo.value = "";
    campo.maxLength = 4;
    campo.placeholder = "4 dígitos";
    campo.setAttribute("inputmode", "numeric");
    campo.focus();
  }

  function encender(segundos) {
    estado = "abierto";
    fila.classList.add("oculto");
    mostrarPedir(false);
    raiz.classList.add("acceso--encendido");
    paso.textContent = "Acceso concedido";
    etiqueta.textContent = "Puede ingresar";
    aviso("", "");
    cuenta.classList.remove("oculto");
    if (window.TTNotificaciones) { window.TTNotificaciones.cargar(); }
    var restante = segundos;
    cuenta.textContent = window.TT.formatoTiempo(restante);
    var reloj = window.setInterval(function () {
      restante -= 1;
      cuenta.textContent = window.TT.formatoTiempo(restante);
      if (restante <= 0) {
        window.clearInterval(reloj);
        raiz.classList.remove("acceso--encendido");
        aviso("Tiempo de acceso terminado.", "");
        pasoTarjeta();
      }
    }, 1000);
  }

  function rechazo(r) {
    var codigo = r.codigo;
    if (codigo === "INCORRECTA") {
      var n = r.intentos_restantes;
      aviso((modo === "2FA_TOTP" ? "Código incorrecto" : "Clave incorrecta") + ". Le " +
            (n === 1 ? "queda 1 intento." : "quedan " + n + " intentos."), "error");
      campo.value = "";
      campo.focus();
      return;
    }
    aviso(r.error || "No se pudo validar.", "error");
    if (codigo === "SIN_ACCESO" || codigo === "TARJETA") { pasoTarjeta(); return; }
    if (["EXPIRADA", "USADA", "BLOQUEADA", "SIN_CLAVE"].indexOf(codigo) !== -1) {
      campo.value = "";
      if (modo === "2FA_ADMIN") { mostrarPedir(true); }     // pedir clave solo tiene sentido en este modo
      if (modo === "2FA_TOTP" && codigo === "BLOQUEADA") { pasoTarjeta(); }
    }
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
    if (ocupado || estado === "abierto") { return; }
    var valor = validarLocal();
    if (valor === null) { campo.focus(); return; }
    ocupado = true;
    enviar.disabled = true;
    var peticion = estado === "tarjeta"
      ? window.TT.post(raiz.getAttribute("data-url-tarjeta"), { id_area: idArea, tarjeta: valor })
      : window.TT.post(raiz.getAttribute("data-url-clave"), { id_area: idArea, tarjeta: tarjeta, clave: valor });
    peticion.then(function (r) {
      if (r.ok && r.segundos) {
        encender(r.segundos);                               // modo 1FA: la tarjeta basta
      } else if (r.ok && estado === "tarjeta") {
        tarjeta = valor;
        aviso(modo === "2FA_TOTP" ? "Tarjeta verificada. Escriba el código de su autenticador."
                                  : "Tarjeta verificada. Ingrese su clave.", "exito");
        pasoClave();
      } else if (r.ok) {
        encender(r.segundos);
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

  pedir.addEventListener("click", function () {
    pedir.disabled = true;
    window.TT.post(raiz.getAttribute("data-url-solicitar")).then(function (r) {
      aviso(r.ok ? r.mensaje + " Cuando reciba la clave, escríbala aquí." : r.error, r.ok ? "exito" : "error");
      if (r.ok || r.estadoHttp === 429) { mostrarPedir(false); }
      if (window.TTNotificaciones) { window.TTNotificaciones.cargar(); }
    }).finally(function () { pedir.disabled = false; campo.focus(); });
  });

  pasoTarjeta();
})();
