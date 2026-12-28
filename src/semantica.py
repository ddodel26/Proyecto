"""Arma consultas SQL a partir de la capa semántica (semantica/capa_semantica.yaml).

La idea es la de las medidas maestras de Qlik: la fórmula de cada métrica está
definida una sola vez en el YAML, y quien consulta solo elige el corte
(dimensiones), el período y los filtros. Así el agente no inventa cómo se calcula
la facturación ni qué es "el mes pasado".

Uso:
    from semantica import armar_consulta
    sql = armar_consulta("facturacion", ["rubro"], "mes_pasado", filtros={"moneda": "UYU"})
    con.execute("SET VARIABLE hoy = DATE '2026-11-29'")
    con.execute(sql)

La función solo arma el texto del SQL, no lo ejecuta: así se puede inspeccionar,
loguear o mostrar antes de correrlo.
"""

from functools import lru_cache
from pathlib import Path
from textwrap import indent

import yaml

RUTA_CAPA = Path(__file__).resolve().parent.parent / "semantica" / "capa_semantica.yaml"

# Lista cerrada: las condiciones llegan del agente y no tienen que poder
# meter SQL arbitrario por el operador.
OPERADORES = {">", ">=", "<", "<=", "=", "<>"}


@lru_cache
def cargar_capa(ruta=RUTA_CAPA):
    """Lee el YAML una sola vez por ruta: no cambia durante la ejecución."""
    with open(ruta, encoding="utf-8") as f:
        return yaml.safe_load(f)


# ---------------------------------------------------------------------------
# Función pública
# ---------------------------------------------------------------------------
def armar_consulta(metrica, dimensiones=(), periodo="mes_pasado", filtros=None,
                   condiciones=None, orden=None, limite=None, incluir_vacios=False, capa=None):
    """Devuelve el SQL que calcula `metrica` cortada por `dimensiones` en `periodo`.

    - dimensiones: nombres de la sección dimensiones del YAML.
    - periodo: nombre de la sección periodos del YAML.
    - filtros: {dimension: valor o lista de valores}, ej. {"moneda": "UYU"}.
    - condiciones: [(columna, operador, valor)] sobre el resultado ya agregado,
      ej. [("intentos", ">=", 100)]. Es el HAVING de los rankings con mínimo de volumen.
    - orden: [(columna, "desc"|"asc")]. Siempre se agregan las dimensiones como
      desempate, que es la convención de rankings.
    - limite: cantidad máxima de filas.
    - incluir_vacios: muestra también las categorías sin movimiento (con 0) de
      las dimensiones que tienen catálogo (motivos, códigos de rechazo, rubros).
    Las columnas del resultado son las dimensiones más las de la métrica
    (ver columnas_de_salida).
    """
    capa = capa or cargar_capa()
    _existe(capa, "metricas", metrica)
    _existe(capa, "periodos", periodo)
    dims = list(dimensiones)
    filtros = dict(filtros or {})
    for d in list(dims) + list(filtros):
        _existe(capa, "dimensiones", d)

    # Regla de moneda: un monto sin moneda es un número sin sentido. Si nadie
    # eligió una moneda con un filtro, se abre por moneda en vez de sumar UYU y USD.
    if _requiere_moneda(capa, metrica) and "moneda" not in dims and "moneda" not in filtros:
        dims.insert(0, "moneda")

    def_metrica = capa["metricas"][metrica]
    # Antes que las obligatorias: si no, quien pide solo franja_hora arregla un
    # error (falta fecha) y recién ahí se entera de este.
    _validar_dimensiones_con_fecha(capa, metrica, dims, filtros)
    for d in def_metrica.get("dimensiones_obligatorias", []):
        if d not in dims:
            raise ValueError(f"La métrica '{metrica}' necesita la dimensión '{d}'.")

    rango = _rango(capa["periodos"][periodo])
    cuerpo = _sql_metrica(capa, metrica, dims, rango, filtros, [], periodo)
    if def_metrica["tipo"] != "derivada":  # las derivadas ya completan cada lado que comparan
        # Para saber qué grupos existen no se miran los filtros de tiempo: si el
        # 18/11 no tuvo ninguna fila, "el 18/11 por hora" tiene que dar ceros.
        sin_tiempo = {d: v for d, v in filtros.items() if not _es_de_tiempo(capa, d)}
        sql_grupos = (None if sin_tiempo == filtros else
                      _sql_metrica(capa, metrica, dims, rango, sin_tiempo, [], periodo))
        cuerpo = _con_grilla(capa, metrica, cuerpo, dims, rango, filtros, sql_grupos)
    if incluir_vacios:
        cuerpo = _completar_vacios(capa, metrica, cuerpo, dims)

    columnas = dims + columnas_de_salida(capa, metrica)
    sql = f"SELECT *\nFROM (\n{indent(cuerpo, '    ')}\n) AS resultado"

    if condiciones:
        partes = []
        for columna, operador, valor in condiciones:
            _columna_valida(columna, columnas)
            if operador not in OPERADORES:
                raise ValueError(f"Operador no permitido: {operador}. Permitidos: {sorted(OPERADORES)}")
            partes.append(f"{columna} {operador} {_literal(valor)}")
        sql += "\nWHERE " + "\n  AND ".join(partes)

    claves = []
    for columna, sentido in (orden or []):
        _columna_valida(columna, columnas)
        if sentido.lower() not in ("asc", "desc"):
            raise ValueError(f"Sentido de orden no válido: {sentido}")
        # NULLS LAST: un grupo sin dato no tiene que ganar un ranking.
        claves.append(f"{columna} {sentido.upper()} NULLS LAST")
    claves += [d for d in dims if d not in [c for c, _ in (orden or [])]]
    if claves:
        sql += "\nORDER BY " + ", ".join(claves)
    if limite is not None:
        sql += f"\nLIMIT {int(limite)}"

    dias = _madurez(capa, metrica)
    if dias:
        sql = _chequeo_madurez(rango[0], dias) + "\n" + sql
    return sql


