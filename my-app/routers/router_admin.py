"""Rutas: panel del administrador (salas, usuarios, accesos, claves, monitoreo,
configuración y auditoría)."""
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

import config
from controllers import (acceso_controller, red_controller, area_controller, autenticador_controller, clave_controller,
                         configuracion_controller, usuario_controller)
from models import auditoria_model, clave_model, lectura_model
from seguridad.decoradores import rol_requerido
from servicios import radius

bp = Blueprint("admin", __name__, url_prefix="/admin")


# ---------------- Salas ----------------
@bp.get("/salas")
@rol_requerido("admin")
def salas():
    editar = request.args.get("editar", type=int)
    sala = area_controller.obtener(editar) if editar else None
    if editar and sala is None:
        abort(404)
    return render_template("admin/salas.html", salas=area_controller.listar(),
                           sala=sala, nuevo=request.args.get("nuevo") == "1",
                           datos=None, errores={})


@bp.post("/salas/guardar")
@rol_requerido("admin")
def guardar_sala():
    id_area = request.form.get("id_area", type=int)
    errores, datos = area_controller.guardar(request.form, request.files.get("foto"), id_area)
    if errores:
        sala = area_controller.obtener(id_area) if id_area else None
        return render_template("admin/salas.html", salas=area_controller.listar(), sala=sala,
                               nuevo=id_area is None, datos=datos, errores=errores), 422
    flash("Sala actualizada." if id_area else "Sala creada.", "exito")
    return redirect(url_for("admin.salas"))


@bp.post("/salas/<int:id_area>/eliminar")
@rol_requerido("admin")
def eliminar_sala(id_area):
    error = area_controller.eliminar(id_area)
    flash(error or "Sala eliminada.", "error" if error else "exito")
    return redirect(url_for("admin.salas"))


# ---------------- Usuarios ----------------
@bp.get("/usuarios")
@rol_requerido("admin")
def usuarios():
    q = (request.args.get("q") or "").strip()
    editar = request.args.get("editar", type=int)
    usuario = usuario_controller.obtener(editar) if editar else None
    if editar and usuario is None:
        abort(404)
    if q:
        lista, aviso = usuario_controller.buscar(q)
    else:
        lista, aviso = usuario_controller.listar(), ""
    return render_template("admin/usuarios.html", usuarios=lista, q=q, aviso=aviso,
                           inactivos=usuario_controller.listar_inactivos(),
                           usuario=usuario, nuevo=request.args.get("nuevo") == "1",
                           datos=None, errores={})


@bp.post("/usuarios/guardar")
@rol_requerido("admin")
def guardar_usuario():
    id_usuario = request.form.get("id_usuario", type=int)
    errores, datos = usuario_controller.guardar(request.form, id_usuario)
    if errores:
        usuario = usuario_controller.obtener(id_usuario) if id_usuario else None
        return render_template("admin/usuarios.html", usuarios=usuario_controller.listar(), q="",
                               aviso="", inactivos=usuario_controller.listar_inactivos(),
                               usuario=usuario, nuevo=id_usuario is None,
                               datos=datos, errores=errores), 422
    if id_usuario == session["id_usuario"]:
        session["nombre"] = f'{datos["nombre"]} {datos["apellido"]}'
    flash("Usuario actualizado." if id_usuario else "Usuario creado.", "exito")
    return redirect(url_for("admin.usuarios"))


def _resultado(error, mensaje):
    flash(error or mensaje, "error" if error else "exito")
    return redirect(url_for("admin.usuarios"))


@bp.post("/usuarios/<int:id_usuario>/desactivar")
@rol_requerido("admin")
def desactivar_usuario(id_usuario):
    """Baja lógica: el usuario no entra, pero su historial se conserva."""
    return _resultado(usuario_controller.desactivar(id_usuario, session["id_usuario"]),
                      "Usuario desactivado. Su historial se conserva en la auditoría.")


