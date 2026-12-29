"""Valida la capa semántica contra la base y contra las respuestas esperadas.

1. Arma y ejecuta el SQL de cada métrica del YAML, para confirmar que corre.
2. Recalcula algunas respuestas esperadas usando SOLO armar_consulta (o sea, las
   definiciones de la capa, sin SQL escrito a mano) y las compara con
   docs/respuestas_esperadas/respuestas.md. Si coinciden, la capa alcanza para
   contestar esas preguntas sin que nadie invente fórmulas.

La hoja de respuestas la lee este script de prueba, nunca la capa ni el agente.

Uso:  python src/validar_semantica.py   (sale con código 1 si algo falla)
"""

import re
import sys
from datetime import date, datetime
from decimal import Decimal

import duckdb

from generar_datos import FECHA_REFERENCIA, RAIZ, RUTA_DB
from semantica import armar_consulta, cargar_capa, columnas_de_salida, fechas_del_periodo

RUTA_RESPUESTAS = RAIZ / "docs" / "respuestas_esperadas" / "respuestas.md"


def leer_respuesta(numero):
    """Devuelve (columnas, filas) de la tabla de la pregunta `numero` en respuestas.md."""
    texto = RUTA_RESPUESTAS.read_text(encoding="utf-8")
    seccion = re.search(rf"## Pregunta {numero}:.*?(?=\n## |\Z)", texto, re.S).group(0)
    lineas = [l for l in seccion.splitlines() if l.startswith("|")]
    columnas = [c.strip() for c in lineas[0].strip("|").split("|")]
    filas = [[c.strip() for c in l.strip("|").split("|")] for l in lineas[2:]]
    return columnas, filas


def fmt(valor):
    # Mismo formato que respuestas_esperadas.py, para comparar texto contra texto
    # y no depender de tolerancias de punto flotante.
    if isinstance(valor, (float, Decimal)):
        return f"{valor:.2f}"
    if isinstance(valor, datetime):  # antes que date: datetime es subclase de date
        return valor.strftime("%Y-%m-%d %H:%M")
    if isinstance(valor, date):
        return valor.isoformat()
    return str(valor)


def pct(valor):
    # La capa devuelve proporciones; la hoja de respuestas, porcentajes.
    return f"{100 * valor:.2f}"


def calcular_16(con):
    """Pregunta 16: tres consultas a la capa (cantidad, monto UYU, cantidad USD), por motivo.

    incluir_vacios=True porque la hoja lista todos los motivos, aunque tengan 0.
    """
    dims = ["motivo_contracargo", "motivo_contracargo_descripcion"]
    cantidad = ejecutar(con, armar_consulta("contracargos_recibidos", dims, "mes_pasado",
                                            incluir_vacios=True))
    monto_uyu = {f["motivo_contracargo"]: f["monto_contracargos_recibidos"] for f in ejecutar(
        con, armar_consulta("monto_contracargos_recibidos", dims, "mes_pasado",
                            filtros={"moneda": "UYU"}, incluir_vacios=True))}
    cantidad_usd = {f["motivo_contracargo"]: f["contracargos_recibidos"] for f in ejecutar(
        con, armar_consulta("contracargos_recibidos", dims, "mes_pasado",
                            filtros={"moneda": "USD"}, incluir_vacios=True))}
    return [[f["motivo_contracargo"], f["motivo_contracargo_descripcion"],
             fmt(f["contracargos_recibidos"]), fmt(monto_uyu[f["motivo_contracargo"]]),
             fmt(cantidad_usd[f["motivo_contracargo"]])] for f in cantidad]