def columnas_de_salida(capa, metrica):
    """Columnas de valores que devuelve una métrica (además de las dimensiones).

    Los ratios devuelven también numerador y denominador, y las derivadas el
    valor de referencia: así se pueden poner mínimos de volumen ("al menos 100
    intentos") y se ve de dónde sale cada número.
    """
    m = capa["metricas"][metrica]
    if m["tipo"] == "simple":
        return [metrica]
    if m["tipo"] == "ratio":
        return [m["numerador"], m["denominador"], metrica]
    return _columnas_base_derivada(capa, m["metrica_base"]) + [VALOR_REFERENCIA, metrica]


# En las comparaciones, el valor de la métrica base va con nombres que dicen a
# qué período corresponde. Con "facturacion" y "facturacion_referencia" el
# modelo llegó a invertirlas (22/12: un null en facturacion lo leyó como de la
# semana anterior).
VALOR_PERIODO = "valor_periodo"
VALOR_REFERENCIA = "valor_referencia"


def _columnas_base_derivada(capa, base):
    """Columnas de la métrica base dentro de una derivada: la base pasa a
    valor_periodo; numerador y denominador (si es un ratio) quedan igual."""
    return [VALOR_PERIODO if c == base else c for c in columnas_de_salida(capa, base)]


def _es_aditiva(capa, nombre):
    # Solo las métricas simples de suma o conteo valen 0 cuando no hay filas.
    # Un promedio o una tasa sin datos no es 0: queda nulo.
    m = capa["metricas"].get(nombre)
    return (m is not None and m["tipo"] == "simple"
            and m["expresion"].strip().upper().startswith(("COUNT(", "SUM(")))


def _sin_datos_a_cero(capa, base, expresion):
    """COALESCE(expresion, 0) si la base es aditiva: ahí un nulo es "sin ventas"."""
    return f"COALESCE({expresion}, 0)" if _es_aditiva(capa, base) else expresion


