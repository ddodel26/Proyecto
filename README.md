# Agente de análisis para medios de pago

Proyecto de portfolio para aprender agentes, tool calling, MCP y LLMs aplicados
al análisis de datos de medios de pago. Usa **solo datos sintéticos**.

**Stack:** Python, DuckDB, API de Gemini.

## Instalación

```bash
# 1. Crear y activar el entorno virtual
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Configurar la API key
copy .env.example .env          # Windows (en macOS/Linux: cp)
# y completar ANTHROPIC_API_KEY en .env
```

## Uso

```bash
python src/saludo.py          # prueba la conexión con la API
python src/generar_datos.py   # genera los datos sintéticos en data/pagos.duckdb
python src/respuestas_esperadas.py  # corre sql/pNN.sql y guarda las respuestas esperadas
python src/validar_semantica.py     # valida la capa semántica contra la base y las respuestas
python src/agente.py "¿Cuántas transacciones aprobadas hubo ayer?" --traza  # pregunta al agente
python src/probar_mcp.py      # prueba el servidor MCP de punta a punta (sin cuota)
```

`src/servidor_mcp.py` expone las mismas herramientas por MCP (stdio). Lo arranca el
cliente, no se corre a mano, y no necesita API key.

Los datos son reproducibles (semilla y fecha de referencia fijas), por eso no se
versionan: se regeneran con el script.

## Estructura

```
src/    código fuente
data/   datos sintéticos generados (no se versionan)
```
