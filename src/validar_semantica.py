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
    con.close()
    print("\nResultado:", "todo OK" if ok else "HAY FALLAS")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