def fechas_del_periodo(con, metrica, periodo, capa=None):
    """Fechas exactas del período y, en las comparaciones, de la referencia.

    El modelo calculaba mal las fechas por su cuenta (22/12: "17/11 al 23/11"
    por 16/11 al 22/11). Las calcula DuckDB con las mismas expresiones que usa
    la consulta, así que no pueden diferir. `con` tiene que tener la variable
    hoy. Las dos puntas son inclusive (en el YAML "hasta" es abierto).
    """
    capa = capa or cargar_capa()
    per = capa["periodos"][periodo]
    resultado = {"periodo": {"nombre": periodo, **_rango_texto(con, _rango(per))}}
    m = capa["metricas"][metrica]
    if m["tipo"] != "derivada":
        return resultado
    comparacion = m["comparacion"]
    if comparacion == "periodo_anterior" and "anterior" in per:
        resultado["referencia"] = {"descripcion": per["anterior"]["descripcion"],
                                   **_rango_texto(con, _rango(per["anterior"]))}
    elif comparacion == "promedio_mismo_dia_4_semanas":
        desde, hasta = _rango(per)
        resultado["referencia"] = {
            "descripcion": "Para cada día, el promedio del mismo día de la semana 7, 14, 21 "
                           "y 28 días antes. Estas son las puntas de todos esos días.",
            **_rango_texto(con, (f"({desde}) - 28", f"({hasta}) - 7"))}
    elif comparacion == "total_del_periodo":
        resultado["referencia"] = {"descripcion": "El mismo período, sin cortar por las "
                                                  "dimensiones pedidas.",
                                   **resultado["periodo"]}
        del resultado["referencia"]["nombre"]
    return resultado


DIAS_SEMANA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _rango_texto(con, rango):
    desde, hasta = con.execute(
        f"SELECT CAST(({rango[0]}) AS DATE), CAST(({rango[1]}) AS DATE) - 1").fetchone()
    def texto(d):
        return f"{d:%d/%m/%Y} ({DIAS_SEMANA[d.weekday()]})"
    return {"desde": texto(desde), "hasta": texto(hasta)}


# ---------------------------------------------------------------------------
# Armado por tipo de métrica. Cada función devuelve un SELECT con columnas
# dims + columnas_de_salida(metrica), para que se puedan anidar entre sí.
# ---------------------------------------------------------------------------
def _sql_metrica(capa, nombre, dims, rango, filtros, filtros_extra, periodo):
    tipo = capa["metricas"][nombre]["tipo"]
    if tipo == "simple":
        return _sql_simple(capa, nombre, dims, rango, filtros, filtros_extra)
    if tipo == "ratio":
        return _sql_ratio(capa, nombre, dims, rango, filtros, filtros_extra, periodo)
    if tipo == "derivada":
        return _sql_derivada(capa, nombre, dims, rango, filtros, filtros_extra, periodo)
    raise ValueError(f"Tipo de métrica desconocido: {tipo}")


def _sql_simple(capa, nombre, dims, rango, filtros, filtros_extra):
    m = capa["metricas"][nombre]
    modelo = capa["modelos"][m["modelo"]]
    columna_fecha = modelo["columna_fecha"]
    for d in dims + list(filtros):
        if d not in modelo["dimensiones"]:
            raise ValueError(f"La dimensión '{d}' no está disponible para la métrica '{nombre}' "
                             f"(modelo {m['modelo']}).")

    def dim_sql(d):
        return capa["dimensiones"][d]["sql"].replace("{fecha}", columna_fecha)

    desde, hasta = rango
    # {fecha} en un filtro es la columna de fecha del modelo de esta métrica
    # (lo usa la madurez: en cada parte del ratio, la fecha de compra).
    condiciones = [c.replace("{fecha}", columna_fecha)
                   for c in list(m.get("filtros_obligatorios", [])) + list(filtros_extra)]
    condiciones += [f"{columna_fecha} >= ({desde})", f"{columna_fecha} < ({hasta})"]
    condiciones += [_condicion(dim_sql(d), valor) for d, valor in filtros.items()]

    select = [f"{dim_sql(d)} AS {d}" for d in dims] + [f"{m['expresion']} AS {nombre}"]
    sql = ("SELECT " + ",\n       ".join(select)
           + "\nFROM " + modelo["desde"].strip().replace("\n", "\n     ")
           + "\nWHERE " + "\n  AND ".join(condiciones))
    if dims:
        sql += "\nGROUP BY " + ", ".join(str(i + 1) for i in range(len(dims)))
    return sql


