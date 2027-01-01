"""Servidor MCP: las herramientas del agente, para cualquier cliente compatible.

En agente.py las herramientas las ejecuta nuestro bucle y solo las puede pedir
Gemini. Acá quedan en un proceso aparte que habla un protocolo estándar: el
cliente (ej. Claude Desktop) pone el modelo y el bucle, y este servidor solo
contesta pedidos. No llama a ningún modelo: no usa API key ni cuota.

Qué ofrece:
  - herramientas: listar_capa y consultar_metrica (las decide usar el modelo)
  - un recurso:   capa://resumen, con la fecha y el resumen de la capa (lo lee el cliente)
  - un prompt:    analista_medios_de_pago, el system prompt completo (lo elige el usuario)

Uso:
    python src/servidor_mcp.py     # lo arranca el cliente, no se usa a mano
    python src/probar_mcp.py       # prueba de punta a punta

OJO: con stdio, la salida estándar ES el canal del protocolo. Un print() acá
mezcla texto con los mensajes; para diagnosticar hay que escribir en stderr.
"""

import asyncio
import json

import mcp_types as tipos
from mcp import MCPError
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from agente import (abrir_base, armar_system_prompt, declarar_herramientas, ejecutar_herramienta,
                    resumen_capa_compacto)
from generar_datos import FECHA_REFERENCIA

URI_RESUMEN = "capa://resumen"
NOMBRE_PROMPT = "analista_medios_de_pago"

# Versión corta de las reglas del system prompt que evitan respuestas
# equivocadas. Las de estilo quedan solo en el prompt completo: acá el cliente
# ya tiene su propia forma de responder.
REGLAS_CLAVE = """Reglas:
- Nunca sumes pesos (UYU) con dólares (USD): no hay cotización para convertirlos. Dalos por separado.
- No inventes números: todos salen de una herramienta, o de una cuenta explícita con esos números.
- Las fechas del período, copialas de "periodo" y "referencia" del resultado: no las calcules.
- Si la pregunta es ambigua o pide algo que la capa no tiene, avisalo y decí qué falta. No adivines."""


def armar_contexto(desde, hasta):
    """Fecha de referencia, rango de datos y resumen de la capa."""
    return (f"Fecha de hoy para estos datos: {FECHA_REFERENCIA:%d/%m/%Y}. \"Ayer\" o \"el mes pasado\" se "
            "cuentan desde esa fecha, no desde la fecha real, y las herramientas ya la usan.\n"
            f"Hay transacciones desde el {desde:%d/%m/%Y} hasta el {hasta:%d/%m/%Y}.\n\n"
            + resumen_capa_compacto())


def armar_herramientas():
    """Traduce las declaraciones del agente al formato de MCP. El esquema de
    parámetros es JSON Schema en los dos casos, así que pasa tal cual."""
    herramientas = []
    for d in declarar_herramientas()[0].function_declarations:
        descripcion = d.description
        if d.name == "consultar_metrica":
            # Repetida a propósito: cada cliente decide si le pasa las
            # instructions al modelo, pero la descripción la necesita para usar
            # la herramienta. Sin la fecha, tomaría "ayer" desde el día real.
            descripcion += (f" La fecha de hoy para estos datos es {FECHA_REFERENCIA:%d/%m/%Y}: los "
                            "períodos se cuentan desde ahí.")
        herramientas.append(tipos.Tool(
            name=d.name, description=descripcion, input_schema=d.parameters_json_schema,
            # Solo informa al cliente (ej. para pedir menos confirmaciones). Lo
            # que impide escribir es la conexión de abrir_base().
            annotations=tipos.ToolAnnotations(read_only_hint=True, open_world_hint=False)))
    return herramientas


def crear_servidor(con, desde, hasta):
    contexto = armar_contexto(desde, hasta)
    herramientas = armar_herramientas()

    async def listar_herramientas(ctx, params):
        return tipos.ListToolsResult(tools=herramientas)

    async def llamar_herramienta(ctx, params):
        # La consulta bloquea el bucle de eventos, y está bien: hay un solo
        # cliente, y así la conexión nunca se usa desde dos hilos a la vez.
        # traza=False porque la traza imprime en stdout.
        resultado = ejecutar_herramienta(con, params.name, params.arguments or {}, traza=False)
        return tipos.CallToolResult(
            content=[tipos.TextContent(text=json.dumps(resultado, ensure_ascii=False))],
            # Un error de la herramienta es un resultado marcado, no una falla
            # del protocolo: así el modelo lo lee y puede corregirse.
            is_error="error" in resultado)

    async def listar_recursos(ctx, params):
        return tipos.ListResourcesResult(resources=[tipos.Resource(
            uri=URI_RESUMEN, name="resumen_capa", mime_type="text/plain",
            description="Fecha de referencia, rango de datos y resumen de la capa semántica.")])

    async def leer_recurso(ctx, params):
        if str(params.uri) != URI_RESUMEN:
            raise MCPError(tipos.INVALID_PARAMS, f"Recurso desconocido: {params.uri}")
        return tipos.ReadResourceResult(contents=[tipos.TextResourceContents(
            uri=URI_RESUMEN, mime_type="text/plain", text=contexto)])

    async def listar_prompts(ctx, params):
        return tipos.ListPromptsResult(prompts=[tipos.Prompt(
            name=NOMBRE_PROMPT,
            description="Reglas completas del analista de medios de pago: cómo consultar, cómo "
                        "encarar un \"por qué\" y cómo responder.")])

    async def obtener_prompt(ctx, params):
        if params.name != NOMBRE_PROMPT:
            raise MCPError(tipos.INVALID_PARAMS, f"Prompt desconocido: {params.name}")
        # MCP no tiene rol "system" en los prompts: entra como mensaje del usuario.
        return tipos.GetPromptResult(messages=[tipos.PromptMessage(
            role="user", content=tipos.TextContent(text=armar_system_prompt(desde, hasta)))])

    return Server(
        "medios-de-pago",
        # Las reglas van antes del resumen: si un cliente recorta un texto
        # largo, lo que se pierde también se puede pedir con listar_capa.
        instructions=REGLAS_CLAVE + "\n\n" + contexto,
        on_list_tools=listar_herramientas, on_call_tool=llamar_herramienta,
        on_list_resources=listar_recursos, on_read_resource=leer_recurso,
        on_list_prompts=listar_prompts, on_get_prompt=obtener_prompt)


async def main():
    con, desde, hasta = abrir_base()
    try:
        servidor = crear_servidor(con, desde, hasta)
        async with stdio_server() as (entrada, salida):
            await servidor.run(entrada, salida, servidor.create_initialization_options())
    finally:
        con.close()


if __name__ == "__main__":
    asyncio.run(main())
