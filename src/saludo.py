"""Script mínimo: verifica que la conexión con la API de Anthropic funciona."""

import sys

import anthropic
from dotenv import load_dotenv

# Cargamos .env antes de crear el cliente: el SDK busca ANTHROPIC_API_KEY
# en las variables de entorno, y así la clave nunca aparece en el código.
load_dotenv()

# Sin argumentos, el cliente toma la clave del entorno. No la pasamos a mano
# para no tener que tocar el código si cambia la clave.
client = anthropic.Anthropic()

try:
    respuesta = client.messages.create(
        model="claude-opus-5-5",
        # Un saludo es corto; este tope evita gastar de más si algo sale raro.
        max_tokens=1024,
        messages=[
            {"role": "user", "content": "Saludame en una sola frase, en español."}
        ],
    )
except anthropic.AuthenticationError:
    # El error más común al arrancar: clave vacía o mal copiada.
    sys.exit("Error de autenticación: revisá ANTHROPIC_API_KEY en el archivo .env")
except anthropic.APIConnectionError:
    sys.exit("No se pudo conectar con la API: revisá tu conexión a internet.")
except anthropic.APIStatusError as e:
    sys.exit(f"La API devolvió un error {e.status_code}: {e.message}")

# La respuesta viene como una lista de bloques (texto, y más adelante
# llamadas a herramientas), por eso filtramos solo los de texto.
texto = "".join(b.text for b in respuesta.content if b.type == "text")
print(texto)
print(f"\n[tokens: {respuesta.usage.input_tokens} entrada / {respuesta.usage.output_tokens} salida]")