def _sql_ratio(capa, nombre, dims, rango, filtros, filtros_extra, periodo):
    m = capa["metricas"][nombre]
    # Los filtros obligatorios del ratio (ej. madurez de contracargos) bajan a las
    # dos partes: si solo se filtrara una, numerador y denominador medirían
    # poblaciones distintas.
    extra = list(filtros_extra) + list(m.get("filtros_obligatorios", []))
    if m.get("madurez_dias"):
        extra.append(f"{{fecha}} < getvariable('hoy') - {int(m['madurez_dias'])}")
    num, den = m["numerador"], m["denominador"]
    sql_num = _sql_metrica(capa, num, dims, rango, filtros, extra, periodo)
    sql_den = _sql_metrica(capa, den, dims, rango, filtros, extra, periodo)

    # Se parte del denominador (LEFT JOIN): un grupo con intentos pero sin
    # rechazos tiene que aparecer con tasa 0, no desaparecer.
    select = [f"d.{d}" for d in dims]
    select += [f"COALESCE(n.{num}, 0) AS {num}", f"d.{den}",
               f"CAST(COALESCE(n.{num}, 0) AS DOUBLE) / NULLIF(d.{den}, 0) AS {nombre}"]
    return ("SELECT " + ",\n       ".join(select)
            + f"\nFROM (\n{indent(sql_den, '    ')}\n) AS d"
            + f"\nLEFT JOIN (\n{indent(sql_num, '    ')}\n) AS n ON {_cruce('n', 'd', dims)}")


def _alias_base(base, columna):
    return f"a.{columna} AS {VALOR_PERIODO}" if columna == base else f"a.{columna}"


def _sql_derivada(capa, nombre, dims, rango, filtros, filtros_extra, periodo):
    m = capa["metricas"][nombre]
    base = m["metrica_base"]
    cols_base = columnas_de_salida(capa, base)
    comparacion = m["comparacion"]

    if comparacion == "periodo_anterior":
        def_periodo = capa["periodos"][periodo]
        if "anterior" not in def_periodo:
            raise ValueError(f"El período '{periodo}' no tiene período anterior definido.")
        rango_r = _rango(def_periodo["anterior"])
        sql_a = _sql_metrica(capa, base, dims, rango, filtros, filtros_extra, periodo)
        sql_r = _sql_metrica(capa, base, dims, rango_r, filtros, filtros_extra, periodo)
        sql_a = _con_grilla(capa, base, sql_a, dims, rango, filtros)
        sql_r = _con_grilla(capa, base, sql_r, dims, rango_r, filtros)
        # FULL OUTER JOIN: un rubro que vendió solo en uno de los dos períodos
        # tiene que aparecer igual (con el otro valor nulo).
        select = [f"COALESCE(a.{d}, r.{d}) AS {d}" for d in dims]
        # Del FULL OUTER JOIN salen nulos para el período sin ventas. En montos
        # y cantidades eso es 0 (y así aumento_facturacion no queda nulo).
        select += [f"{_sin_datos_a_cero(capa, base, 'a.' + c)} AS {VALOR_PERIODO}" if c == base
                   else f"a.{c}" for c in cols_base]
        select += [f"{_sin_datos_a_cero(capa, base, 'r.' + base)} AS {VALOR_REFERENCIA}"]
        comparado = ("SELECT " + ",\n       ".join(select)
                     + f"\nFROM (\n{indent(sql_a, '    ')}\n) AS a"
                     + f"\nFULL OUTER JOIN (\n{indent(sql_r, '    ')}\n) AS r ON {_cruce('a', 'r', dims)}")

    elif comparacion == "promedio_mismo_dia_4_semanas":
        # Se calcula la serie diaria desde 28 días antes del período, para tener
        # las 4 semanas de referencia del primer día.
        desde, hasta = rango
        # Los filtros con fecha (ej. fecha = 18/11) no pueden entrar a la
        # serie: dejarían afuera los días de referencia (11/11, 04/11...) y el
        # resultado saldría vacío. Se aplican después, sobre la fecha de cada
        # fila ya comparada: "de los días comparados, mostrame este".
        # Los demás (rubro, hora_del_dia, dia_semana...) valen igual en las dos puntas.
        con_fecha = {d: v for d, v in filtros.items() if _incluye_fecha(capa, d)}
        filtros_serie = {d: v for d, v in filtros.items() if d not in con_fecha}
        rango_serie = (f"({desde}) - 28", hasta)
        sql_serie = _sql_metrica(capa, base, dims, rango_serie, filtros_serie,
                                 filtros_extra, periodo)
        # La grilla cubre también las 4 semanas de referencia: un día sin ventas
        # tiene que valer 0 en el promedio, igual que cuando es el día comparado.
        sql_serie = _con_grilla(capa, base, sql_serie, dims, rango_serie, filtros_serie)
        otras = [d for d in dims if d != "fecha"]
        cruce = ["date_diff('day', p.fecha, a.fecha) IN (7, 14, 21, 28)"]
        cruce += [f"p.{d} IS NOT DISTINCT FROM a.{d}" for d in otras]
        select = [f"a.{d}" for d in dims] + [_alias_base(base, c) for c in cols_base]
        select += [f"AVG(p.{base}) AS {VALOR_REFERENCIA}"]
        donde = [f"a.fecha >= ({desde})", f"a.fecha < ({hasta})"]
        # a.fecha ya es un día (DATE), y el mes se deriva de él con la misma
        # expresión de la dimensión.
        donde += [_condicion(capa["dimensiones"][d]["sql"].replace("{fecha}", "a.fecha"), v)
                  for d, v in con_fecha.items()]
        comparado = (f"WITH serie AS (\n{indent(sql_serie, '    ')}\n)\n"
                     "SELECT " + ",\n       ".join(select)
                     + "\nFROM serie a\nJOIN serie p ON " + "\n         AND ".join(cruce)
                     + "\nWHERE " + " AND ".join(donde)
                     + "\nGROUP BY ALL")

    elif comparacion == "total_del_periodo":
        # La referencia es la misma métrica sin cortar. Si se abrió por moneda,
        # la referencia también, para no comparar contra un total mezclado.
        dims_ref = [d for d in dims if d == "moneda"]
        sql_a = _sql_metrica(capa, base, dims, rango, filtros, filtros_extra, periodo)
        sql_a = _con_grilla(capa, base, sql_a, dims, rango, filtros)
        sql_r = _sql_metrica(capa, base, dims_ref, rango, filtros, filtros_extra, periodo)
        select = [f"a.{d}" for d in dims] + [_alias_base(base, c) for c in cols_base]
        select += [f"r.{base} AS {VALOR_REFERENCIA}"]
        comparado = ("SELECT " + ",\n       ".join(select)
                     + f"\nFROM (\n{indent(sql_a, '    ')}\n) AS a"
                     + f"\nJOIN (\n{indent(sql_r, '    ')}\n) AS r ON {_cruce('a', 'r', dims_ref)}")
    else:
        raise ValueError(f"Comparación desconocida: {comparacion}")

    formula = (m["formula"].replace("{actual}", VALOR_PERIODO)
               .replace("{referencia}", VALOR_REFERENCIA))
    return f"SELECT *,\n       {formula} AS {nombre}\nFROM (\n{indent(comparado, '    ')}\n) AS c"