def calcular_19(con):
    """Pregunta 19: franjas con tasa > 2x la semanal, y después el código top de cada una."""
    franjas = ejecutar(con, armar_consulta(
        "tasa_rechazo_vs_total_periodo", ["franja_hora"], "semana_pasada",
        condiciones=[("intentos", ">=", 50), ("tasa_rechazo_vs_total_periodo", ">", 2)]))
    filas = []
    for f in franjas:
        codigo = ejecutar(con, armar_consulta(
            "transacciones_rechazadas", ["codigo_rechazo", "codigo_rechazo_descripcion"],
            "semana_pasada", filtros={"franja_hora": fmt(f["franja_hora"])},
            orden=[("transacciones_rechazadas", "desc")], limite=1))[0]
        filas.append([fmt(f["franja_hora"]), fmt(f["intentos"]), pct(f["valor_periodo"]),
                      pct(f["valor_referencia"]), codigo["codigo_rechazo"],
                      codigo["codigo_rechazo_descripcion"]])
    return filas


# Cada caso: pregunta, columnas de la hoja que se comparan, y cómo obtenerlas:
# con una sola consulta ("consulta" + "convertir" de cada fila) o con una
# función "calcular" cuando la pregunta necesita varias consultas.
CASOS = [
    {
        "pregunta": 3,
        "tipo": "ratio con regla de moneda",
        "consulta": dict(metrica="ticket_promedio", periodo="mes_pasado"),
        "columnas": ["moneda", "transacciones_aprobadas", "facturacion", "ticket_promedio"],
        "convertir": lambda f: [f["moneda"], fmt(f["transacciones_aprobadas"]),
                                fmt(f["facturacion"]), fmt(f["ticket_promedio"])],
        "orden_hoja": True,  # la hoja pone UYU primero; se compara sin importar el orden
    },
    {
        "pregunta": 6,
        "tipo": "derivada contra período anterior (mes a la fecha)",
        "consulta": dict(metrica="variacion_facturacion", periodo="mes_a_la_fecha",
                         filtros={"moneda": "UYU"}),
        "columnas": ["mismos_dias_mes_anterior", "mes_actual_a_la_fecha", "variacion_pct"],
        "convertir": lambda f: [fmt(f["valor_referencia"]), fmt(f["valor_periodo"]),
                                pct(f["variacion_facturacion"])],
    },
    {
        "pregunta": 17,
        "tipo": "ratio entre tablas, con madurez, mínimo y umbral",
        "consulta": dict(metrica="tasa_contracargo", periodo="ventana_madura_90d",
                         dimensiones=["comercio_id", "comercio_nombre"],
                         condiciones=[("transacciones_aprobadas", ">=", 500),
                                      ("tasa_contracargo", ">", 0.015)],
                         orden=[("tasa_contracargo", "desc")]),
        "columnas": ["comercio_id", "nombre", "aprobadas", "con_contracargo", "tasa_pct"],
        "convertir": lambda f: [fmt(f["comercio_id"]), f["comercio_nombre"],
                                fmt(f["transacciones_aprobadas"]),
                                fmt(f["compras_con_contracargo"]), pct(f["tasa_contracargo"])],
    },
    {
        "pregunta": 18,
        "tipo": "derivada contra el promedio de 4 semanas",
        "consulta": dict(metrica="desvio_facturacion_vs_4_semanas", periodo="semana_pasada",
                         dimensiones=["fecha"], filtros={"moneda": "UYU"},
                         condiciones=[("desvio_facturacion_vs_4_semanas", "<", -0.30)]),
        "columnas": ["dia", "facturacion", "promedio_4_semanas", "variacion_pct"],
        "convertir": lambda f: [fmt(f["fecha"]), fmt(f["valor_periodo"]),
                                fmt(f["valor_referencia"]),
                                pct(f["desvio_facturacion_vs_4_semanas"])],
    },
    {
        # Lo que hace el drill-down del agente: filtrar un día y compararlo. El
        # filtro de fecha no puede recortar las semanas de referencia (antes
        # pasaba y daba vacío), así que tiene que dar la misma fila de la hoja.
        "pregunta": 18,
        "tipo": "la misma derivada filtrada a un día (filtro de fecha)",
        "consulta": dict(metrica="desvio_facturacion_vs_4_semanas", periodo="semana_pasada",
                         dimensiones=["fecha"],
                         filtros={"moneda": "UYU", "fecha": "2026-11-18"}),
        "columnas": ["dia", "facturacion", "promedio_4_semanas", "variacion_pct"],
        "convertir": lambda f: [fmt(f["fecha"]), fmt(f["valor_periodo"]),
                                fmt(f["valor_referencia"]),
                                pct(f["desvio_facturacion_vs_4_semanas"])],
    },
    {
        "pregunta": 16,
        "tipo": "simples por catálogo, con categorías en 0",
        "columnas": ["codigo", "descripcion", "cantidad", "monto_uyu", "cantidad_usd"],
        "calcular": calcular_16,
    },
    {
        "pregunta": 19,
        "tipo": "derivada contra el total del período, más código top por franja",
        "columnas": ["franja", "intentos", "tasa_rechazo_pct", "tasa_semana_pct",
                     "codigo_mas_frecuente", "descripcion"],
        "calcular": calcular_19,
    },
]


