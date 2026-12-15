/* Panel en vivo: consulta /api/panel cada 2,5 s y muestra temperatura, humedad, ventilador,
   estado del lector, dígitos ingresados (●●○○) y el gráfico de temperatura. */
(function () {
  "use strict";

  var raiz = document.querySelector("[data-monitoreo]");
  if (!raiz) { return; }

  var url = raiz.getAttribute("data-url");
  var umbral = parseFloat(raiz.getAttribute("data-umbral"));
  var $ = function (selector) { return raiz.querySelector(selector); };
  var mostrar = $("[data-mostrar-codigo]");
  var FASES = { REPOSO: "Reposo · esperando tarjeta", ESPERANDO_CODIGO: "Esperando código" };

  function texto(selector, valor) { var el = $(selector); if (el) { el.textContent = valor; } }

  function pintarAmbiente(a) {
    var tarjeta = $("[data-indicador-temperatura]");
    if (!a) {
      texto("[data-valor-temperatura]", "—");
      texto("[data-valor-humedad]", "—");
      texto("[data-valor-pwm]", "—");
      texto("[data-valor-hora]", "Sin lecturas del nodo ambiental");
      return;
    }
    texto("[data-valor-temperatura]", a.temperatura.toFixed(1) + " °C");
    texto("[data-valor-humedad]", a.humedad.toFixed(1) + " %");
    texto("[data-valor-pwm]", a.porcentaje + " %");
    texto("[data-valor-hora]", (a.reciente ? "Actualizado " : "Última lectura ") + a.hora);
    $("[data-medidor-pwm]").style.width = a.porcentaje + "%";
    tarjeta.classList.toggle("indicador--alerta", a.alerta);
  }

  function pintarLector(e) {
    var tarjeta = $("[data-indicador-lector]");
    var estado, nota;
    if (!e.habilitado) { estado = "Desactivado"; nota = "Defina SERIAL_PUERTO en el .env"; }
    else if (!e.conectado) { estado = "Desconectado"; nota = "Reintentando en " + e.puerto; }
    else if (e.modo_lector === "CREAR") { estado = "Registrando tarjeta"; nota = e.puerto; }
    else { estado = "Conectado"; nota = e.puerto; }
    texto("[data-lector-estado]", estado);
    texto("[data-lector-puerto]", nota);
    tarjeta.classList.toggle("indicador--alerta", e.habilitado && !e.conectado);

    var vivo = $("[data-vivo]");
    var esperando = e.fase === "ESPERANDO_CODIGO";
    vivo.classList.toggle("vivo--activo", esperando);
    texto("[data-vivo-fase]", e.modo_lector === "CREAR" ? "Modo registro: acerque la tarjeta" : (FASES[e.fase] || e.fase));
    texto("[data-vivo-usuario]", esperando ? e.usuario : "");
    texto("[data-vivo-tiempo]", esperando ? "Quedan " + e.segundos + " s para pulsar #" : "");
    var puntos = $("[data-vivo-digitos]").children;
    for (var i = 0; i < puntos.length; i++) {
      var lleno = esperando && i < e.digitos;
      puntos[i].classList.toggle("lleno", lleno);
      puntos[i].textContent = lleno && e.codigo ? e.codigo.charAt(i) : "";
    }
    var ultimo = $("[data-vivo-ultimo]");
    if (e.ultimo) {
      ultimo.textContent = e.ultimo.hora + " · " + e.ultimo.texto;
      ultimo.className = "aviso aviso--" + (e.ultimo.tipo === "exito" ? "exito" : e.ultimo.tipo === "error" ? "error" : "info");
    }
  }

  function pintarGrafico(historial) {
    var linea = $("[data-grafico-linea]");
    var raya = $("[data-grafico-umbral]");
    if (!historial.length) {
      linea.setAttribute("points", "");
      texto("[data-grafico-inicio]", "Sin lecturas guardadas");
      texto("[data-grafico-fin]", "");
      return;
    }
    var valores = historial.map(function (p) { return p.t; });
    var minimo = Math.min.apply(null, valores.concat([umbral])) - 1;
    var maximo = Math.max.apply(null, valores.concat([umbral])) + 1;
    var y = function (v) { return (200 - (v - minimo) * 200 / (maximo - minimo)).toFixed(1); };
    var paso = historial.length > 1 ? 600 / (historial.length - 1) : 0;
    linea.setAttribute("points", historial.map(function (p, i) { return (i * paso).toFixed(1) + "," + y(p.t); }).join(" "));
    raya.setAttribute("y1", y(umbral));
    raya.setAttribute("y2", y(umbral));
    texto("[data-grafico-inicio]", historial[0].hora);
    texto("[data-grafico-fin]", historial[historial.length - 1].hora + " · " + minimo.toFixed(0) + "–" + maximo.toFixed(0) + " °C");
  }

  function consultar() {
    fetch(url + (mostrar.checked ? "?mostrar=1" : ""), { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) {
        if (r.status === 401) { window.location.assign("/login"); return null; }
        return r.ok ? r.json() : null;
      })
      .then(function (e) {
        if (!e) { return; }
        pintarAmbiente(e.ambiente);
        pintarLector(e);
        pintarGrafico(e.historial || []);
      })
      .catch(function () { texto("[data-lector-estado]", "Sin conexión"); });
  }

  mostrar.addEventListener("change", consultar);
  consultar();
  window.setInterval(consultar, 2500);
})();