# ---------------------------------------------------------------------------
# Auxiliares
# ---------------------------------------------------------------------------
def _es_de_tiempo(capa, dimension):
    # Si su expresión sale de la columna de fecha, se puede calcular sobre la grilla.
    return "{fecha}" in capa["dimensiones"][dimension]["sql"]


def _con_grilla(capa, base, sql, dims, rango, filtros, sql_grupos=None):
    """Agrega los días u horas sin movimiento, que en un GROUP BY no aparecen.

    Sin esto, un corte total de varias horas (la caída más grave) no se ve:
    esas horas no tienen filas. La grilla son todas las horas reloj del rango,
    y cada dimensión de tiempo se calcula sobre ellas con su misma expresión
    del YAML: sirve para cualquiera y no puede dar un valor distinto al de los
    datos. Los filtros de tiempo también se aplican, para no agregar ceros en
    horas o días que se dejaron afuera a propósito.

    sql_grupos: consulta de donde salen los grupos que existen (moneda,
    rubro...), si no alcanza con `sql`.
    """
    def en_grilla(d):
        return capa["dimensiones"][d]["sql"].replace("{fecha}", "h.instante")

    de_tiempo = [d for d in dims if _es_de_tiempo(capa, d)]
    if not de_tiempo:
        return sql
    otras = [d for d in dims if d not in de_tiempo]
    desde, hasta = rango
    donde = [_condicion(en_grilla(d), v) for d, v in filtros.items() if _es_de_tiempo(capa, d)]
    dias = _madurez(capa, base)
    if dias:
        # Los días no maduros se excluyen de la métrica: no son días sin ventas.
        donde.append(f"h.instante < getvariable('hoy') - {dias}")
    tiempos = ("SELECT DISTINCT " + ", ".join(f"{en_grilla(d)} AS {d}" for d in de_tiempo)
               + f"\nFROM (SELECT unnest(range(CAST(({desde}) AS TIMESTAMP), "
                 f"CAST(({hasta}) AS TIMESTAMP), INTERVAL 1 HOUR)) AS instante) AS h"
               + ("\nWHERE " + " AND ".join(donde) if donde else ""))
    # Los grupos (moneda, rubro...) salen de los datos. Sin otras dimensiones
    # queda una constante, y no se omite: si no hay ningún dato (ej. un rubro
    # mal escrito) la grilla tiene que dar vacío y no ceros que parecen reales.
    origen = f"(\n{indent(sql_grupos, '    ')}\n)" if sql_grupos else "datos"
    grupos = f"SELECT DISTINCT {', '.join(otras) or '1 AS hay_datos'} FROM {origen}"
    valores = [f"COALESCE(d.{c}, 0) AS {c}" if _es_aditiva(capa, c) else f"d.{c}"
               for c in columnas_de_salida(capa, base)]
    select = [f"t.{d}" if d in de_tiempo else f"g.{d}" for d in dims] + valores
    cruce = [f"d.{d} IS NOT DISTINCT FROM {'t' if d in de_tiempo else 'g'}.{d}" for d in dims]
    return (f"WITH datos AS (\n{indent(sql, '    ')}\n),\n"
            f"tiempos AS (\n{indent(tiempos, '    ')}\n),\n"
            f"grupos AS ({grupos})\n"
            "SELECT " + ",\n       ".join(select)
            + "\nFROM tiempos t\nCROSS JOIN grupos g\nLEFT JOIN datos d ON "
            + " AND ".join(cruce))