@bp.post("/usuarios/<int:id_usuario>/reactivar")
@rol_requerido("admin")
def reactivar_usuario(id_usuario):
    return _resultado(usuario_controller.reactivar(id_usuario),
                      "Usuario reactivado. Asígnele salas en Accesos y, para el Wi-Fi, escriba una "
                      "contraseña nueva en Editar.")


@bp.post("/usuarios/<int:id_usuario>/eliminar")
@rol_requerido("admin")
def eliminar_usuario(id_usuario):
    """Borra al usuario para siempre."""
    return _resultado(usuario_controller.eliminar(id_usuario, session["id_usuario"]), "Usuario eliminado.")


@bp.post("/usuarios/<int:id_usuario>/autenticador/quitar")
@rol_requerido("admin")
def quitar_autenticador(id_usuario):
    return _resultado(autenticador_controller.quitar(id_usuario),
                      "Autenticador desactivado. El usuario necesitará un código QR nuevo.")


@bp.post("/usuarios/<int:id_usuario>/autenticador")
@rol_requerido("admin")
def autenticador_usuario(id_usuario):
    """Muestra el código QR para que el usuario active su autenticador en el teléfono."""
    datos = autenticador_controller.generar_invitacion(id_usuario, request.host_url)
    if datos is None:
        abort(404)
    respuesta = render_template("admin/autenticador.html", **datos)
    return respuesta, 200, {"Cache-Control": "no-store"}


# ---------------- Accesos ----------------
@bp.get("/accesos")
@rol_requerido("admin")
def accesos():
    id_editar = request.args.get("editar", type=int)
    editar = acceso_controller.obtener(id_editar) if id_editar else None
    if id_editar and editar is None:
        abort(404)
    return _pantalla_accesos(None, {}, nuevo=request.args.get("nuevo") == "1", editar=editar)


def _pantalla_accesos(datos, errores, estado=200, nuevo=True, editar=None):
    usuarios = [u for u in usuario_controller.listar() if u["id_rol"] == 2]
    return render_template("admin/accesos.html", accesos=acceso_controller.listar(),
                           usuarios=usuarios, salas=area_controller.listar(),
                           nuevo=nuevo, datos=datos, errores=errores, editar=editar), estado


@bp.post("/accesos/asignar")
@rol_requerido("admin")
def asignar_acceso():
    errores, datos = acceso_controller.asignar(request.form)
    if errores:
        return _pantalla_accesos(datos, errores, 422)
    flash("Acceso guardado. Si el usuario ya tenía esa sala, se actualizaron sus fechas.", "exito")
    return redirect(url_for("admin.accesos"))


@bp.post("/accesos/<int:id_acceso>/eliminar")
@rol_requerido("admin")
def eliminar_acceso(id_acceso):
    error = acceso_controller.eliminar(id_acceso)
    flash(error or "Acceso eliminado.", "error" if error else "exito")
    return redirect(url_for("admin.accesos"))


@bp.post("/accesos/<int:id_acceso>/editar")
@rol_requerido("admin")
def editar_acceso(id_acceso):
    errores, datos = acceso_controller.editar(id_acceso, request.form)
    if errores:
        acceso = acceso_controller.obtener(id_acceso)
        if acceso is None:
            abort(404)
        return _pantalla_accesos(datos, errores, 422, nuevo=False, editar=acceso)
    flash("Acceso actualizado.", "exito")
    return redirect(url_for("admin.accesos"))


# ---------------- Cuentas de red (solo RADIUS) ----------------
@bp.get("/red")
@rol_requerido("admin")
def cuentas_red():
    editar = request.args.get("editar")
    return _pantalla_red(None, {}, nuevo=request.args.get("nuevo") == "1", editar=editar)


def _pantalla_red(datos, errores, estado=200, nuevo=True, editar=None):
    return render_template("admin/cuentas_red.html", cuentas=red_controller.listar(),
                           disponible=red_controller.disponible(), nuevo=nuevo,
                           datos=datos, errores=errores, editar=editar), estado


