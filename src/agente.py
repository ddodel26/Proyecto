"""Agente de línea de comandos que contesta preguntas de negocio con la capa semántica.

El bucle de tool calling está escrito a mano (sin frameworks) para ver cómo
funciona por dentro:
  1. Se le manda al modelo la pregunta, el system prompt y las herramientas.
  2. Si el modelo pide herramientas, las ejecutamos nosotros y le devolvemos
     el resultado. El modelo nunca toca la base: solo pide.
  3. Se repite hasta que el modelo responde con texto o se llega al límite.

Uso:
    python src/agente.py "¿Cuánto se facturó la semana pasada?"
    python src/agente.py "..." --traza     # muestra cada paso
    python src/agente.py --chat            # conversación con repreguntas

El modelo sale de GEMINI_MODEL en .env (por defecto, MODELO_POR_DEFECTO).
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import date, datetime
from decimal import Decimal

import duckdb
import httpx2
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

import cuota
from generar_datos import FECHA_REFERENCIA, RUTA_DB
from semantica import (OPERADORES, armar_consulta, cargar_capa, columnas_de_salida,
                       fechas_del_periodo)

# Flash y no Flash-Lite: el agente tiene que elegir entre varias métricas,
# encadenar consultas y reaccionar a errores. Y no Pro: el razonamiento difícil
# (cómo se calcula cada cosa) ya está resuelto en la capa semántica.
MODELO_POR_DEFECTO = "gemini-3.8-flash"

# Tope de llamadas al modelo por pregunta, para que un modelo que se trabe
# pidiendo herramientas no gaste sin fin. 12 y no 8: un "por qué" encadena varios
# cortes, y el 29/12 el del 18/11 llegó a la octava sin haber terminado. Es un
# techo, no un objetivo: una pregunta simple sigue usando 2 o 3.
MAX_VUELTAS = 12

# Segundos máximos de espera por una respuesta de Gemini. Sin tope, una llamada
# colgada frena todo sin avisar (pasó en la tanda del 13/12).
# Ojo: el SDK no solo corta del lado nuestro, también manda este valor al
# servidor (header X-Server-Timeout) y Google lo usa como deadline. Si no
# termina a tiempo devuelve 504 "Deadline expired" (T6 el 15/12, T7 y T8 el
# 17/12). Con 90 s se cortaban vueltas que no eran largas (<1.000 tokens de
# salida, thinking incluido) sino que esperaban en una cola saturada (el mismo
# día hubo 503 "high demand"). Esperar más no gasta cuota: lo que la gasta es
# el reintento. Por eso se sube el tiempo y no se limita el thinking.
# Confirmado el 20/12 con T5, que había dado 4 veces 504: cada vuelta tardó
# 60-80 s con menos de 300 tokens de thinking. La demora es de la cola de
# Google, no del razonamiento.
TIMEOUT_GEMINI_S = 180

# Espera ante un 429 por minuto si Google no dice cuánto: un minuto entero
# alcanza seguro para que se renueve ese límite.
ESPERA_429_S = 60

# Tope de filas que se le devuelven al modelo: cada fila son tokens que se
# reenvían en todas las vueltas siguientes.
MAX_FILAS = 200

# Ante un resultado vacío se le muestran al modelo los valores que sí existen
# para cada filtro. Con 30 entran todos los rubros; los comercios se cortan.
MAX_VALORES_EXISTENTES = 30

# Se agrega al último turno cuando se llega a MAX_VUELTAS: en esa llamada el
# modelo ya no puede pedir herramientas, así que tiene que cerrar con lo que hay.
AVISO_ULTIMA_VUELTA = (
    "Llegaste al máximo de consultas para esta pregunta y no podés hacer más. "
    "Respondé ahora con lo que encontraste hasta acá: empezá diciendo que es una "
    "respuesta parcial, da lo que sí está respaldado por los datos y aclará qué quedó "
    "sin verificar o qué consulta faltaría.")

# USD por millón de tokens (entrada, salida), Standard, de la página oficial de
# precios de Gemini (consultada el 12/12/2026). La salida incluye los tokens de
# "thinking". Ojo: el 1/1/2027 estos precios se duplican (1,50 / 7,50).
PRECIOS_USD_POR_MILLON = {
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.6-flash": (0.75, 3.75),
}

# Por defecto el resumen de la capa va en el system prompt: en el experimento
# del día 1 de la etapa 3b acertó las 3 preguntas de regresión con 7 llamadas
# en vez de 10. En el plan gratuito lo que limita son las llamadas por día, no
# los tokens. La variante vieja (listar_capa primero) queda con un flag.
def armar_system_prompt(datos_desde, datos_hasta, capa_en_prompt=True):
    """El prompt se arma al arrancar: el rango de datos sale de la base, no de un
    texto fijo, para que siga siendo cierto si se regeneran los datos."""
    if capa_en_prompt:
        inicio = ("- Abajo tenés un resumen de la capa semántica. Usá listar_capa solo si\n"
                  "  necesitás más detalle. No inventes fórmulas: cada métrica ya define cómo se calcula.")
        anexo = "\n" + resumen_capa_compacto()
    else:
        inicio = ("- Empezá con listar_capa para ver qué métricas, dimensiones y períodos existen.\n"
                  "  No inventes fórmulas: cada métrica ya define cómo se calcula.")
        anexo = ""
    return PLANTILLA_PROMPT.format(
        hoy=f"{FECHA_REFERENCIA:%d/%m/%Y}",
        desde=f"{datos_desde:%d/%m/%Y}", hasta=f"{datos_hasta:%d/%m/%Y}",
        inicio=inicio) + anexo


PLANTILLA_PROMPT = """Sos un analista de datos de medios de pago (tarjetas de crédito en Uruguay).
Contestás preguntas de negocio usando SOLO los datos que devuelven tus herramientas.

