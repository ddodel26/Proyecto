"""Script mínimo: verifica que la conexión con la API de Gemini funciona."""

import sys

from dotenv import load_dotenv
from google import genai
from google.genai import errors

# Cargamos .env antes de crear el cliente: el SDK busca GEMINI_API_KEY
# en las variables de entorno, y así la clave nunca aparece en el código.
load_dotenv()

# Sin argumentos, el cliente toma la clave del entorno. No la pasamos a mano
# para no tener que tocar el código si cambia la clave.
client = genai.Client()

# Modelo estable y barato, recomendado por Google para proyectos nuevos.
# Usamos un nombre fijo (no un alias "latest") para que el comportamiento
# no cambie solo sin que nos enteremos.
MODELO = "gemini-3.5-flash-lite"

try:
    respuesta = client.models.generate_content(
        model=MODELO,
        contents="Saludame en una sola frase, en español.",
    )
except errors.ClientError as e:
    # Errores 4xx: clave inválida (400/403), cuota agotada (429), modelo inexistente (404).
    sys.exit(f"Error {e.code} del lado del pedido: {e.message}\n"
             "Si es de clave, revisá GEMINI_API_KEY en el archivo .env")
except errors.ServerError as e:
    # Errores 5xx: problema de Google, no nuestro; suele alcanzar con reintentar.
    sys.exit(f"Error {e.code} del servidor de Gemini: {e.message}")

print(respuesta.text)
uso = respuesta.usage_metadata
print(f"\n[tokens: {uso.prompt_token_count} entrada / {uso.candidates_token_count} salida]")
