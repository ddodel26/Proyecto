"""Prueba el servidor MCP de punta a punta, sin ningún modelo ni cuota.

Levanta servidor_mcp.py como lo haría un cliente real (otro proceso, por stdio)
y compara cada resultado con el de llamar a la herramienta directo. Si son
iguales, el protocolo no cambia ningún número.

Uso:  python src/probar_mcp.py   (sale con código 1 si algo falla)
"""

import asyncio
import json
import sys
from pathlib import Path

import duckdb
from mcp import Client, MCPError, StdioServerParameters

from agente import abrir_base, armar_system_prompt, ejecutar_herramienta, resumen_capa_compacto
from generar_datos import FECHA_REFERENCIA
from servidor_mcp import NOMBRE_PROMPT, REGLAS_CLAVE, URI_RESUMEN

SERVIDOR = Path(__file__).resolve().parent / "servidor_mcp.py"

# (descripción, herramienta, argumentos, clave que tiene que traer el resultado)
CASOS = [
    ("listar_capa", "listar_capa", {}, "metricas"),
    ("simple con corte y filtro", "consultar_metrica",
     {"metrica": "facturacion", "periodo": "mes_pasado", "dimensiones": ["rubro"],
      "filtros": [{"dimension": "moneda", "valores": ["UYU"]}]}, "filas"),
    ("comparación", "consultar_metrica",
     {"metrica": "variacion_facturacion", "periodo": "semana_pasada"}, "referencia"),
    ("filtro sin datos", "consultar_metrica",
     {"metrica": "facturacion", "periodo": "mes_pasado",
      "filtros": [{"dimension": "rubro", "valores": ["Rubro inexistente"]}]}, "valores_existentes"),
    ("métrica inexistente", "consultar_metrica",
     {"metrica": "no_existe", "periodo": "mes_pasado"}, "error"),
    ("falta un parámetro", "consultar_metrica", {"periodo": "mes_pasado"}, "error"),
    ("herramienta inexistente", "borrar_todo", {}, "error"),
]


async def probar(con, desde, hasta, modo):
    fallas = 0

    def revisar(descripcion, ok):
        nonlocal fallas
        fallas += not ok
        print(f"  {'OK   ' if ok else 'FALLA'} {descripcion}")

    parametros = StdioServerParameters(command=sys.executable, args=[str(SERVIDOR)])
    async with Client(parametros, mode=modo, read_timeout_seconds=60) as cliente:
        print(f"\nModo {modo} (protocolo {cliente.protocol_version})")
        fecha = f"{FECHA_REFERENCIA:%d/%m/%Y}"
        instrucciones = cliente.instructions or ""
        revisar("instructions: reglas, fecha y resumen",
                all(t in instrucciones for t in (REGLAS_CLAVE, fecha, resumen_capa_compacto())))

        herramientas = {t.name: t for t in (await cliente.list_tools()).tools}
        revisar("están las dos herramientas", set(herramientas) == {"listar_capa", "consultar_metrica"})
        revisar("la descripción de consultar_metrica trae la fecha",
                fecha in herramientas["consultar_metrica"].description)

        recursos = [str(r.uri) for r in (await cliente.list_resources()).resources]
        texto = (await cliente.read_resource(URI_RESUMEN)).contents[0].text
        revisar("recurso con fecha y resumen",
                recursos == [URI_RESUMEN] and fecha in texto and resumen_capa_compacto() in texto)

        prompts = [p.name for p in (await cliente.list_prompts()).prompts]
        prompt = (await cliente.get_prompt(NOMBRE_PROMPT)).messages[0].content.text
        revisar("prompt igual al system prompt del agente",
                prompts == [NOMBRE_PROMPT] and prompt == armar_system_prompt(desde, hasta))
        for que, pedido in (("recurso", cliente.read_resource("capa://otro")),
                            ("prompt", cliente.get_prompt("otro"))):
            try:
                await pedido
                revisar(f"{que} desconocido da error", False)
            except MCPError as e:
                revisar(f"{que} desconocido da error", "desconocido" in str(e))

        for descripcion, nombre, args, clave in CASOS:
            r = await cliente.call_tool(nombre, args)
            recibido = json.loads(r.content[0].text)
            directo = json.loads(json.dumps(ejecutar_herramienta(con, nombre, args, False)))
            revisar(f"{descripcion}: igual que directo",
                    recibido == directo and clave in recibido and r.is_error == ("error" in directo))
    return fallas


def main():
    con, desde, hasta = abrir_base()
    try:
        # Los dos modos de conexión del SDK: el de ahora y el de los clientes
        # con una versión anterior del protocolo.
        fallas = sum(asyncio.run(probar(con, desde, hasta, modo)) for modo in ("auto", "legacy"))
        # Un CREATE válido: si falla, es por la solo lectura y no por el SQL.
        try:
            con.execute("CREATE TABLE prueba_escritura (x INTEGER)")
            ok = False
        except duckdb.Error as e:
            ok = "read-only" in str(e)
        fallas += not ok
        print(f"\n  {'OK   ' if ok else 'FALLA'} la conexión rechaza una escritura")
    finally:
        con.close()
    print(f"\n{'Todo OK' if not fallas else f'{fallas} fallas'}")
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
