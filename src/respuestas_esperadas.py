"""Corre las consultas de sql/pNN.sql y guarda las respuestas esperadas.

Es la "verdad" contra la que se va a evaluar al agente. El resultado queda en
docs/respuestas_esperadas/respuestas.md (carpeta que el agente nunca lee).

Uso:  python src/respuestas_esperadas.py
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import duckdb

# La fecha de referencia sale del generador: si cambia ahí, cambia acá sola.
from generar_datos import FECHA_REFERENCIA, RAIZ, RUTA_DB

CARPETA_SQL = RAIZ / "sql"
RUTA_SALIDA = RAIZ / "docs" / "respuestas_esperadas" / "respuestas.md"


def formatear(valor):
    if valor is None:
        return "—"
    if isinstance(valor, (float, Decimal)):
        return f"{valor:.2f}"
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%d %H:%M")
    if isinstance(valor, date):
        return valor.isoformat()
    return str(valor)


def tabla_markdown(columnas, filas):
    if not filas:
        return "_Sin resultados._"
    lineas = ["| " + " | ".join(columnas) + " |",
              "|" + "---|" * len(columnas)]
    lineas += ["| " + " | ".join(formatear(v) for v in fila) + " |" for fila in filas]
    return "\n".join(lineas)


def main():
    # Modo lectura: este script consulta, nunca modifica la base.
    con = duckdb.connect(str(RUTA_DB), read_only=True)
    con.execute(f"SET VARIABLE hoy = DATE '{FECHA_REFERENCIA}'")

    secciones = []
    for archivo in sorted(CARPETA_SQL.glob("p*.sql")):
        sql = archivo.read_text(encoding="utf-8")
        # El texto de la pregunta son los comentarios del principio, hasta la
        # primera línea "--" vacía (puede ocupar varias líneas).
        partes = []
        for linea in sql.splitlines():
            texto = linea.removeprefix("--").strip()
            if not linea.startswith("--") or not texto:
                break
            partes.append(texto)
        pregunta = " ".join(partes)
        cursor = con.execute(sql)
        columnas = [d[0] for d in cursor.description]
        filas = cursor.fetchall()

        secciones.append(f"## {pregunta}\n\nConsulta: `sql/{archivo.name}`\n\n{tabla_markdown(columnas, filas)}")
        print(f"\n{pregunta}\n{tabla_markdown(columnas, filas)}")
    con.close()

    encabezado = (
        "# Respuestas esperadas del set v1\n\n"
        "> **El agente NUNCA debe leer esta carpeta.** Generado por `src/respuestas_esperadas.py`; "
        "no editar a mano.\n\n"
        f"Fecha de referencia (\"hoy\"): **{FECHA_REFERENCIA}**. Ayer: {FECHA_REFERENCIA - timedelta(days=1)}.\n"
    )
    RUTA_SALIDA.parent.mkdir(parents=True, exist_ok=True)
    RUTA_SALIDA.write_text(encabezado + "\n" + "\n\n".join(secciones) + "\n", encoding="utf-8")
    print(f"\nGuardado en {RUTA_SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