def _completar_vacios(capa, metrica, cuerpo, dims):
    """Agrega las categorías de catálogo que no tuvieron movimiento.

    Las claves son el producto de los catálogos de las dimensiones pedidas (y,
    para las dimensiones sin catálogo, los valores que sí aparecieron). Después
    se cruzan con el resultado con un LEFT JOIN.
    """
    partes, cubiertas = [], set()
    for catalogo in capa["catalogos"].values():
        usadas = [d for d in dims if d in catalogo["dimensiones"]]
        if usadas:
            partes.append(f"(SELECT DISTINCT {', '.join(usadas)} FROM ({catalogo['sql']}))")
            cubiertas.update(usadas)
    if not partes:
        raise ValueError("incluir_vacios necesita al menos una dimensión con catálogo: "
                         + ", ".join(d for c in capa["catalogos"].values() for d in c["dimensiones"]))
    otras = [d for d in dims if d not in cubiertas]
    if otras:
        partes.append(f"(SELECT DISTINCT {', '.join(otras)} FROM base)")

    # En una derivada, valor_periodo y valor_referencia son la métrica base.
    base = capa["metricas"][metrica].get("metrica_base")
    def valor(col):
        origen = base if col in (VALOR_PERIODO, VALOR_REFERENCIA) else col
        return f"COALESCE(b.{col}, 0) AS {col}" if _es_aditiva(capa, origen) else f"b.{col}"

    select = [f"k.{d}" for d in dims] + [valor(c) for c in columnas_de_salida(capa, metrica)]
    return (f"WITH base AS (\n{indent(cuerpo, '    ')}\n),\n"
            f"claves AS (\n    SELECT *\n    FROM {' CROSS JOIN '.join(partes)}\n)\n"
            "SELECT " + ",\n       ".join(select)
            + f"\nFROM claves k\nLEFT JOIN base b ON {_cruce('b', 'k', dims)}")


def _incluye_fecha(capa, dimension):
    return bool(capa["dimensiones"][dimension].get("incluye_fecha"))


