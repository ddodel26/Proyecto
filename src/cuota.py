"""Registro local de las llamadas diarias a la API de Gemini.

En el plan gratuito hay un límite de llamadas por día y por modelo. La API no
dice cuántas quedan hasta que se agotan (error 429), así que las contamos acá
para poder planificar una corrida antes de arrancarla.

Es una estimación: si se usa la misma clave desde otro lado (otro script, otra
máquina), este registro no se entera. Cuando la API responde 429 por el límite
diario, el registro se corrige solo y marca el día como agotado. Un 429 por el
límite por minuto no lo toca: ese se arregla esperando (ver agente.py).

También marca el ritmo: guarda la hora del último pedido para no pasar de los
pedidos por minuto que permite Google.
"""

import json
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from generar_datos import RAIZ

RUTA_REGISTRO = RAIZ / "data" / "cuota_gemini.json"  # ignorado por git
LIMITE_DIARIO = 20  # el de Google, para el plan gratuito

# Tope propio, por debajo del de Google: el 14/12 Google contó más pedidos de
# los que registramos, así que se deja margen. Es el único lugar donde se fija:
# lo usan el control previo y el corte de correr_preguntas.py, y la tanda diaria.
TOPE_DIARIO = 15

# El plan gratuito permite 5 pedidos por minuto y por modelo (visto en el 429
# del 29/12). 60 / 5 = 12 s justos; el segundo extra es margen, porque lo que
# cuenta Google es cuándo le llegan los pedidos y no cuándo salen de acá.
SEGUNDOS_ENTRE_PEDIDOS = 13

# Google renueva la cuota diaria a la medianoche hora del Pacífico, no a la
# medianoche local: el "día" del registro tiene que ser el de allá.
ZONA_CUOTA = ZoneInfo("America/Los_Angeles")


def _dia_cuota():
    return datetime.now(ZONA_CUOTA).date().isoformat()


def _leer():
    if RUTA_REGISTRO.exists():
        registro = json.loads(RUTA_REGISTRO.read_text(encoding="utf-8"))
        if registro.get("dia") == _dia_cuota():
            return registro
    # No hay registro o es de un día anterior: la cuota ya se renovó.
    return {"dia": _dia_cuota(), "llamadas": {}}


def _guardar(registro):
    RUTA_REGISTRO.parent.mkdir(exist_ok=True)
    RUTA_REGISTRO.write_text(json.dumps(registro, indent=1), encoding="utf-8")


# Intentos HTTP hechos por este proceso (no por el día): sirve para anotar en
# cada corrida cuánto gastó ella sola, aunque el registro del día lo comparta.
_intentos_esta_ejecucion = 0


def registrar_llamada(modelo):
    """Se llama una vez por cada intento HTTP a Gemini, antes de mandarlo."""
    global _intentos_esta_ejecucion
    _intentos_esta_ejecucion += 1
    registro = _leer()
    registro["llamadas"][modelo] = registro["llamadas"].get(modelo, 0) + 1
    # En el archivo y no en memoria: dos corridas seguidas son dos procesos
    # distintos, y para Google los pedidos caen en el mismo minuto.
    registro.setdefault("ultimo_pedido", {})[modelo] = time.time()
    _guardar(registro)


def espera_por_ritmo(modelo):
    """Segundos que faltan para poder mandar otro pedido sin pasar el límite por minuto."""
    ultimo = _leer().get("ultimo_pedido", {}).get(modelo)
    if ultimo is None:
        return 0
    # El min cubre un cambio de hora del reloj hacia atrás: sin él, un "último
    # pedido" que quedó en el futuro frenaría todo por mucho más que el ritmo.
    return min(max(ultimo + SEGUNDOS_ENTRE_PEDIDOS - time.time(), 0), SEGUNDOS_ENTRE_PEDIDOS)


def marcar_agotada(modelo):
    """La API dijo 429 por el límite DIARIO: manda la API, aunque el conteo local
    diga otra cosa."""
    registro = _leer()
    registro["llamadas"][modelo] = max(registro["llamadas"].get(modelo, 0), LIMITE_DIARIO)
    _guardar(registro)


def intentos_esta_ejecucion():
    return _intentos_esta_ejecucion


def restantes(modelo):
    """Intentos que quedan hoy hasta el tope propio (no hasta el de Google)."""
    return max(TOPE_DIARIO - _leer()["llamadas"].get(modelo, 0), 0)


def proxima_renovacion():
    """Hora local de la próxima medianoche del Pacífico."""
    ahora = datetime.now(ZONA_CUOTA)
    manana = (ahora + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return manana.astimezone()  # a la zona horaria de esta máquina


def aviso(modelo):
    quedan = restantes(modelo)
    texto = (f"Cuota de {modelo}: quedan {quedan} de {TOPE_DIARIO} intentos HTTP hoy "
             f"(tope propio; Google permite {LIMITE_DIARIO})")
    if quedan < TOPE_DIARIO:
        texto += f" (se renueva el {proxima_renovacion():%d/%m a las %H:%M}, hora local)"
    return quedan, texto