def ejecutar(con, sql):
    cursor = con.execute(sql)
    nombres = [d[0] for d in cursor.description]
    return [dict(zip(nombres, fila)) for fila in cursor.fetchall()]


def validar_metricas(con, capa):
    print("1) Cada métrica corre contra la base\n")
    ok = True
    for nombre, m in capa["metricas"].items():
        # La ventana madura es la única donde tasa_contracargo tiene datos; para
        # el resto alcanza con el mes pasado.
        periodo = "ventana_madura_90d" if nombre == "tasa_contracargo" else "mes_pasado"
        dims = m.get("dimensiones_obligatorias", [])
        try:
            filas = ejecutar(con, armar_consulta(nombre, dims, periodo))
            esperadas = set(columnas_de_salida(capa, nombre))
            faltan = esperadas - set(filas[0]) if filas else esperadas
            if faltan:
                raise ValueError(f"faltan columnas {faltan}")
            print(f"   OK     {nombre:<34} ({m['tipo']}, {len(filas)} filas)")
        except Exception as e:  # se informa y se sigue, para ver todas las fallas juntas
            ok = False
            print(f"   FALLA  {nombre:<34} {e}")
    return ok


def validar_respuestas(con):
    print("\n2) Respuestas esperadas recalculadas solo con la capa semántica\n")
    ok = True
    for caso in CASOS:
        columnas_hoja, filas_hoja = leer_respuesta(caso["pregunta"])
        idx = [columnas_hoja.index(c) for c in caso["columnas"]]
        esperado = [[fila[i] for i in idx] for fila in filas_hoja]
        if "calcular" in caso:
            obtenido = caso["calcular"](con)
        else:
            obtenido = [caso["convertir"](f)
                        for f in ejecutar(con, armar_consulta(**caso["consulta"]))]
        if caso.get("orden_hoja"):
            esperado, obtenido = sorted(esperado), sorted(obtenido)
        coincide = esperado == obtenido
        ok &= coincide
        print(f"   {'OK   ' if coincide else 'FALLA'}  Pregunta {caso['pregunta']:>2} ({caso['tipo']})")
        if not coincide:
            print(f"          esperado: {esperado}\n          obtenido: {obtenido}")
    return ok


def validar_lectura(con):
    """Los dos errores de lectura del 22/12 (etapa 3c), como casos fijos.

    No salen de la hoja de respuestas sino de las convenciones de la capa:
    semana pasada = lunes a domingo anterior a hoy (29/11/2026).
    """
    print("\n3) Fechas exactas y comparaciones sin movimiento\n")
    casos = []
    fechas = fechas_del_periodo(con, "variacion_facturacion", "semana_pasada")
    casos.append(("fechas de semana_pasada y de su referencia",
                  [fechas["periodo"]["desde"], fechas["periodo"]["hasta"],
                   fechas["referencia"]["desde"], fechas["referencia"]["hasta"]],
                  ["16/11/2026 (lunes)", "22/11/2026 (domingo)",
                   "09/11/2026 (lunes)", "15/11/2026 (domingo)"]))
    # Combustible en USD vendió la semana anterior y no la pasada: tiene que
    # salir 0 en valor_periodo (antes salía null y el modelo lo invirtió).
    fila = ejecutar(con, armar_consulta(
        "variacion_facturacion", ["rubro"], "semana_pasada",
        filtros={"moneda": "USD", "rubro": "Combustible"}))[0]
    casos.append(("sin ventas en el período = 0, no nulo",
                  [fmt(fila["valor_periodo"]), fmt(fila["valor_referencia"]),
                   pct(fila["variacion_facturacion"])],
                  ["0.00", "49.60", "-100.00"]))
    return informar(casos)


