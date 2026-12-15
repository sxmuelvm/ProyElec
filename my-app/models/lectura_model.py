"""Modelo: tabla lecturas_ambientales (nodo A: temperatura, humedad y ventilador)."""
from sqlalchemy import func, insert, select, text

from conexion.conexionBD import Sesion, filas, sesion
from models.entidades import LecturaAmbiental


def guardar(id_area, temperatura, humedad, pwm, es_alerta):
    with sesion() as s:
        s.execute(insert(LecturaAmbiental).values(
            id_area=id_area, temperatura=round(temperatura, 1), humedad=round(humedad, 1),
            pwm=int(pwm), es_alerta=1 if es_alerta else 0))


def recientes(limite=60):
    """Últimas lecturas en orden cronológico (para el gráfico)."""
    consulta = (select(LecturaAmbiental.temperatura, LecturaAmbiental.humedad, LecturaAmbiental.pwm,
                       LecturaAmbiental.es_alerta, LecturaAmbiental.fecha)
                .order_by(LecturaAmbiental.id_lectura.desc()).limit(limite))
    datos = filas(Sesion().execute(consulta))
    datos.reverse()
    for d in datos:
        d["temperatura"], d["humedad"] = float(d["temperatura"]), float(d["humedad"])
    return datos


def resumen_24h():
    """Mínimo, máximo y promedio de las últimas 24 horas, y número de alertas."""
    desde = func.timestampadd(text("HOUR"), -24, func.now())
    resultado = Sesion().execute(
        select(func.min(LecturaAmbiental.temperatura), func.max(LecturaAmbiental.temperatura),
               func.avg(LecturaAmbiental.temperatura), func.sum(LecturaAmbiental.es_alerta),
               func.count())
        .where(LecturaAmbiental.fecha >= desde)).first()
    minimo, maximo, promedio, alertas, total = resultado
    return {"minima": float(minimo) if minimo is not None else None,
            "maxima": float(maximo) if maximo is not None else None,
            "promedio": round(float(promedio), 1) if promedio is not None else None,
            "alertas": int(alertas or 0), "lecturas": int(total or 0)}
