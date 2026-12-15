/* Buscador de Generar clave: muestra una lista desplegable con los usuarios que coinciden
   mientras se escribe. Elegir uno (clic o Enter) abre su ficha para generar la clave. */
(function () {
  "use strict";

  var raiz = document.querySelector("[data-autocompletar]");
  if (!raiz) { return; }

  var campo = raiz.querySelector("input");
  var lista = raiz.querySelector("ul");
  var url = raiz.getAttribute("data-url");
  var destino = raiz.getAttribute("data-destino");
  var activo = -1;
  var espera = null;
  var ultimaConsulta = "";

  function cerrar() {
    lista.classList.add("oculto");
    lista.replaceChildren();
    campo.setAttribute("aria-expanded", "false");
    campo.removeAttribute("aria-activedescendant");
    activo = -1;
  }

  function elegir(usuario) {
    window.location.assign(destino + "?id=" + encodeURIComponent(usuario.id));
  }

  function marcar(indice) {
    var opciones = lista.querySelectorAll("[role=option]");
    if (!opciones.length) { return; }
    activo = (indice + opciones.length) % opciones.length;
    opciones.forEach(function (op, i) { op.setAttribute("aria-selected", String(i === activo)); });
    campo.setAttribute("aria-activedescendant", opciones[activo].id);
    opciones[activo].scrollIntoView({ block: "nearest" });
  }

  function mostrar(datos) {
    lista.replaceChildren();
    activo = -1;
    if (datos.aviso || !datos.usuarios.length) {
      var vacio = document.createElement("li");
      vacio.className = "autocompletar__vacio";
      vacio.textContent = datos.aviso || "No se encontraron usuarios.";
      lista.appendChild(vacio);
    }
    datos.usuarios.forEach(function (u, i) {
      var item = document.createElement("li");
      item.className = "autocompletar__opcion";
      item.id = "sugerencia-" + i;
      item.setAttribute("role", "option");
      item.setAttribute("aria-selected", "false");
      var nombre = document.createElement("span");
      nombre.className = "autocompletar__nombre";
      nombre.textContent = u.nombre + (u.admin ? " · Admin" : "");
      var cedula = document.createElement("span");
      cedula.className = "autocompletar__cedula";
      cedula.textContent = u.cedula;
      item.appendChild(nombre);
      item.appendChild(cedula);
      item.addEventListener("mousedown", function (e) { e.preventDefault(); elegir(u); });
      lista.appendChild(item);
    });
    lista.classList.remove("oculto");
    campo.setAttribute("aria-expanded", "true");
    lista._usuarios = datos.usuarios;
  }

  function buscar() {
    var texto = campo.value.trim();
    var esCedula = /^\d+$/.test(texto);
    if ((esCedula && texto.length < 10) || (!esCedula && texto.replace(/\s/g, "").length < 3)) {
      ultimaConsulta = "";
      cerrar();
      return;
    }
    if (texto === ultimaConsulta) { return; }
    ultimaConsulta = texto;
    fetch(url + "?q=" + encodeURIComponent(texto), { credentials: "same-origin", headers: { "Accept": "application/json" } })
      .then(function (r) {
        if (r.status === 401) { window.location.assign("/login"); return null; }
        return r.ok ? r.json() : null;
      })
      .then(function (datos) { if (datos && texto === campo.value.trim()) { mostrar(datos); } })
      .catch(function () { cerrar(); });
  }

  campo.addEventListener("input", function () {
    window.clearTimeout(espera);
    espera = window.setTimeout(buscar, 250);
  });

  campo.addEventListener("keydown", function (e) {
    if (lista.classList.contains("oculto")) { return; }
    if (e.key === "ArrowDown") { e.preventDefault(); marcar(activo + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); marcar(activo - 1); }
    else if (e.key === "Escape") { cerrar(); }
    else if (e.key === "Enter" && activo >= 0 && lista._usuarios) { e.preventDefault(); elegir(lista._usuarios[activo]); }
  });

  campo.addEventListener("blur", function () { window.setTimeout(cerrar, 150); });
  campo.addEventListener("focus", function () { ultimaConsulta = ""; buscar(); });
})();