Fecha de hoy: {hoy}. "Ayer", "la semana pasada" o "el mes pasado"
se cuentan desde esa fecha, y las herramientas ya la usan.
Hay datos de transacciones desde el {desde} hasta el {hasta}. Si te piden algo
fuera de ese rango, decí que no hay datos y desde cuándo los hay.

Cómo trabajar:
{inicio}
- Después usá consultar_metrica. Si una pregunta necesita varias métricas, hacé
  varias consultas.
- Si una herramienta devuelve un error, leelo: puede indicar parámetros mal
  elegidos (corregilos y volvé a consultar) o un límite de los datos
  (explicáselo al usuario). No repitas la misma consulta sin cambiar nada.
- Si una consulta no devuelve filas, no es un 0: mirá el "aviso" y los
  "valores_existentes". Si un filtro usó un valor que no existe (ej. mal
  escrito), reformulá con el valor correcto y decí que lo corregiste. Si de
  verdad no hay datos, decilo así.
- Para un día puntual, usá un período que lo contenga y filtrá la dimensión
  fecha con 'AAAA-MM-DD'.
- En una conversación, una repregunta corta ("¿y por rubro?", "¿y el mes
  anterior?") sigue a la anterior: misma métrica, período y filtros, salvo lo
  que cambia. Decí en la respuesta qué entendiste.
- Si la pregunta es ambigua, o pide algo que la capa no tiene (un período, una
  métrica o un corte que no existe), decilo y explicá qué falta. No adivines.
- Excepción: si la métrica pedida no existe pero sale exacta de una cuenta con
  métricas que sí existen (ej. tasa de aprobación = aprobadas / intentos, o
  1 − tasa de rechazo), consultalas, hacé la cuenta y da el resultado, aclarando
  que no es una métrica de la capa y cómo la calculaste. Si no sale exacta
  (ej. clientes únicos no se deducen de cantidad de transacciones), no la
  reemplaces por otra.
- Nunca inventes un número que no salió de una herramienta o de una cuenta
  explícita con esos números.

Preguntas de "por qué" (ej. por qué cayó o subió algo):
- Primero confirmá el hecho: medí el valor y comparalo contra una referencia
  normal (ej. el mismo día de la semana en semanas anteriores). Si no hubo un
  cambio fuera de lo normal, decilo y no busques una causa.
- Después abrilo por una dimensión a la vez (rubro, comercio, franja horaria,
  moneda...), siempre contra la misma referencia, y buscá dónde se concentra la
  diferencia. Seguí abriendo por ahí hasta encontrar dónde está.
- Si la diferencia está repartida parejo entre todas las categorías de un
  corte, ese corte no la explica: decilo y probá otro. Eso también es un hallazgo.
- Para separar volumen de rechazos, mirá intentos y tasa de rechazo además
  de la facturación: no es lo mismo que no haya habido compras que que se
  hayan rechazado.
- Pedí solo las filas que necesitás (filtros, orden y límite): cada resultado
  se reenvía en todas las vueltas siguientes.
- En la respuesta, separá lo que muestran los datos (dónde y cuánto) de lo que
  es una hipótesis sobre la causa: los datos no dicen por qué pasó algo.

Cómo responder:
- En español, breve, empezando por la respuesta.
- Números al estilo uruguayo: punto de miles y coma decimal (1.234.567,89).
  Montos con su moneda: "$ 1.234,50" para pesos y "US$ 1.234,50" para dólares.
  Nunca sumes pesos con dólares. Si piden un total ("en total", "todo junto")
  y hay montos en las dos monedas, dalos por separado y decí explícitamente que
  no se suman porque los datos no tienen cotización para convertirlos.
- Las tasas y variaciones vienen como proporción (0,0929): mostralas como
  porcentaje con dos decimales (9,29 %).
- Aclará en una línea qué período y qué criterio usaste. Las fechas, copialas
  textuales de "periodo" y "referencia" del resultado: no las calcules vos.
- En las comparaciones, valor_periodo es el período pedido y valor_referencia
  el de comparación. No los inviertas.
"""


def resumen_capa_compacto():
    """Versión corta de listar_capa para el system prompt: una línea por cosa."""
    capa = cargar_capa()
    lineas = ["Métricas (nombre [tipo]: descripción → columnas del resultado):"]
    for nombre, m in capa["metricas"].items():
        lineas.append(f"- {nombre} [{m['tipo']}]: {m['descripcion'].strip()} → "
                      f"{', '.join(columnas_de_salida(capa, nombre))}")
    lineas.append("Dimensiones: " + ", ".join(capa["dimensiones"]))
    # Acá van solo los nombres, y "franja_hora" no dice que trae la fecha. Sin
    # esta línea el modelo lo descubriría con un error, que cuesta una llamada.
    con_fecha = [d + (f" (sin fecha: {v['equivalente_sin_fecha']})"
                      if "equivalente_sin_fecha" in v else "")
                 for d, v in capa["dimensiones"].items() if v.get("incluye_fecha")]
    lineas.append("Incluyen una fecha concreta, y no sirven para comparar contra otras fechas "
                  "(salvo fecha en desvio_facturacion_vs_4_semanas): " + ", ".join(con_fecha))
    lineas.append("Períodos:")
    for nombre, per in capa["periodos"].items():
        anterior = f" (anterior: {per['anterior']['descripcion']})" if "anterior" in per else ""
        lineas.append(f"- {nombre}: {per['descripcion'].strip()}{anterior}")
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Herramientas: lo que se ejecuta de verdad
# ---------------------------------------------------------------------------
def abrir_base():
    """Abre la base como la necesitan las herramientas. Devuelve (con, desde, hasta),
    con el rango de fechas de las transacciones. La usan el agente y el servidor
    MCP: así la solo lectura y el "hoy" no dependen de quién pregunte."""
    # SOLO LECTURA: aunque el SQL lo arma la capa, la conexión no permite
    # escribir. Es la última barrera si algo se escapa.
    con = duckdb.connect(str(RUTA_DB), read_only=True)
    con.execute(f"SET VARIABLE hoy = DATE '{FECHA_REFERENCIA}'")
    desde, hasta = con.execute(
        "SELECT CAST(MIN(fecha_hora) AS DATE), CAST(MAX(fecha_hora) AS DATE) FROM transacciones"
    ).fetchone()
    return con, desde, hasta


def listar_capa():
    """Métricas, dimensiones y períodos disponibles, en lenguaje de negocio."""
    capa = cargar_capa()
    return {
        "metricas": {
            nombre: {
                "tipo": m["tipo"],
                "descripcion": m["descripcion"].strip(),
                # Sin las columnas, el modelo no sabría cómo se llama "intentos"
                # para pedir un mínimo de volumen en condiciones u orden.
                "columnas_resultado": columnas_de_salida(capa, nombre),
            }
            for nombre, m in capa["metricas"].items()
        },
        "dimensiones": {n: d["descripcion"] for n, d in capa["dimensiones"].items()},
        "periodos": {
            n: p["descripcion"].strip()
            + (f" Período anterior: {p['anterior']['descripcion']}" if "anterior" in p else "")
            for n, p in capa["periodos"].items()
        },
    }


def consultar_metrica(con, args, traza):
    """Pasa los argumentos del modelo (JSON) al formato de armar_consulta y ejecuta."""
    sql = armar_consulta(
        metrica=args["metrica"],
        periodo=args["periodo"],
        dimensiones=args.get("dimensiones", []),
        filtros={f["dimension"]: (f["valores"][0] if len(f["valores"]) == 1 else f["valores"])
                 for f in args.get("filtros", [])},
        condiciones=[(c["columna"], c["operador"], c["valor"]) for c in args.get("condiciones", [])],
        orden=[(o["columna"], o["sentido"]) for o in args.get("orden", [])],
        limite=args.get("limite"),
        incluir_vacios=args.get("incluir_vacios", False),
    )
    if traza:
        print(f"    SQL armado:\n{_sangria(sql, 6)}")
    cursor = con.execute(sql)
    columnas = [d[0] for d in cursor.description]
    filas = cursor.fetchmany(MAX_FILAS + 1)
    return {
        # Las fechas exactas van con cada resultado: el modelo las calculaba
        # mal por su cuenta. Primero, para que las lea antes que las filas.
        **fechas_del_periodo(con, args["metrica"], args["periodo"]),
        "columnas": columnas,
        "filas": [[_a_json(v) for v in fila] for fila in filas[:MAX_FILAS]],
        # Si se cortó, el modelo tiene que saberlo para no presentar un parcial como total.
        "truncado": len(filas) > MAX_FILAS,
    }


# ---------------------------------------------------------------------------
# Descripción de las herramientas para el modelo (lo único que el modelo ve)
# ---------------------------------------------------------------------------
def declarar_herramientas():
    capa = cargar_capa()
    # Los enum salen del YAML: el modelo no puede pedir una métrica que no
    # existe, y una métrica nueva en el YAML aparece sola acá.
    metricas = sorted(capa["metricas"])
    dimensiones = sorted(capa["dimensiones"])
    periodos = sorted(capa["periodos"])
    con_catalogo = sorted({d for c in capa["catalogos"].values() for d in c["dimensiones"]})

    listar = types.FunctionDeclaration(
        name="listar_capa",
        description="Devuelve las métricas (con tipo, descripción y columnas del resultado), "
                    "las dimensiones y los períodos disponibles. Llamala antes de consultar.",
        parameters_json_schema={"type": "object", "properties": {}},
    )
    consultar = types.FunctionDeclaration(
        name="consultar_metrica",
        description=(
            "Calcula una métrica de la capa semántica, cortada por dimensiones, en un período, "
            "y devuelve las filas. Las tasas y variaciones vienen como proporción (0,05 = 5 %). "
            "Las métricas de montos se abren por moneda salvo que se filtre una moneda. "
            "El resultado trae las fechas exactas en 'periodo' (y en 'referencia' si la "
            "métrica compara). En las métricas que comparan, valor_periodo es el período "
            "pedido y valor_referencia contra qué se compara; en montos y cantidades, 0 = "
            "sin movimiento. Si se corta por fecha u hora, salen también las que no tuvieron "
            "movimiento: 0 en montos y cantidades, nulo en tasas y promedios."
        ),
        parameters_json_schema={
            "type": "object",
            "properties": {
                "metrica": {"type": "string", "enum": metricas},
                "periodo": {"type": "string", "enum": periodos},
                "dimensiones": {
                    "type": "array", "items": {"type": "string", "enum": dimensiones},
                    "description": "Cortes del resultado (GROUP BY). Vacío = un solo total.",
                },
                "filtros": {
                    "type": "array",
                    "description": "Filtros sobre dimensiones, ej. moneda = UYU.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "dimension": {"type": "string", "enum": dimensiones},
                            "valores": {"type": "array", "items": {"type": "string"},
                                        "description": "Uno o más valores aceptados."},
                        },
                        "required": ["dimension", "valores"],
                    },
                },
                "condiciones": {
                    "type": "array",
                    "description": "Condiciones sobre columnas del resultado ya agregado, "
                                   "ej. intentos >= 100 o tasa_rechazo > 0.05.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "columna": {"type": "string"},
                            "operador": {"type": "string", "enum": sorted(OPERADORES)},
                            "valor": {"type": "number"},
                        },
                        "required": ["columna", "operador", "valor"],
                    },
                },
                "orden": {
                    "type": "array",
                    "description": "Orden del resultado. Los empates se desempatan por las dimensiones.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "columna": {"type": "string"},
                            "sentido": {"type": "string", "enum": ["asc", "desc"]},
                        },
                        "required": ["columna", "sentido"],
                    },
                },
                "limite": {"type": "integer", "description": "Máximo de filas (ej. 10 para un top 10)."},
                "incluir_vacios": {
                    "type": "boolean",
                    "description": "Mostrar también categorías sin movimiento (en 0). Solo con "
                                   f"dimensiones de catálogo: {', '.join(con_catalogo)}.",
                },
            },
            "required": ["metrica", "periodo"],
        },
    )
    return [types.Tool(function_declarations=[listar, consultar])]


# ---------------------------------------------------------------------------
# El bucle
# ---------------------------------------------------------------------------
def ejecutar_herramienta(con, nombre, args, traza):
    # Los errores vuelven al modelo como resultado y no cortan el programa: un
    # "período no maduro" o una dimensión mal elegida es información para él.
    # Se atrapa cualquier excepción, no solo las esperables: un argumento con un
    # tipo raro (ej. un texto donde va un número) no puede tirar abajo una
    # sesión de chat entera. El tipo va en el mensaje para poder diagnosticarlo.
    try:
        if nombre == "listar_capa":
            return listar_capa()
        if nombre == "consultar_metrica":
            resultado = consultar_metrica(con, args, traza)
            # "Sin datos" no es solo cero filas: un total sin cortes sobre nada
            # (SUM de ninguna fila) devuelve una fila con NULL.
            if all(v is None for fila in resultado["filas"] for v in fila):
                resultado.update(explicar_vacio(con, args))
            return resultado
        return {"error": f"Herramienta desconocida: {nombre}"}
    except (ValueError, KeyError, duckdb.Error) as e:
        return {"error": str(e)}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def explicar_vacio(con, args):
    """Un resultado vacío sin explicación invita al modelo a decir "0" o a
    inventar. Se le dice qué significa y, para cada filtro, qué valores existen
    en ese período, así puede ver si escribió mal un valor y reformular."""
    aviso = {"aviso": ("La consulta no devolvió datos (sin filas, o solo nulos): ningún dato cumple el período, los "
                       "filtros y las condiciones pedidos. No es lo mismo que un valor 0. "
                       "Revisá que los valores de los filtros existan (abajo, los que hay).")}
    capa = cargar_capa()
    simple = _metrica_simple_de(capa, args["metrica"])
    existentes = {}
    for f in args.get("filtros", []):
        d = f["dimension"]
        try:
            # La lista sale de la misma capa (una métrica simple del mismo
            # modelo, cortada por esa dimensión): respeta el período, el modelo
            # de la métrica y los demás filtros, sin SQL escrito a mano.
            otros = {o["dimension"]: o["valores"] for o in args.get("filtros", [])
                     if o["dimension"] != d and o["valores"]}
            # Sin LIMIT en el SQL: con la columna moneda cada valor puede venir
            # dos veces, así que se cortan después de sacar repetidos.
            # > 0: cortando por fecha u hora, la capa también devuelve las que no
            # tuvieron movimiento, y esas no son valores con datos.
            sql = armar_consulta(simple, dimensiones=[d], periodo=args["periodo"], filtros=otros,
                                 condiciones=[(simple, ">", 0)])
            cursor = con.execute(sql)
            # Por nombre y no por posición: en métricas de montos la capa
            # agrega la columna moneda adelante (el 22/12 se listaban monedas
            # en vez de rubros por leer la primera columna).
            i = [c[0] for c in cursor.description].index(d)
            valores = list(dict.fromkeys(_a_json(fila[i]) for fila in cursor.fetchall()))
        except Exception:
            continue  # es una ayuda: si no se puede armar, va solo el aviso
        if len(valores) > MAX_VALORES_EXISTENTES:
            valores = valores[:MAX_VALORES_EXISTENTES] + ["(hay más)"]
        existentes[d] = valores
    if existentes:
        aviso["valores_existentes"] = existentes
    return aviso


def _metrica_simple_de(capa, nombre):
    # Para listar valores alcanza con contar filas del mismo modelo: un ratio
    # se cuenta con su denominador y una derivada con su métrica base.
    m = capa["metricas"][nombre]
    if m["tipo"] == "ratio":
        return _metrica_simple_de(capa, m["denominador"])
    if m["tipo"] == "derivada":
        return _metrica_simple_de(capa, m["metrica_base"])
    return nombre


class Sesion:
    """Una conversación con el agente: cliente, conexión, config e historial.

    El modelo no recuerda nada entre llamadas. La "memoria" es el historial,
    que se le reenvía completo en cada llamada. Una pregunta suelta es una
    sesión de un solo turno; en el modo --chat, cada repregunta se agrega al
    mismo historial, así "¿y por rubro?" ve la pregunta y los datos anteriores.

    respetar_tope: si es True, no manda ningún intento HTTP una vez alcanzado
    el tope diario propio (cuota.TOPE_DIARIO), ni siquiera a mitad de la
    pregunta. Lo usa correr_preguntas.py; el uso manual solo avisa.
    cliente: para las pruebas sin cuota (un modelo falso); None = Gemini.
    """

    def __init__(self, traza=False, capa_en_prompt=True, respetar_tope=False, cliente=None):
        load_dotenv()
        self.modelo = os.getenv("GEMINI_MODEL") or MODELO_POR_DEFECTO
        self.traza = traza
        self.respetar_tope = respetar_tope
        # Toma GEMINI_API_KEY del entorno. El timeout va en milisegundos.
        # attempts=1: el SDK no reintenta por su cuenta. En la versión actual ya es
        # así por defecto, pero se deja explícito para que una actualización no
        # agregue reintentos invisibles: cada intento gasta cuota y lo tenemos que
        # contar nosotros (ver _llamar_modelo).
        self.cliente = cliente or genai.Client(http_options=types.HttpOptions(
            timeout=TIMEOUT_GEMINI_S * 1000,
            retry_options=types.HttpRetryOptions(attempts=1)))

        self.con, datos_desde, datos_hasta = abrir_base()
        system_prompt = armar_system_prompt(datos_desde, datos_hasta, capa_en_prompt)
        self.config = types.GenerateContentConfig(system_instruction=system_prompt,
                                                  tools=declarar_herramientas())
        # Para la última vuelta: mismas herramientas declaradas (el historial
        # tiene llamadas a ellas), pero con mode NONE el modelo no puede pedir
        # otra y tiene que contestar con texto.
        self.config_sin_herramientas = self.config.model_copy(update={
            "tool_config": types.ToolConfig(function_calling_config=types.FunctionCallingConfig(
                mode=types.FunctionCallingConfigMode.NONE))})
        self.historial = []
        self.uso_sesion = []  # (entrada, salida) de cada llamada de toda la conversación

    def preguntar(self, pregunta):
        """Contesta una pregunta dentro de la conversación. Devuelve un dict con
        modelo, respuesta, uso por vuelta (tokens de entrada y salida), pasos
        (cada herramienta pedida, con sus parámetros y lo que recibió el modelo)
        y si la respuesta es parcial (se llegó a MAX_VUELTAS)."""
        # Si el turno falla a mitad (503, timeout), el historial vuelve a como
        # estaba: si quedara una llamada a herramienta sin su respuesta, o una
        # pregunta sin contestar, Gemini rechazaría o malinterpretaría los
        # turnos siguientes de la conversación.
        largo_antes = len(self.historial)
        try:
            return self._turno(pregunta)
        except BaseException:
            del self.historial[largo_antes:]
            raise

    def _turno(self, pregunta):
        historial = self.historial
        historial.append(types.Content(role="user", parts=[types.Part(text=pregunta)]))
        uso_por_vuelta = []
        pasos = []
        respuesta_final = None
        parcial = False

        if self.traza:
            print(f"Modelo: {self.modelo}\nPregunta: {pregunta}")

        for vuelta in range(1, MAX_VUELTAS + 1):
            config = self.config
            if vuelta == MAX_VUELTAS:
                # Última vuelta: en vez de dejar que pida otra herramienta y
                # cortar sin nada, se le pide que cierre con lo que tiene. Cuesta
                # la misma llamada que antes se gastaba en pedir una herramienta.
                config = self.config_sin_herramientas
                historial[-1].parts.append(types.Part(text=AVISO_ULTIMA_VUELTA))
                parcial = True

            respuesta = _llamar_modelo(self.cliente, self.modelo, historial, config, self.traza,
                                       respetar_tope=self.respetar_tope)

            u = respuesta.usage_metadata
            # Los tokens de "thinking" se cobran como salida.
            salida = (u.candidates_token_count or 0) + (u.thoughts_token_count or 0)
            uso_por_vuelta.append((u.prompt_token_count or 0, salida))
            if self.traza:
                print(f"\n--- Vuelta {vuelta}: {u.prompt_token_count} tokens de entrada, "
                      f"{salida} de salida (de ellos {u.thoughts_token_count or 0} de thinking)")

            candidato = respuesta.candidates[0]
            if candidato.content is None:
                respuesta_final = f"(El modelo no devolvió contenido: {candidato.finish_reason})"
                break
            # Se guarda el turno del modelo tal cual: incluye las "firmas" de su
            # razonamiento, que Gemini necesita de vuelta para seguir el hilo.
            historial.append(candidato.content)

            llamadas = respuesta.function_calls
            if not llamadas:
                respuesta_final = respuesta.text
                break

            partes = []
            for llamada in llamadas:
                args = dict(llamada.args or {})
                if self.traza:
                    print(f"  El modelo pide: {llamada.name}({json.dumps(args, ensure_ascii=False)})")
                resultado = ejecutar_herramienta(self.con, llamada.name, args, self.traza)
                pasos.append({"vuelta": vuelta, "herramienta": llamada.name, "args": args,
                              "resultado": resultado})
                if self.traza:
                    print(f"  Recibe: {_recortar(json.dumps(resultado, ensure_ascii=False))}")
                partes.append(types.Part(function_response=types.FunctionResponse(
                    id=llamada.id, name=llamada.name, response=resultado)))
            # Los resultados vuelven como un turno nuevo: así el modelo los "ve".
            historial.append(types.Content(role="user", parts=partes))
        else:
            # Con mode NONE no debería llegar acá, pero si el modelo igual
            # pidiera una herramienta, el historial queda con su resultado y se
            # avisa en vez de devolver nada.
            respuesta_final = (f"(Se llegó a {MAX_VUELTAS} vueltas y el modelo no cerró con una "
                               "respuesta.)")

        if parcial and respuesta_final and not respuesta_final.startswith("("):
            respuesta_final = (f"[Respuesta parcial: se llegó al máximo de {MAX_VUELTAS} "
                               f"vueltas]\n{respuesta_final}")
        self.uso_sesion += uso_por_vuelta
        return {"modelo": self.modelo, "respuesta": respuesta_final, "uso": uso_por_vuelta,
                "pasos": pasos, "parcial": parcial}

    def cerrar(self):
        self.con.close()


def preguntar(pregunta, traza=False, capa_en_prompt=True, respetar_tope=False):
    """Una pregunta suelta: una sesión de un solo turno. Misma firma y mismo
    resultado que antes del modo conversación (lo usa correr_preguntas.py)."""
    sesion = Sesion(traza=traza, capa_en_prompt=capa_en_prompt, respetar_tope=respetar_tope)
    try:
        return sesion.preguntar(pregunta)
    finally:
        sesion.cerrar()


class CuotaDiariaAgotada(RuntimeError):
    """429 por el límite diario. Tiene tipo propio para que quien corre varias
    preguntas sepa que las que siguen van a fallar igual."""


def _es_429_por_minuto(e):
    """Google usa el mismo código 429 para el límite por minuto (se arregla
    esperando) y para el diario (no). La diferencia está en el detalle."""
    # Primero los ids de cuota (ej. GenerateRequestsPerMinute...), que son para
    # programas; si no vinieron, el texto ("requests per minute limit exceeded").
    ids = " ".join(v.get("quotaId", "") for d in _detalles(e) for v in d.get("violations", []))
    texto = (ids if re.search(r"per(minute|day)", ids, re.I) else e.message or "").lower()
    texto = texto.replace(" ", "")
    # Si se pasaron los dos, manda el diario: esperar un minuto no alcanza. Y si
    # no dice ninguno, se trata como diario: es mejor cortar que insistir.
    return "perminute" in texto and "perday" not in texto


def _espera_pedida(e):
    """Segundos que Google pide esperar, o ESPERA_429_S si no lo dice."""
    pedidos = [d["retryDelay"] for d in _detalles(e) if d.get("retryDelay")]
    m = (re.fullmatch(r"([\d.]+)s", str(pedidos[0])) if pedidos
         else re.search(r"retry in ([\d.]+)s", e.message or ""))
    # +1: reintentar en el segundo justo puede caer todavía dentro del límite.
    return float(m.group(1)) + 1 if m else ESPERA_429_S


def _detalles(e):
    # details es la respuesta cruda: {"error": {"details": [...]}}. Puede no
    # tener esa forma (ej. un error de un proxy), y eso no debe tapar el 429.
    try:
        return [d for d in e.details["error"]["details"] if isinstance(d, dict)]
    except (KeyError, TypeError):
        return []


def _llamar_modelo(cliente, modelo, historial, config, traza,
                   reintentos_5xx=1, reintentos_timeout=1, reintentos_por_minuto=2,
                   respetar_tope=False):
    # Los 5xx (ej. 503 "modelo saturado") son de Google y suelen ser pasajeros:
    # se reintenta. Los 4xx (clave, cuota diaria, parámetros) no se arreglan
    # reintentando, así que cortan enseguida. La excepción es el 429 por minuto:
    # alcanza con esperar lo que pide Google.
    # Tanto un 5xx como un timeout se reintentan una sola vez: con un tope de
    # 15 intentos por día, una vuelta trabada no puede llevarse 4.
    fallas_5xx = fallas_timeout = fallas_por_minuto = 0
    while True:
        # Ahora que una pregunta fallida no corta la tanda, se pueden encadenar
        # más intentos: el tope se mira antes de CADA intento (también
        # reintentos y vueltas de una pregunta ya empezada), no solo antes de
        # cada pregunta.
        if respetar_tope and cuota.restantes(modelo) == 0:
            raise RuntimeError(f"Tope propio de {cuota.TOPE_DIARIO} intentos del día alcanzado: "
                               "no se manda el pedido.")
        # Ritmo mínimo entre pedidos: es más barato esperar unos segundos que
        # recibir un 429, que gasta un intento y obliga a esperar más.
        espera = cuota.espera_por_ritmo(modelo)
        if espera:
            if traza:
                print(f"  (Espera de {espera:.0f} s para no pasar el límite por minuto)")
            time.sleep(espera)
        # Se cuenta ANTES de mandar, cada intento: respondido, 5xx, 429 o
        # timeout. No sabemos qué intentos fallidos cobra Google (el 14/12
        # contó 20 pedidos para 8 vueltas del agente), así que se cuentan
        # todos: mejor sobreestimar que quedarse corto.
        cuota.registrar_llamada(modelo)
        # Se mide cada intento, también los fallidos: con un 504 no hay
        # usage_metadata, y el tiempo es el único dato para saber si el modelo
        # estuvo pensando hasta el deadline o si el error llegó enseguida.
        inicio = time.monotonic()
        try:
            respuesta = cliente.models.generate_content(model=modelo, contents=historial,
                                                        config=config)
            if traza:
                print(f"  (Gemini respondió en {time.monotonic() - inicio:.1f} s)")
            return respuesta
        except errors.ServerError as e:
            if traza:
                print(f"  (Error {e.code} después de {time.monotonic() - inicio:.1f} s)")
            fallas_5xx += 1
            if fallas_5xx > reintentos_5xx:
                raise RuntimeError(f"Error {e.code} del servidor de Gemini tras {reintentos_5xx} "
                                   f"reintento: {e.message}") from e
            espera = 5 * 2 ** (fallas_5xx - 1)
            if traza:
                print(f"  (Error {e.code} del servidor; reintento en {espera} s)")
            time.sleep(espera)
        except httpx2.TimeoutException as e:
            fallas_timeout += 1
            if fallas_timeout > reintentos_timeout:
                raise RuntimeError(f"Gemini no respondió en {TIMEOUT_GEMINI_S} s, ni en "
                                   f"{reintentos_timeout} reintento: se corta la pregunta.") from e
            espera = 5 * 2 ** (fallas_timeout - 1)
            if traza:
                print(f"  (Sin respuesta en {TIMEOUT_GEMINI_S} s; reintento en {espera} s)")
            time.sleep(espera)
        except httpx2.TransportError as e:
            # Google cortó la conexión sin responder (ej. RemoteProtocolError,
            # visto el 17/12). Es una falla del servidor como un 5xx, así que
            # comparte su contador: un reintento y después se corta la pregunta.
            # Sin este except, la excepción tiraba abajo toda la corrida y el
            # archivo quedaba "en curso" y sin los intentos de esa pregunta.
            # Va después del de timeout porque TimeoutException también es
            # TransportError y esos tienen su propio mensaje.
            fallas_5xx += 1
            if fallas_5xx > reintentos_5xx:
                raise RuntimeError(f"Gemini cortó la conexión sin responder, también en "
                                   f"{reintentos_5xx} reintento: {e}") from e
            espera = 5 * 2 ** (fallas_5xx - 1)
            if traza:
                print(f"  (Gemini cortó la conexión; reintento en {espera} s)")
            time.sleep(espera)
        except errors.APIError as e:
            if e.code == 429 and _es_429_por_minuto(e):
                # No se marca el día como agotado: el intento ya se contó como
                # uno más, igual que los otros fallidos.
                fallas_por_minuto += 1
                if fallas_por_minuto > reintentos_por_minuto:
                    raise RuntimeError(f"Límite por minuto de Gemini, también en "
                                       f"{reintentos_por_minuto} reintentos: {e.message}") from e
                espera = _espera_pedida(e)
                if traza:
                    print(f"  (429 por minuto; reintento en {espera:.0f} s)")
                time.sleep(espera)
                continue
            if e.code == 429:
                cuota.marcar_agotada(modelo)
                raise CuotaDiariaAgotada(f"Error 429 de la API de Gemini: {e.message}") from e
            raise RuntimeError(f"Error {e.code} de la API de Gemini: {e.message}") from e


def costo_usd(modelo, uso_por_vuelta):
    """Costo en USD según la tabla de precios, o None si el modelo no está cargado."""
    if modelo not in PRECIOS_USD_POR_MILLON:
        return None
    precio_e, precio_s = PRECIOS_USD_POR_MILLON[modelo]
    return sum(e / 1e6 * precio_e + s / 1e6 * precio_s for e, s in uso_por_vuelta)


def resumen_costo(modelo, uso_por_vuelta):
    entrada = sum(e for e, _ in uso_por_vuelta)
    salida = sum(s for _, s in uso_por_vuelta)
    # Separador de miles uruguayo (punto).
    texto = (f"[{len(uso_por_vuelta)} vueltas · tokens: {entrada:,} entrada / {salida:,} salida"
             .replace(",", "."))
    costo = costo_usd(modelo, uso_por_vuelta)
    if costo is not None:
        texto += f" · costo estimado: US$ {costo:.4f}]".replace(".", ",")
    else:
        texto += f" · costo: sin precio cargado para {modelo}]"
    return texto


def _a_json(valor):
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, (date, datetime)):
        return valor.isoformat(sep=" ") if isinstance(valor, datetime) else valor.isoformat()
    return valor


def _recortar(texto, maximo=800):
    # Solo para la traza: el modelo recibe el resultado completo.
    if len(texto) <= maximo:
        return texto
    return texto[:maximo] + f" … ({len(texto) - maximo} caracteres más)"


def _sangria(texto, espacios):
    return "\n".join(" " * espacios + linea for linea in texto.splitlines())


def main():
    parser = argparse.ArgumentParser(description="Agente de análisis de medios de pago")
    parser.add_argument("pregunta", nargs="?", help="pregunta suelta (sin --chat)")
    parser.add_argument("--chat", action="store_true",
                        help="conversación: se pueden hacer repreguntas sobre lo anterior")
    parser.add_argument("--traza", action="store_true", help="muestra cada paso del bucle")
    parser.add_argument("--listar-capa-primero", action="store_true",
                        help="sin el resumen de la capa en el prompt: el modelo empieza con listar_capa")
    a = parser.parse_args()
    if bool(a.pregunta) == a.chat:
        parser.error("pasá una pregunta, o --chat sin pregunta")

    # Solo avisa, no corta: el registro local puede no saber de llamadas
    # hechas desde otro lado, y la API es la que decide.
    load_dotenv()
    print(cuota.aviso(os.getenv("GEMINI_MODEL") or MODELO_POR_DEFECTO)[1], file=sys.stderr)
    capa_en_prompt = not a.listar_capa_primero
    if a.chat:
        conversar(Sesion(traza=a.traza, capa_en_prompt=capa_en_prompt))
        return
    try:
        r = preguntar(a.pregunta, traza=a.traza, capa_en_prompt=capa_en_prompt)
    except RuntimeError as e:
        sys.exit(str(e))
    if a.traza:
        print("\n=== Respuesta ===")
    print(r["respuesta"])
    print("\n" + resumen_costo(r["modelo"], r["uso"]))


def conversar(sesion):
    print("Modo conversación. Línea vacía o 'salir' para terminar.")
    try:
        while True:
            try:
                pregunta = input("\n> ").strip()
            except EOFError:  # fin de la entrada (Ctrl+Z, o stdin redirigido)
                break
            if pregunta.lower() in ("", "salir"):
                break
            try:
                r = sesion.preguntar(pregunta)
            except RuntimeError as e:
                # Un 503 o un timeout cortan el turno, no la conversación: el
                # historial ya volvió a como estaba y se puede repreguntar.
                print(f"(No se pudo contestar: {e})")
                continue
            if sesion.traza:
                print("\n=== Respuesta ===")
            print(r["respuesta"])
            # Turno y acumulado: el acumulado muestra cómo crece el costo,
            # porque cada llamada reenvía toda la conversación.
            print("\nTurno:        " + resumen_costo(r["modelo"], r["uso"]))
            print("Conversación: " + resumen_costo(sesion.modelo, sesion.uso_sesion))
    finally:
        sesion.cerrar()


if __name__ == "__main__":
    main()
