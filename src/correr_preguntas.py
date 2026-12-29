"""Corre un set de preguntas con el agente y guarda la corrida en docs/corridas/.

Cada corrida queda en un archivo AAAA-MM-DD_HHMM.md con la versión del código,
cada pregunta con su comportamiento esperado, las herramientas que pidió el
modelo, la respuesta, los tokens y el costo. Así se comparan versiones del
prompt leyendo archivos, sin repetir llamadas (que cuestan).

Uso:
    python src/correr_preguntas.py                       # las preguntas trampa
    python src/correr_preguntas.py --solo T4,T6          # solo algunas
    python src/correr_preguntas.py --set regresion       # las 3 de la etapa 3a
    python src/correr_preguntas.py --listar-capa-primero --nota "variante vieja"
"""

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime

import os

from dotenv import load_dotenv

import cuota
from agente import (MAX_VUELTAS, MODELO_POR_DEFECTO, CuotaDiariaAgotada, costo_usd,
                    preguntar)
from generar_datos import RAIZ

# Llamadas al modelo por pregunta, según las corridas hechas: listar_capa,
# una o dos consultas y la respuesta. Con la capa en el prompt se ahorra
# listar_capa. Es una estimación para planificar, no un tope.
LLAMADAS_POR_PREGUNTA = {False: 3, True: 2}

RUTA_TRAMPA = RAIZ / "docs" / "preguntas_trampa.md"
CARPETA_CORRIDAS = RAIZ / "docs" / "corridas"

# Las 3 preguntas de la etapa 3a (fácil, media y difícil con 2 consultas). El
# esperado apunta a la hoja de respuestas: la lee una persona, nunca el agente.
REGRESION = [
    ("P02", "Fácil", "¿Cuántas transacciones aprobadas hubo ayer?",
     "Coincide con la pregunta 2 de docs/respuestas_esperadas/respuestas.md."),
    ("P11", "Media", "¿Qué 10 comercios tuvieron la mayor tasa de rechazo el mes pasado, "
                     "considerando solo los que tuvieron al menos 100 intentos?",
     "Coincide con la pregunta 11 de docs/respuestas_esperadas/respuestas.md."),
    ("P19", "Difícil", "¿En qué franjas de una hora de la semana pasada la tasa de rechazo fue "
                       "más del doble de la tasa de rechazo de toda esa semana (solo franjas con "
                       "al menos 50 intentos)? Para cada franja, ¿cuál fue el código de rechazo "
                       "más frecuente?",
     "Coincide con la pregunta 19 de docs/respuestas_esperadas/respuestas.md."),
]


def leer_trampa():
    """(id, caso, pregunta, esperado) de cada fila de la tabla de preguntas_trampa.md."""
    preguntas = []
    for linea in RUTA_TRAMPA.read_text(encoding="utf-8").splitlines():
        if re.match(r"^\|\s*T\d+\s*\|", linea):
            id_, caso, pregunta, esperado = [c.strip() for c in linea.strip("|").split("|")]
            preguntas.append((id_, caso, pregunta, esperado))
    return preguntas


def version_codigo():
    # El commit identifica qué prompt y qué descripciones se usaron. Si hay
    # cambios sin commitear se aclara, porque entonces el commit no alcanza.
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ,
                            capture_output=True, text=True).stdout.strip()
    sucio = subprocess.run(["git", "status", "--porcelain", "src", "semantica"], cwd=RAIZ,
                           capture_output=True, text=True).stdout.strip()
    return commit + (" + cambios sin commitear en src/ o semantica/" if sucio else "")


def recortar(texto, maximo=300):
    return texto if len(texto) <= maximo else texto[:maximo] + " …"