def validar_por_hora(con, capa):
    """El drill-down del 18/11 (P18) y la regla de las dimensiones con fecha.

    Los valores esperados se calcularon con SQL directo sobre transacciones, sin
    pasar por la capa: así el caso prueba la capa y no se compara consigo misma.
    """
    print("\n4) Comparar por hora: el 18/11 de 10:00 a 17:59\n")
    casos = []
    franja = list(range(10, 18))

    # tasa_rechazo devuelve también rechazadas e intentos. Los 4 miércoles de
    # referencia caen en dos meses, y cada período de la capa cubre uno.
    def por_dia(periodo, fechas):
        return ejecutar(con, armar_consulta("tasa_rechazo", ["fecha"], periodo,
                                            filtros={"fecha": fechas, "hora_del_dia": franja}))
    dia = por_dia("mes_a_la_fecha", ["2026-11-18"])[0]
    normales = (por_dia("mes_pasado", ["2026-10-21", "2026-10-28"])
                + por_dia("mes_a_la_fecha", ["2026-11-04", "2026-11-11"]))
    intentos = sum(f["intentos"] for f in normales)
    rechazadas = sum(f["transacciones_rechazadas"] for f in normales)
    casos.append(("intentos: 37 contra 501,50 de promedio en 4 miércoles",
                  [dia["intentos"], len(normales), fmt(intentos / 4)], [37, 4, "501.50"]))
    casos.append(("rechazos sin suba: 2 de 37 (5,41 %) contra 7,08 %",
                  [dia["transacciones_rechazadas"], pct(dia["tasa_rechazo"]),
                   pct(rechazadas / intentos), dia["tasa_rechazo"] <= rechazadas / intentos],
                  [2, "5.41", "7.08", True]))

    desvio = "desvio_facturacion_vs_4_semanas"
    fila = ejecutar(con, armar_consulta(
        desvio, ["fecha"], "mes_a_la_fecha",
        filtros={"moneda": "UYU", "fecha": "2026-11-18", "hora_del_dia": franja}))[0]
    casos.append(("desvío de facturación filtrado a esas horas",
                  [fmt(fila["valor_periodo"]), fmt(fila["valor_referencia"]), pct(fila[desvio])],
                  ["116004.33", "1523402.38", "-92.39"]))
    # La consulta que el 28/12 dio vacío con franja_hora.
    horas = ejecutar(con, armar_consulta(
        desvio, ["fecha", "hora_del_dia"], "mes_a_la_fecha",
        filtros={"moneda": "UYU", "fecha": "2026-11-18"}))
    casos.append(("desvío cortado por hora: las 8 horas de la franja, todas en baja",
                  [f["hora_del_dia"] for f in horas
                   if f["hora_del_dia"] in franja and f[desvio] < -0.5], franja))

    # La regla se prueba sobre lo que diga el YAML: una dimensión nueva con la
    # marca incluye_fecha queda cubierta sin tocar este archivo.
    con_fecha = {d for d, v in capa["dimensiones"].items() if v.get("incluye_fecha")}
    casos.append(("dimensiones marcadas con incluye_fecha",
                  sorted(con_fecha), ["fecha", "franja_hora", "mes"]))

    def rechaza(metrica, dims, filtros):
        try:
            armar_consulta(metrica, dims, "semana_pasada", filtros=filtros)
            return False
        except ValueError as e:
            return "compara contra otras fechas" in str(e)

    for metrica, m in capa["metricas"].items():
        if m["tipo"] != "derivada":
            continue
        comp = capa["comparaciones"][m["comparacion"]]
        contra_otras = comp["contra_otras_fechas"]
        base = m.get("dimensiones_obligatorias", [])
        for uso, permitidas in (("corte", comp.get("dimensiones_alineadas", [])),
                                ("filtro", comp.get("filtros_alineados", []))):
            esperado = sorted(con_fecha - set(permitidas)) if contra_otras else []
            obtenido = sorted(
                d for d in capa["modelos"]["transacciones"]["dimensiones"]
                if (rechaza(metrica, list(dict.fromkeys(base + [d])), {}) if uso == "corte"
                    else rechaza(metrica, base, {d: "x"})))
            casos.append((f"{metrica}, como {uso} rechaza: {', '.join(esperado) or 'ninguna'}",
                          obtenido, esperado))

    return informar(casos)