@bp.post("/red/crear")
@rol_requerido("admin")
def crear_cuenta_red():
    errores, datos = red_controller.crear(request.form)
    if errores:
        return _pantalla_red(datos, errores, 422, nuevo=True)
    flash("Cuenta de red creada. Ya puede conectarse al Wi-Fi.", "exito")
    return redirect(url_for("admin.cuentas_red"))


@bp.post("/red/<username>/clave")
@rol_requerido("admin")
def clave_cuenta_red(username):
    errores, datos = red_controller.cambiar_clave(username, request.form)
    if errores:
        return _pantalla_red(datos, errores, 422, nuevo=False, editar=username)
    flash("Contraseña de la cuenta de red actualizada.", "exito")
    return redirect(url_for("admin.cuentas_red"))


@bp.post("/red/<username>/eliminar")
@rol_requerido("admin")
def eliminar_cuenta_red(username):
    error = red_controller.eliminar(username)
    flash(error or "Cuenta de red eliminada.", "error" if error else "exito")
    return redirect(url_for("admin.cuentas_red"))


# ---------------- Generar clave ----------------
@bp.get("/generar-clave")
@rol_requerido("admin")
def generar_clave():
    q = (request.args.get("q") or "").strip()
    resultados, aviso = usuario_controller.buscar(q) if q else ([], "")
    elegido = request.args.get("id", type=int)
    usuario = usuario_controller.obtener(elegido) if elegido else None
    salas_usuario = acceso_controller.salas_de(elegido) if usuario else []
    estado = clave_controller.estado_clave(elegido) if usuario else None
    return render_template("admin/generar_clave.html", q=q, resultados=resultados, aviso=aviso,
                           usuario=usuario, salas_usuario=salas_usuario, estado=estado,
                           solicitudes=auditoria_model.solicitudes_pendientes(),
                           recientes=clave_model.recientes(10))


@bp.post("/generar-clave/<int:id_usuario>")
@rol_requerido("admin")
def crear_clave(id_usuario):
    if clave_controller.generar(id_usuario) is None:
        abort(404)
    minutos = config.VIGENCIA_CLAVE_MIN
    flash(f"Clave generada. Es válida por {minutos} minuto{'' if minutos == 1 else 's'} y un solo uso.", "exito")
    return redirect(url_for("admin.generar_clave", id=id_usuario))


# ---------------- Monitoreo en vivo ----------------
@bp.get("/monitoreo")
@rol_requerido("admin")
def monitoreo():
    return render_template("admin/monitoreo.html", resumen=lectura_model.resumen_24h(),
                           lecturas=lectura_model.recientes(20)[::-1],
                           eventos_lector=auditoria_model.listar(origen="RFID", limite=10),
                           configuracion=configuracion_controller.obtener())


# ---------------- Configuración ----------------
@bp.route("/configuracion", methods=["GET", "POST"])
@rol_requerido("admin")
def configuracion():
    errores, datos = {}, None
    if request.method == "POST":
        errores, datos = configuracion_controller.guardar(request.form)
        if not errores:
            flash("Configuración guardada.", "exito")
            return redirect(url_for("admin.configuracion"))
    return render_template("admin/configuracion.html", cfg=configuracion_controller.obtener(),
                           datos=datos, errores=errores,
                           radius_activo=radius.activo(), serial_puerto=config.SERIAL_PUERTO), \
        (422 if errores else 200)


# ---------------- Auditoría ----------------
@bp.get("/auditoria")
@rol_requerido("admin")
def auditoria():
    tipos = auditoria_model.tipos_evento()
    evento = request.args.get("evento", "")
    evento = evento if evento in {t["codigo"] for t in tipos} else ""
    origen = request.args.get("origen", "")
    origen = origen if origen in ("WEB", "RFID", "SISTEMA") else ""
    q = (request.args.get("q") or "").strip()[:40]
    return render_template("admin/auditoria.html", registros=auditoria_model.listar(evento, q, origen=origen),
                           tipos=tipos, evento=evento, origen=origen, q=q,
                           wifi=radius.intentos_recientes(20))