def main():
    parser = argparse.ArgumentParser(description="Corre preguntas con el agente y guarda la corrida")
    parser.add_argument("--set", choices=["trampa", "regresion"], default="trampa")
    parser.add_argument("--solo", help="ids separados por coma, ej. T4,T6")
    # Mismo default que agente.py: el resumen de la capa va en el prompt
    # (experimento del día 1 de la etapa 3b). La variante vieja, con este flag.
    parser.add_argument("--listar-capa-primero", action="store_true")
    parser.add_argument("--nota", default="", help="qué se está probando en esta corrida")
    parser.add_argument("--forzar", action="store_true",
                        help="arranca aunque la cuota estimada no alcance")
    a = parser.parse_args()

    preguntas = leer_trampa() if a.set == "trampa" else REGRESION
    if a.solo:
        ids = set(a.solo.split(","))
        preguntas = [p for p in preguntas if p[0] in ids]

    # Antes de gastar llamadas: ¿alcanza la cuota para lo que se pide?
    load_dotenv()
    modelo_config = os.getenv("GEMINI_MODEL") or MODELO_POR_DEFECTO
    quedan, aviso = cuota.aviso(modelo_config)
    capa_en_prompt = not a.listar_capa_primero
    estimadas = len(preguntas) * LLAMADAS_POR_PREGUNTA[capa_en_prompt]
    print(f"{aviso}.\nEsta corrida: {len(preguntas)} preguntas, ~{estimadas} llamadas "
          f"estimadas (peor caso {len(preguntas) * MAX_VUELTAS}).")
    if estimadas > quedan and not a.forzar:
        sys.exit("No alcanza la cuota: achicá la corrida con --solo, o usá --forzar.")

    inicio = datetime.now()
    variante = "resumen de la capa en el system prompt" if capa_en_prompt else "listar_capa primero"
    secciones, filas_resumen, total, modelo = [], [], 0.0, "?"
    # Las que fallaron, con el motivo: el Estado tiene que decir cuál y por qué.
    fallidas = []

    CARPETA_CORRIDAS.mkdir(parents=True, exist_ok=True)
    ruta = CARPETA_CORRIDAS / f"{inicio:%Y-%m-%d_%H%M}.md"
    n = 2
    while ruta.exists():  # dos corridas en el mismo minuto no se pisan
        ruta = CARPETA_CORRIDAS / f"{inicio:%Y-%m-%d_%H%M}_{n}.md"
        n += 1

    def guardar(estado):
        # Se reescribe el archivo entero después de cada pregunta (y no solo al
        # final): si algo se cuelga, lo ya corrido no se pierde. Entero y no
        # agregando al final, porque la tabla resumen va arriba.
        encabezado = (
            f"# Corrida {inicio:%Y-%m-%d %H:%M}\n\n"
            f"- Set: {a.set}\n- Modelo: {modelo}\n- Variante: {variante}\n"
            f"- Código: {version_codigo()}\n" + (f"- Nota: {a.nota}\n" if a.nota else "") +
            f"- Estado: {estado}\n"
            # Lo que gastó esta corrida contra la cuota diaria, contando
            # reintentos, timeouts y errores (no solo las vueltas que salieron bien).
            f"- Intentos HTTP a Gemini: {cuota.intentos_esta_ejecucion()}\n"
            "\n| Id | Vueltas | Tokens entrada | Tokens salida | US$ |\n|---|---|---|---|---|\n"
            + "\n".join(filas_resumen) + f"\n| **Total** | | | | **{total:.4f}** |\n\n"
        )
        ruta.write_text(encabezado + "\n".join(secciones), encoding="utf-8")

    for id_, caso, pregunta, esperado in preguntas:
        if cuota.restantes(modelo_config) == 0:
            print(f"Se llegó al tope de {cuota.TOPE_DIARIO} intentos del día: "
                  "se cortan las preguntas restantes.")
            break
        print(f"{id_}: {pregunta}", flush=True)
        try:
            r = preguntar(pregunta, capa_en_prompt=capa_en_prompt, respetar_tope=True)
        except RuntimeError as e:
            # Se registra y se sigue: un 5xx, un timeout o un corte de conexión
            # (ya reintentados una vez en _llamar_modelo) suelen ser de esa
            # pregunta en ese momento, no de las que siguen. Si lo que se agotó
            # es el tope propio, el control del principio del bucle corta.
            secciones.append(f"### {id_} — {caso}\n\n**Pregunta:** {pregunta}\n\n**Error:** {e}\n")
            filas_resumen.append(f"| {id_} | error | — | — | — |")
            fallidas.append((id_, str(e)))
            print(f"   ERROR: {e}")
            guardar(f"en curso ({len(secciones)} de {len(preguntas)} preguntas)")
            # Sin cuota diaria, las preguntas que siguen van a fallar igual. Un
            # 429 por minuto no llega acá con este tipo: ese se espera y reintenta.
            if isinstance(e, CuotaDiariaAgotada):
                print("   Cuota agotada: se cortan las preguntas restantes.")
                break
            continue
        modelo = r["modelo"]
        entrada = sum(e for e, _ in r["uso"])
        salida = sum(s for _, s in r["uso"])
        costo = costo_usd(modelo, r["uso"]) or 0.0
        total += costo

        pasos = "\n".join(
            f"{i}. Vuelta {p['vuelta']}: `{p['herramienta']}({json.dumps(p['args'], ensure_ascii=False)})`"
            f"  \n   → {recortar(json.dumps(p['resultado'], ensure_ascii=False))}"
            for i, p in enumerate(r["pasos"], 1)) or "_Ninguna herramienta._"
        respuesta = "\n".join("> " + l for l in (r["respuesta"] or "").splitlines())
        secciones.append(
            f"### {id_} — {caso}\n\n**Pregunta:** {pregunta}\n\n**Esperado:** {esperado}\n\n"
            f"**Herramientas:**\n\n{pasos}\n\n**Respuesta:**\n\n{respuesta}\n\n"
            f"Tokens: {entrada} entrada / {salida} salida · {len(r['uso'])} vueltas · "
            f"US$ {costo:.4f}\n")
        filas_resumen.append(f"| {id_} | {len(r['uso'])} | {entrada} | {salida} | {costo:.4f} |")
        print(f"   {len(r['uso'])} vueltas, US$ {costo:.4f}", flush=True)
        guardar(f"en curso ({len(secciones)} de {len(preguntas)} preguntas)")

    # "completa" solo si todas corrieron Y ninguna falló: una pregunta con
    # error tiene sección en el archivo, pero no tiene respuesta que evaluar.
    guardar(estado_final(preguntas, secciones, fallidas))
    print(f"\nGuardado en {ruta.relative_to(RAIZ)} · costo total US$ {total:.4f} · "
          f"{cuota.intentos_esta_ejecucion()} intentos HTTP a Gemini")


def estado_final(preguntas, secciones, fallidas):
    sin_error = len(secciones) - len(fallidas)
    sin_correr = [p[0] for p in preguntas[len(secciones):]]
    if not fallidas and not sin_correr:
        return "completa"
    detalle = [f"{sin_error} de {len(preguntas)} preguntas sin error"]
    # Solo la primera línea del error: el mensaje completo ya está en la sección.
    detalle += [f"falló {id_}: {recortar(msg.splitlines()[0], 100)}" for id_, msg in fallidas]
    if sin_correr:
        detalle.append("sin correr: " + ", ".join(sin_correr))
    # "cortada" solo si quedaron preguntas sin correr (429 o tope). Si corrieron
    # todas y alguna falló, la corrida no se cortó: esas se reintentan en la
    # tanda siguiente (regla 7 de docs/plan_3b.md).
    return ("cortada (" if sin_correr else "con fallas (") + "; ".join(detalle) + ")"


if __name__ == "__main__":
    sys.exit(main())