def _validar_dimensiones_con_fecha(capa, metrica, dims, filtros):
    """Rechaza cortes y filtros con fecha en comparaciones contra otras fechas.

    "18/11 10:00" no existe en otra semana: el grupo no encuentra su par y el
    resultado sale vacío, con todo en -100 % o, peor, con una referencia
    incompleta que parece válida. Un error que diga qué usar es mejor. Qué
    dimensiones tienen fecha y qué excepciones admite cada comparación lo dice
    el YAML, así una dimensión nueva solo necesita su marca.
    """
    m = capa["metricas"][metrica]
    if m["tipo"] != "derivada":
        return
    comparacion = capa["comparaciones"][m["comparacion"]]
    if not comparacion["contra_otras_fechas"]:
        return
    cortes_ok = comparacion.get("dimensiones_alineadas", [])
    filtros_ok = comparacion.get("filtros_alineados", [])
    cortes = [d for d in dims if _incluye_fecha(capa, d) and d not in cortes_ok]
    filtrados = [d for d in filtros if _incluye_fecha(capa, d) and d not in filtros_ok]
    if not cortes and not filtrados:
        return

    usos = ([f"cortar por {', '.join(cortes)}"] if cortes else [])
    usos += [f"filtrar por {', '.join(filtrados)}"] if filtrados else []
    mensaje = (f"La métrica '{metrica}' compara contra otras fechas, y no se puede "
               f"{' ni '.join(usos)}: esos valores incluyen la fecha y no se repiten en la "
               "referencia, así que no habría contra qué comparar.")
    for d in dict.fromkeys(cortes + filtrados):
        equivalente = capa["dimensiones"][d].get("equivalente_sin_fecha")
        if equivalente:
            mensaje += f" En lugar de {d} usá {equivalente}, que no incluye la fecha."
    if "fecha" in cortes + filtrados:
        mensaje += (" Para comparar un día puntual usá desvio_facturacion_vs_4_semanas con la "
                    "dimensión fecha, o consultá la métrica base para cada fecha por separado.")
    raise ValueError(mensaje)


def _madurez(capa, nombre):
    """Días de madurez que exige la métrica (o alguna de sus partes), o None."""
    m = capa["metricas"][nombre]
    if m.get("madurez_dias"):
        return int(m["madurez_dias"])
    if m["tipo"] == "ratio":
        return _madurez(capa, m["numerador"]) or _madurez(capa, m["denominador"])
    if m["tipo"] == "derivada":
        return _madurez(capa, m["metrica_base"])
    return None


def _chequeo_madurez(desde, dias):
    """Sentencia previa que corta la ejecución si el período no está maduro.

    armar_consulta no sabe qué día es "hoy" (es una variable de la sesión de
    DuckDB), así que el chequeo lo hace DuckDB al ejecutar, con error(). Va como
    sentencia aparte y sin FROM porque así se evalúa siempre: metido dentro de la
    consulta principal, el optimizador a veces lo saltea.
    """
    mensaje = (f"'Período no maduro: los contracargos llegan hasta {dias} días después de la "
               "compra; el período más reciente evaluable termina el ' || "
               f"strftime(getvariable('hoy') - {dias + 1}, '%d/%m/%Y') || '.'")
    return (f"SELECT CASE WHEN ({desde}) >= getvariable('hoy') - {dias}\n"
            f"            THEN error({mensaje}) END AS chequeo_madurez;")


def _requiere_moneda(capa, nombre):
    m = capa["metricas"][nombre]
    if m["tipo"] == "derivada":
        return _requiere_moneda(capa, m["metrica_base"])
    if m.get("moneda") == "separar":
        return True
    if m["tipo"] == "ratio":
        return _requiere_moneda(capa, m["numerador"]) or _requiere_moneda(capa, m["denominador"])
    return False


def _rango(def_periodo):
    return def_periodo["desde"].strip(), def_periodo["hasta"].strip()


def _cruce(a, b, dims):
    # IS NOT DISTINCT FROM y no "=": con "=" un grupo con dimensión nula no cruza nunca.
    if not dims:
        return "TRUE"
    return " AND ".join(f"{a}.{d} IS NOT DISTINCT FROM {b}.{d}" for d in dims)


def _condicion(expresion, valor):
    """expresion = valor, o expresion IN (...) si es una lista."""
    if isinstance(valor, (list, tuple)):
        return f"{expresion} IN ({', '.join(_literal(v) for v in valor)})"
    return f"{expresion} = {_literal(valor)}"


def _literal(valor):
    if isinstance(valor, bool):
        raise ValueError("Valores booleanos no soportados en filtros.")
    if isinstance(valor, (int, float)):
        return str(valor)
    # Comillas simples escapadas: el valor llega de afuera y no puede cerrar el string.
    return "'" + str(valor).replace("'", "''") + "'"


def _existe(capa, seccion, nombre):
    if nombre not in capa[seccion]:
        raise ValueError(f"'{nombre}' no existe en {seccion}. Opciones: {sorted(capa[seccion])}")


def _columna_valida(columna, columnas):
    if columna not in columnas:
        raise ValueError(f"Columna '{columna}' no está en el resultado. Columnas: {columnas}")