def validar_sin_ventas(con):
    """Horas y días sin ventas en dólares: tienen que salir con 0, no desaparecer.

    Valores esperados calculados con SQL directo sobre transacciones.
    """
    print("\n5) Horas y días sin ventas aparecen con 0\n")
    desvio = "desvio_facturacion_vs_4_semanas"

    def consultar(dims, filtros):
        return ejecutar(con, armar_consulta(desvio, dims, "mes_a_la_fecha", filtros=filtros))

    def valores(f):
        return [fmt(f["valor_periodo"]), fmt(f["valor_referencia"]), pct(f[desvio])]

    casos = []
    horas = consultar(["fecha", "hora_del_dia"], {"moneda": "USD", "fecha": "2026-11-18"})
    casos.append(("USD el 18/11: salen las 24 horas, una vez cada una",
                  [f["hora_del_dia"] for f in horas], list(range(24))))
    por_hora = {f["hora_del_dia"]: f for f in horas}
    casos.append(("USD el 18/11 a las 14: 0 contra (0 + 0 + 135,36 + 9.108,23) / 4",
                  valores(por_hora[14]), ["0.00", "2310.90", "-100.00"]))
    # La referencia también usa los ceros: antes daba 488,57, el promedio de
    # los dos únicos miércoles con ventas a esa hora.
    casos.append(("USD el 18/11 a las 11: la referencia cuenta los miércoles en 0",
                  valores(por_hora[11])[:2], ["490.95", "244.28"]))
    casos.append(("hora sin ventas nunca (las 4): 0 contra 0, desvío nulo",
                  [fmt(por_hora[4]["valor_periodo"]), fmt(por_hora[4]["valor_referencia"]),
                   por_hora[4][desvio]], ["0.00", "0.00", None]))
    dia = consultar(["fecha"], {"moneda": "USD", "rubro": "Salud", "fecha": "2026-11-25"})
    casos.append(("un día sin ventas (Salud en USD, 25/11): 0 contra 27,17",
                  [valores(f) for f in dia], [["0.00", "27.17", "-100.00"]]))
    # La grilla no puede tapar un filtro mal escrito ni agregar horas excluidas.
    casos.append(("un rubro inexistente sigue dando vacío, no ceros",
                  consultar(["fecha", "hora_del_dia"], {"moneda": "USD", "rubro": "super"}), []))
    filtradas = consultar(["fecha", "hora_del_dia"],
                          {"moneda": "USD", "fecha": "2026-11-18", "hora_del_dia": [14, 15]})
    casos.append(("un filtro de horas no agrega las demás",
                  [f["hora_del_dia"] for f in filtradas], [14, 15]))

    # Lo mismo en métricas simples y ratios, que es lo que se consulta para
    # separar falta de compras de rechazos. El 18/11 a las 4 no hubo intentos.
    def base(metrica, dims, **filtros):
        return ejecutar(con, armar_consulta(metrica, dims, "mes_a_la_fecha", filtros=filtros))

    filas = base("intentos", ["hora_del_dia"], fecha="2026-11-18")
    casos.append(("simple: intentos del 18/11 por hora, 24 horas, 506 en total y 0 a las 4",
                  [[f["hora_del_dia"] for f in filas], sum(f["intentos"] for f in filas),
                   filas[4]["intentos"]], [list(range(24)), 506, 0]))
    fila = base("tasa_rechazo", ["hora_del_dia"], fecha="2026-11-18")[4]
    casos.append(("ratio: sin intentos a las 4, conteos en 0 y tasa nula",
                  [fila["transacciones_rechazadas"], fila["intentos"], fila["tasa_rechazo"]],
                  [0, 0, None]))
    # Todo lo filtrado está vacío, pero Salud en USD existe en el período.
    casos.append(("simple: un día filtrado sin ventas da 0 (Salud en USD, 25/11)",
                  [fmt(f["facturacion"]) for f in base(
                      "facturacion", ["fecha"], moneda="USD", rubro="Salud", fecha="2026-11-25")],
                  ["0.00"]))
    casos.append(("simple y ratio: un rubro inexistente sigue dando vacío",
                  [base(m, [d], rubro="super") for m in ("intentos", "tasa_rechazo")
                   for d in ("fecha", "hora_del_dia")], [[], [], [], []]))
    return informar(casos)


def validar_dia_semana(con):
    """dia_semana en español: el 29/12 el modelo filtró "miércoles" y dio vacío."""
    print("\n6) Días de la semana en español\n")
    casos = []
    # 16 al 22/11/2026: una semana completa, de lunes a domingo.
    filas = ejecutar(con, armar_consulta("intentos", ["fecha", "dia_semana"], "semana_pasada"))
    casos.append(("cada fecha de la semana pasada con su nombre",
                  [[str(f["fecha"]), f["dia_semana"]] for f in sorted(filas, key=lambda f: f["fecha"])],
                  [["2026-11-16", "lunes"], ["2026-11-17", "martes"], ["2026-11-18", "miércoles"],
                   ["2026-11-19", "jueves"], ["2026-11-20", "viernes"], ["2026-11-21", "sábado"],
                   ["2026-11-22", "domingo"]]))
    # Los mismos números que la traza del 29/12 dio con 'Wednesday'.
    filas = ejecutar(con, armar_consulta("intentos", ["fecha"], "mes_a_la_fecha",
                                         filtros={"dia_semana": "miércoles"}))
    casos.append(("filtro 'miércoles': los 4 del mes, con el 18/11 en 506",
                  [[str(f["fecha"]), f["intentos"]] for f in filas],
                  [["2026-11-04", 970], ["2026-11-11", 946], ["2026-11-18", 506],
                   ["2026-11-25", 988]]))
    # En una derivada el filtro va sobre otra columna (a.fecha): se prueba aparte.
    fila = ejecutar(con, armar_consulta(
        "desvio_facturacion_vs_4_semanas", ["fecha"], "semana_pasada",
        filtros={"moneda": "UYU", "dia_semana": "miércoles"}))
    casos.append(("filtro 'miércoles' en el desvío contra 4 semanas",
                  [[str(f["fecha"]), pct(f["desvio_facturacion_vs_4_semanas"])] for f in fila],
                  [["2026-11-18", "-54.01"]]))
    return informar(casos)


def informar(casos):
    ok = True
    for nombre, obtenido, esperado in casos:
        coincide = obtenido == esperado
        ok &= coincide
        print(f"   {'OK   ' if coincide else 'FALLA'}  {nombre}")
        if not coincide:
            print(f"          esperado: {esperado}\n          obtenido: {obtenido}")
    return ok


def main():
    # Modo lectura: la validación nunca modifica la base.
    con = duckdb.connect(str(RUTA_DB), read_only=True)
    con.execute(f"SET VARIABLE hoy = DATE '{FECHA_REFERENCIA}'")
    capa = cargar_capa()
    ok = validar_metricas(con, capa)
    ok &= validar_respuestas(con)
    ok &= validar_lectura(con)
    ok &= validar_por_hora(con, capa)
    ok &= validar_sin_ventas(con)
    ok &= validar_dia_semana(con)
    con.close()
    print("\nResultado:", "todo OK" if ok else "HAY FALLAS")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
