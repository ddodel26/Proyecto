"""Genera los datos sintéticos del proyecto y los carga en data/pagos.duckdb.

Es reproducible: con la misma semilla y la misma fecha de referencia salen
siempre los mismos datos. Además escribe la hoja de respuestas de las anomalías
plantadas en docs/respuestas_esperadas/anomalias.md (el agente nunca la lee).

Uso:  python src/generar_datos.py
"""

import sys
from datetime import date, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Parámetros generales
# ---------------------------------------------------------------------------
SEMILLA = 42

# "Hoy simulado". Es fijo a propósito: con la fecha real, los datos y las
# respuestas correctas de "ayer" o "la semana pasada" cambiarían cada día.
FECHA_REFERENCIA = date(2026, 11, 29)
FECHA_FIN = FECHA_REFERENCIA - timedelta(days=1)
# Arranca el 1/10/2025 (no 13 meses exactos hacia atrás) para que octubre 2025
# esté completo y se pueda comparar contra octubre 2026.
FECHA_INICIO = date(2025, 10, 1)

N_COMERCIOS = 200
N_TARJETAS = 30_000
N_CLIENTES = 26_000  # las 4.000 tarjetas restantes son adicionales de un titular
N_TRANSACCIONES_OBJETIVO = 400_000
COTIZACION_USD = 40.0  # solo para que los montos en USD tengan una escala creíble

RAIZ = Path(__file__).resolve().parent.parent
RUTA_DB = RAIZ / "data" / "pagos.duckdb"
RUTA_HOJA = RAIZ / "docs" / "respuestas_esperadas" / "anomalias.md"

# Semana pasada respecto de la fecha de referencia (lunes a domingo).
SEMANA_PASADA_INICIO = FECHA_REFERENCIA - timedelta(days=FECHA_REFERENCIA.weekday() + 7)
SEMANA_PASADA_FIN = SEMANA_PASADA_INICIO + timedelta(days=6)

# ---------------------------------------------------------------------------
# Anomalías plantadas (preguntas 18 y 19 de docs/preguntas.md)
# ---------------------------------------------------------------------------
# Pregunta 18: corte en la red de POS -> se pierden casi todas las ventas de
# 10:00 a 17:59 de ese día.
ANOMALIA_CAIDA_DIA = date(2026, 11, 18)
ANOMALIA_CAIDA_HORAS = range(10, 18)
ANOMALIA_CAIDA_PROB = 0.92
# Pregunta 19: el autorizador no responde durante una hora -> rechazos 91.
# Se elige una hora pico de viernes para asegurar más de 50 intentos.
ANOMALIA_RECHAZOS_DIA = date(2026, 11, 20)
ANOMALIA_RECHAZOS_HORA = 20
ANOMALIA_RECHAZOS_PROB = 0.42

# ---------------------------------------------------------------------------
# Estacionalidad
# ---------------------------------------------------------------------------
FACTOR_MES = {1: 0.90, 2: 0.88, 3: 0.98, 4: 0.97, 5: 1.00, 6: 1.08,
              7: 1.03, 8: 0.99, 9: 1.00, 10: 1.00, 11: 1.00, 12: 1.35}
# Lunes a domingo: el sábado es el día más fuerte y el domingo el más flojo.
FACTOR_DIA_SEMANA = [0.95, 0.97, 1.00, 1.03, 1.15, 1.18, 0.72]
CRECIMIENTO_ANUAL = 0.08

# Perfiles horarios (peso relativo de cada hora, 0 a 23). Un comercio a la
# calle casi no vende de madrugada; online y combustible sí. Esto importa para
# el patrón de fraude "compra de madrugada".
PERFILES_HORARIOS = {
    "comercio":  [0, 0, 0, 0, 0, 0, .2, .5, 1.5, 3, 5, 6, 6.5, 6, 5, 5, 5.5, 6.5, 7, 6.5, 5, 3, 1.5, .5],
    "extendido": [.3, .2, .15, .1, .1, .2, .5, 1.5, 3, 4, 5, 5.5, 6, 5.5, 5, 5, 5.5, 6, 6.5, 6, 5, 4, 2.5, 1],
    "24h":       [1, .7, .5, .5, .6, 1, 2.5, 4.5, 5.5, 5.5, 5.5, 5.5, 5.5, 5, 5, 5, 5.5, 6, 6.5, 6, 5, 4, 3, 2],
    "noche":     [1.5, .8, .4, .2, .1, .1, .1, .3, .8, 1.5, 2.5, 4, 7, 7, 4, 2, 1.5, 2, 3.5, 6, 8, 8, 6, 3.5],
    "online":    [2, 1.4, 1, .8, .8, 1, 1.5, 2.5, 3.5, 4.5, 5, 5, 5, 5, 5, 5, 5, 5, 5.5, 6, 6.5, 6.5, 5.5, 4],
}

# Perfil de cada rubro. La idea es que el comportamiento salga de reglas de
# negocio (ticket típico, propensión a cuotas, USD, horario) y no de ruido.
RUBROS = pd.DataFrame(
    [
        # rubro, n_comercios, ticket_mediano_uyu, dispersion, logit_cuotas, prob_usd, perfil, escala_tamano
        ("Supermercados",     25,  1800, 0.70, -2.5, 0.005, "extendido", 3.0),
        ("Farmacias",         18,   900, 0.60, -3.0, 0.003, "extendido", 1.5),
        ("Combustible",       14,  1500, 0.40, -3.5, 0.003, "24h",       2.0),
        ("Restaurantes",      30,  1400, 0.60, -3.0, 0.010, "noche",     0.8),
        ("Indumentaria",      25,  2500, 0.70,  0.0, 0.010, "comercio",  0.8),
        ("Electrodomésticos", 12, 12000, 0.80,  2.0, 0.030, "comercio",  0.6),
        ("Tecnología",        14,  9000, 0.90,  1.5, 0.200, "online",    0.6),
        ("Turismo",           10, 15000, 1.00,  1.0, 0.600, "online",    0.5),
        ("Salud",             14,  2500, 0.70, -0.5, 0.010, "comercio",  0.6),
        ("Hogar y ferretería", 16, 3000, 0.80,  0.0, 0.010, "comercio",  0.6),
        ("Entretenimiento",   12,  1200, 0.60, -2.0, 0.080, "noche",     0.6),
        ("Educación",         10,  6000, 0.50,  0.5, 0.020, "comercio",  0.4),
    ],
    columns=["rubro", "n_comercios", "ticket_mediano", "dispersion", "logit_cuotas",
             "prob_usd", "perfil", "escala_tamano"],
)
assert RUBROS.n_comercios.sum() == N_COMERCIOS

# Estacionalidad propia de algunos rubros (multiplica sobre la general).
FACTOR_RUBRO_MES = {
    "Indumentaria": {12: 1.30},
    "Electrodomésticos": {6: 1.10, 12: 1.35},
    "Tecnología": {12: 1.30},
    "Turismo": {1: 1.50, 2: 1.20, 7: 1.30},  # verano y vacaciones de julio
    "Educación": {2: 1.30, 3: 1.60},         # inicio de clases
}

PREFIJOS_NOMBRE = {
    "Supermercados": ["Supermercado", "Autoservice", "Almacén"],
    "Farmacias": ["Farmacia"],
    "Combustible": ["Estación de Servicio"],
    "Restaurantes": ["Restaurante", "Parrillada", "Café", "Pizzería"],
    "Indumentaria": ["Tienda", "Boutique", "Moda"],
    "Electrodomésticos": ["Electrodomésticos", "Electro Hogar"],
    "Tecnología": ["Tecno", "Informática", "Celulares"],
    "Turismo": ["Viajes", "Agencia de Viajes", "Hotel"],
    "Salud": ["Óptica", "Odontología", "Centro Médico"],
    "Hogar y ferretería": ["Ferretería", "Barraca", "Hogar y Deco"],
    "Entretenimiento": ["Cine", "Teatro", "Parque de Diversiones"],
    "Educación": ["Instituto", "Academia", "Colegio"],
}
SUFIJOS_NOMBRE = ["del Prado", "Pocitos", "Cordón", "Malvín", "Centro", "Carrasco",
                  "Sayago", "La Blanqueada", "Punta Carretas", "Aguada", "Unión",
                  "El Trébol", "La Esquina", "del Sur", "Oriental", "del Este",
                  "Austral", "La Rambla", "del Puerto", "San Martín"]

# ---------------------------------------------------------------------------
# Rechazos: probabilidad base por código (antes de los ajustes por contexto)
# ---------------------------------------------------------------------------
CODIGOS_RECHAZO = pd.DataFrame(
    [
        ("51", "Fondos insuficientes", 0.0300),
        ("05", "No autorizada", 0.0100),
        ("55", "PIN incorrecto", 0.0080),
        ("59", "Sospecha de fraude", 0.0040),
        ("43", "Tarjeta bloqueada", 0.0035),
        ("54", "Tarjeta vencida", 0.0035),
        ("61", "Excede límite de monto", 0.0030),
        ("91", "Emisor no disponible", 0.0025),
        ("96", "Error de sistema", 0.0020),
        ("14", "Número de tarjeta inválido", 0.0020),
    ],
    columns=["codigo", "descripcion", "prob_base"],
)

# ---------------------------------------------------------------------------
# Contracargos
# ---------------------------------------------------------------------------
MOTIVOS_CONTRACARGO = pd.DataFrame(
    [
        ("C01", "No reconocida por el titular (fraude)"),
        ("C02", "Mercadería no recibida"),
        ("C03", "Producto no conforme"),
        ("C04", "Cargo duplicado"),
        ("C05", "Servicio cancelado"),
    ],
    columns=["codigo", "descripcion"],
)
OBJETIVO_TASA_C01 = 0.0018  # sobre aprobadas, antes de descontar los que aún no llegaron
# Probabilidad base de los motivos no fraude, y rubros donde son más frecuentes.
PROB_OTROS_MOTIVOS = {"C02": 0.0010, "C03": 0.0008, "C04": 0.0006, "C05": 0.0007}
MULT_RUBRO_MOTIVO = {
    "C02": {"Tecnología": 2.5, "Electrodomésticos": 2.0, "Hogar y ferretería": 1.5,
            "Indumentaria": 1.2, "Turismo": 1.5},
    "C03": {"Indumentaria": 2.0, "Electrodomésticos": 1.8, "Tecnología": 1.5},
    "C05": {"Turismo": 3.0, "Educación": 2.5, "Entretenimiento": 2.0},
}
N_COMERCIOS_RIESGOSOS = 3
MULT_COMERCIO_RIESGOSO = 5.0

# Patrones de fraude (C01): coeficientes en escala logit. Valores moderados y
# con ruido latente, para que la señal exista pero no sea trivial de aprender.
RUBROS_RIESGO_FRAUDE = ["Tecnología", "Turismo"]
UMBRAL_MONTO_ALTO = 2.5  # veces el gasto esperado de esa tarjeta en ese rubro
COEF_FRAUDE = {"madrugada": 1.4, "monto_alto": 1.1, "rubro_riesgo": 0.9, "comercio_nuevo": 0.9}
RUIDO_FRAUDE = 0.8  # desvío del término aleatorio: factores que nadie observa


def sigmoide(x):
    return 1.0 / (1.0 + np.exp(-x))


# ---------------------------------------------------------------------------
# Generación
# ---------------------------------------------------------------------------
def generar_calendario(rng):
    """Cuántas transacciones hay cada día: base x estacionalidad x ruido."""
    dias = pd.date_range(FECHA_INICIO, FECHA_FIN, freq="D")
    mes = np.asarray(dias.month)
    dia = np.asarray(dias.day)
    dow = np.asarray(dias.day_of_week)

    f_mes = np.array([FACTOR_MES[m] for m in mes])
    f_dow = np.array(FACTOR_DIA_SEMANA)[dow]
    # Los primeros días del mes se cobra el sueldo y sube el consumo.
    f_cobro = np.where(dia <= 5, 1.10, 1.0)
    # Aguinaldo: se cobra a mediados/fin de junio y antes de las fiestas.
    f_aguinaldo = np.where((mes == 6) & (dia >= 20), 1.12,
                           np.where((mes == 12) & (dia >= 15) & (dia <= 24), 1.25, 1.0))
    anios = np.asarray((dias - dias[0]).days) / 365.25
    f_tendencia = 1 + CRECIMIENTO_ANUAL * anios
    ruido = rng.lognormal(0, 0.04, len(dias))

    peso = f_mes * f_dow * f_cobro * f_aguinaldo * f_tendencia * ruido
    lam = peso / peso.sum() * N_TRANSACCIONES_OBJETIVO
    return dias, rng.poisson(lam)


def generar_comercios(rng):
    rubro_idx = np.repeat(np.arange(len(RUBROS)), RUBROS.n_comercios.values)
    # Lognormal: pocos comercios grandes concentran mucho volumen, como en la
    # realidad. Eso le da sentido a los rankings.
    tamano = rng.lognormal(0, 1.0, N_COMERCIOS) * RUBROS.escala_tamano.values[rubro_idx]

    nombres, usados = [], set()
    for r in rubro_idx:
        rubro = RUBROS.rubro.iloc[r]
        base = f"{rng.choice(PREFIJOS_NOMBRE[rubro])} {rng.choice(SUFIJOS_NOMBRE)}"
        nombre, k = base, 2
        while nombre in usados:  # nombres únicos para que los rankings no confundan
            nombre, k = f"{base} {k}", k + 1
        usados.add(nombre)
        nombres.append(nombre)

    comercios = pd.DataFrame({
        "comercio_id": np.arange(1, N_COMERCIOS + 1),
        "nombre": nombres,
        "rubro": RUBROS.rubro.values[rubro_idx],
    })
    return comercios, rubro_idx, tamano


def generar_tarjetas(rng, tamano):
    # Actividad muy desigual: algunas tarjetas compran mucho y otras casi nada.
    actividad = rng.gamma(0.8, 1.0, N_TARJETAS)
    # Nivel de gasto propio de cada tarjeta: define qué es "un monto alto para su perfil".
    nivel_gasto = rng.lognormal(0, 0.35, N_TARJETAS)
    # Perfil de pago: ~12% de tarjetas son propensas a fondos insuficientes,
    # así los rechazos 51 se repiten en las mismas tarjetas y no al azar.
    riesgo_pago = np.where(rng.random(N_TARJETAS) < 0.12, 3.5, 0.7)
    cliente = np.concatenate([
        np.arange(1, N_CLIENTES + 1),
        rng.integers(1, N_CLIENTES + 1, N_TARJETAS - N_CLIENTES),
    ])
    # Comercios habituales de cada tarjeta: hace que "comercio donde esa
    # tarjeta nunca compró" sea una señal con sentido.
    p_tamano = tamano / tamano.sum()
    favoritos = rng.choice(N_COMERCIOS, size=(N_TARJETAS, 6), p=p_tamano)
    return actividad / actividad.sum(), nivel_gasto, riesgo_pago, cliente, favoritos


def generar_transacciones(rng, dias, n_por_dia, rubro_idx, tamano, tarjetas):
    p_tarjeta, nivel_gasto, riesgo_pago, cliente, favoritos = tarjetas
    n = int(n_por_dia.sum())
    fecha = np.repeat(dias.values, n_por_dia)
    mes_tx = np.repeat(np.asarray(dias.month), n_por_dia)
    dia_tx = np.repeat(np.asarray(dias.day), n_por_dia)

    # --- Tarjeta y comercio -------------------------------------------------
    tarjeta = rng.choice(N_TARJETAS, n, p=p_tarjeta)
    # 75% de las compras van a un comercio habitual de la tarjeta; el resto,
    # a cualquiera según su tamaño y la estacionalidad de su rubro.
    usa_favorito = rng.random(n) < 0.75
    comercio_fav = favoritos[tarjeta, rng.integers(0, favoritos.shape[1], n)]
    comercio_libre = np.empty(n, dtype=np.int64)
    for m in range(1, 13):
        mascara = mes_tx == m
        if not mascara.any():
            continue
        f_rubro = np.array([FACTOR_RUBRO_MES.get(r, {}).get(m, 1.0) for r in RUBROS.rubro])
        pesos = tamano * f_rubro[rubro_idx]
        comercio_libre[mascara] = rng.choice(N_COMERCIOS, mascara.sum(), p=pesos / pesos.sum())
    comercio = np.where(usa_favorito, comercio_fav, comercio_libre)
    rubro_tx = rubro_idx[comercio]

    # --- Hora según el perfil horario del rubro -----------------------------
    nombres_perfil = list(PERFILES_HORARIOS)
    perfil_rubro = np.array([nombres_perfil.index(p) for p in RUBROS.perfil])
    perfil_tx = perfil_rubro[rubro_tx]
    hora = np.empty(n, dtype=np.int64)
    for i, nombre in enumerate(nombres_perfil):
        mascara = perfil_tx == i
        cdf = np.cumsum(PERFILES_HORARIOS[nombre])
        cdf = cdf / cdf[-1]
        hora[mascara] = np.searchsorted(cdf, rng.random(mascara.sum()), side="right")
    hora = np.clip(hora, 0, 23)
    segundos = hora * 3600 + rng.integers(0, 3600, n)
    fecha_hora = fecha + segundos.astype("timedelta64[s]")

    # --- Monto ----------------------------------------------------------------
    # ratio_perfil = cuánto se aleja esta compra del gasto esperado para esa
    # tarjeta en ese rubro. Se guarda para el patrón de fraude "monto alto".
    sigma = RUBROS.dispersion.values[rubro_tx]
    ratio_perfil = np.exp(sigma * rng.standard_normal(n))
    f_diciembre = np.where(mes_tx == 12, 1.08, 1.0)
    monto_uyu = RUBROS.ticket_mediano.values[rubro_tx] * nivel_gasto[tarjeta] * ratio_perfil * f_diciembre
    es_usd = rng.random(n) < RUBROS.prob_usd.values[rubro_tx]
    monto = np.where(es_usd, monto_uyu / COTIZACION_USD, monto_uyu)
    monto = np.round(np.maximum(monto, np.where(es_usd, 1.0, 20.0)), 2)

    # --- Cuotas ---------------------------------------------------------------
    # Más probable en rubros de bienes durables y en montos altos; en USD casi
    # siempre 1 cuota.
    # El +1.2 sube la propensión general: con tarjeta propia en Uruguay pagar en
    # cuotas es muy habitual, incluso en compras medianas.
    logit = RUBROS.logit_cuotas.values[rubro_tx] + 1.2 + 0.9 * np.log(ratio_perfil * nivel_gasto[tarjeta])
    p_cuotas = np.where(es_usd, 0.05, sigmoide(logit))
    en_cuotas = rng.random(n) < p_cuotas
    opciones = np.array([2, 3, 4, 5, 6, 8, 10, 12])
    pesos_chico = np.array([8, 30, 5, 4, 25, 5, 10, 13], dtype=float)
    pesos_grande = np.array([2, 10, 2, 2, 22, 6, 22, 34], dtype=float)
    grande = monto_uyu > 8000
    cuotas = np.ones(n, dtype=np.int64)
    m_chico, m_grande = en_cuotas & ~grande, en_cuotas & grande
    cuotas[m_chico] = rng.choice(opciones, m_chico.sum(), p=pesos_chico / pesos_chico.sum())
    cuotas[m_grande] = rng.choice(opciones, m_grande.sum(), p=pesos_grande / pesos_grande.sum())

    # --- Rechazos -------------------------------------------------------------
    madrugada = hora < 6
    monto_alto = ratio_perfil > UMBRAL_MONTO_ALTO
    exceso = np.clip(np.log(ratio_perfil), 0, None)
    fin_de_mes = dia_tx >= 24  # se acerca el cierre y el sueldo no llegó
    ajustes = {
        "51": riesgo_pago[tarjeta] * np.where(fin_de_mes, 1.5, 1.0) * (1 + 0.6 * exceso),
        "59": np.where(madrugada, 2.5, 1.0) * np.where(monto_alto, 2.0, 1.0),
        "61": np.where(monto_alto, 3.0, 1.0),
    }
    prob = np.column_stack([
        base * ajustes.get(cod, np.ones(n))
        for cod, base in zip(CODIGOS_RECHAZO.codigo, CODIGOS_RECHAZO.prob_base)
    ])
    prob_total = prob.sum(axis=1)
    rechazada = rng.random(n) < prob_total
    acumulada = np.cumsum(prob, axis=1) / prob_total[:, None]
    idx_codigo = (rng.random(n)[:, None] > acumulada).sum(axis=1)
    codigos = CODIGOS_RECHAZO.codigo.values.astype(object)
    codigo_rechazo = np.where(rechazada, codigos[np.minimum(idx_codigo, len(codigos) - 1)], None)

    return pd.DataFrame({
        "fecha_hora": fecha_hora,
        "tarjeta_id": tarjeta + 1,
        "cliente_id": cliente[tarjeta],
        "comercio_id": comercio + 1,
        "monto": monto,
        "moneda": np.where(es_usd, "USD", "UYU"),
        "cuotas": cuotas,
        "estado": np.where(rechazada, "rechazada", "aprobada"),
        "codigo_rechazo": codigo_rechazo,
        # Columnas auxiliares: no se cargan en la base, solo sirven para los
        # patrones de fraude de los contracargos.
        "_hora": hora,
        "_ratio_perfil": ratio_perfil,
        "_rubro": RUBROS.rubro.values[rubro_tx],
    })


def plantar_anomalias(rng, tx):
    dia = tx.fecha_hora.dt.date
    # Pregunta 18: las ventas perdidas por el corte directamente no existen.
    en_corte = (dia == ANOMALIA_CAIDA_DIA) & tx._hora.isin(ANOMALIA_CAIDA_HORAS)
    perdidas = en_corte & (rng.random(len(tx)) < ANOMALIA_CAIDA_PROB)
    tx = tx[~perdidas.values].reset_index(drop=True)

    # Pregunta 19: durante esa hora parte de las que iban a aprobarse se rechaza con 91.
    dia = tx.fecha_hora.dt.date
    en_hora = (dia == ANOMALIA_RECHAZOS_DIA) & (tx._hora == ANOMALIA_RECHAZOS_HORA) & (tx.estado == "aprobada")
    forzadas = en_hora & (rng.random(len(tx)) < ANOMALIA_RECHAZOS_PROB)
    tx.loc[forzadas, "estado"] = "rechazada"
    tx.loc[forzadas, "codigo_rechazo"] = "91"
    return tx, int(perdidas.sum()), int(forzadas.sum())


def generar_contracargos(rng, tx, tamano):
    ap = tx[tx.estado == "aprobada"]
    n = len(ap)

    # Patrones de fraude, todos observables al momento de autorizar la compra.
    madrugada = (ap._hora < 6).values
    monto_alto = (ap._ratio_perfil > UMBRAL_MONTO_ALTO).values
    rubro_riesgo = ap._rubro.isin(RUBROS_RIESGO_FRAUDE).values
    # tx ya está ordenado por fecha: cumcount == 0 es la primera compra de esa
    # tarjeta en ese comercio.
    comercio_nuevo = (ap.groupby(["tarjeta_id", "comercio_id"]).cumcount() == 0).values

    logit = (COEF_FRAUDE["madrugada"] * madrugada
             + COEF_FRAUDE["monto_alto"] * monto_alto
             + COEF_FRAUDE["rubro_riesgo"] * rubro_riesgo
             + COEF_FRAUDE["comercio_nuevo"] * comercio_nuevo
             + rng.normal(0, RUIDO_FRAUDE, n))
    # Se calibra el intercepto para que la tasa promedio de fraude sea la buscada.
    bajo, alto = -20.0, 0.0
    for _ in range(60):
        medio = (bajo + alto) / 2
        if sigmoide(medio + logit).mean() > OBJETIVO_TASA_C01:
            alto = medio
        else:
            bajo = medio
    p_c01 = sigmoide(bajo + logit)

    columnas = [p_c01]
    for motivo, base in PROB_OTROS_MOTIVOS.items():
        mult = ap._rubro.map(MULT_RUBRO_MOTIVO.get(motivo, {})).fillna(1.0).values
        columnas.append(base * mult)
    prob = np.column_stack(columnas)

    # Comercios riesgosos (para que la pregunta 17 tenga respuesta): se eligen
    # entre los medianos-grandes para que superen el mínimo de 100 compras.
    orden = np.argsort(-tamano)
    riesgosos = rng.choice(orden[15:45], N_COMERCIOS_RIESGOSOS, replace=False) + 1
    prob *= np.where(ap.comercio_id.isin(riesgosos).values, MULT_COMERCIO_RIESGOSO, 1.0)[:, None]

    prob_total = prob.sum(axis=1)
    tiene = rng.random(n) < prob_total
    acumulada = np.cumsum(prob, axis=1) / prob_total[:, None]
    idx_motivo = np.minimum((rng.random(n)[:, None] > acumulada).sum(axis=1), prob.shape[1] - 1)

    # Demora entre 5 y 90 días, concentrada entre 15 y 45.
    demora = np.clip(np.round(5 + rng.gamma(2.2, 13.0, n)), 5, 90).astype(int)
    parcial = rng.random(n) < 0.15
    monto_cb = np.where(parcial, np.round(ap.monto.values * rng.uniform(0.3, 0.9, n), 2), ap.monto.values)

    cb = pd.DataFrame({
        "transaccion_id": ap.transaccion_id.values,
        "fecha_recepcion": (ap.fecha_hora.dt.normalize() + pd.to_timedelta(demora, unit="D")).values,
        "codigo_motivo": MOTIVOS_CONTRACARGO.codigo.values[idx_motivo],
        "monto": monto_cb,
    })[tiene]
    # Los que llegarían después de ayer todavía "no llegaron": no se cargan.
    cb = cb[cb.fecha_recepcion.dt.date <= FECHA_FIN].reset_index(drop=True)
    cb.insert(0, "contracargo_id", np.arange(1, len(cb) + 1))
    cb["fecha_recepcion"] = cb.fecha_recepcion.dt.date

    patrones = pd.DataFrame({
        "madrugada": madrugada, "monto_alto": monto_alto,
        "rubro_riesgo": rubro_riesgo, "comercio_nuevo": comercio_nuevo,
        "es_c01": ap.transaccion_id.isin(cb.transaccion_id[cb.codigo_motivo == "C01"]).values,
    })
    return cb, riesgosos, patrones


# ---------------------------------------------------------------------------
# Carga en DuckDB
# ---------------------------------------------------------------------------
def cargar_duckdb(comercios, tx, cb):
    # Se recrea de cero: correr el script dos veces da exactamente lo mismo.
    for ruta in (RUTA_DB, RUTA_DB.with_suffix(".duckdb.wal")):
        ruta.unlink(missing_ok=True)
    RUTA_DB.parent.mkdir(exist_ok=True)
    con = duckdb.connect(str(RUTA_DB))

    # Las restricciones (claves, CHECK) documentan el modelo para el agente y
    # frenan datos inconsistentes al cargar.
    con.execute("""
        CREATE TABLE comercios (
            comercio_id INTEGER PRIMARY KEY,
            nombre      VARCHAR NOT NULL,
            rubro       VARCHAR NOT NULL
        )""")
    con.execute("""
        CREATE TABLE codigos_rechazo (
            codigo      VARCHAR PRIMARY KEY,
            descripcion VARCHAR NOT NULL
        )""")
    con.execute("""
        CREATE TABLE motivos_contracargo (
            codigo      VARCHAR PRIMARY KEY,
            descripcion VARCHAR NOT NULL
        )""")
    con.execute("""
        CREATE TABLE transacciones (
            transaccion_id BIGINT PRIMARY KEY,
            fecha_hora     TIMESTAMP NOT NULL,
            tarjeta_id     INTEGER NOT NULL,
            cliente_id     INTEGER NOT NULL,
            comercio_id    INTEGER NOT NULL REFERENCES comercios (comercio_id),
            monto          DECIMAL(12, 2) NOT NULL,
            moneda         VARCHAR NOT NULL CHECK (moneda IN ('UYU', 'USD')),
            cuotas         SMALLINT NOT NULL CHECK (cuotas BETWEEN 1 AND 12),
            estado         VARCHAR NOT NULL CHECK (estado IN ('aprobada', 'rechazada')),
            codigo_rechazo VARCHAR REFERENCES codigos_rechazo (codigo),
            CHECK ((estado = 'aprobada') = (codigo_rechazo IS NULL))
        )""")
    con.execute("""
        CREATE TABLE contracargos (
            contracargo_id  INTEGER PRIMARY KEY,
            transaccion_id  BIGINT NOT NULL REFERENCES transacciones (transaccion_id),
            fecha_recepcion DATE NOT NULL,
            codigo_motivo   VARCHAR NOT NULL REFERENCES motivos_contracargo (codigo),
            monto           DECIMAL(12, 2) NOT NULL
        )""")

    con.register("df_comercios", comercios)
    con.register("df_codigos", CODIGOS_RECHAZO[["codigo", "descripcion"]])
    con.register("df_motivos", MOTIVOS_CONTRACARGO)
    con.register("df_tx", tx)
    con.register("df_cb", cb)
    con.execute("INSERT INTO comercios SELECT comercio_id, nombre, rubro FROM df_comercios")
    con.execute("INSERT INTO codigos_rechazo SELECT codigo, descripcion FROM df_codigos")
    con.execute("INSERT INTO motivos_contracargo SELECT codigo, descripcion FROM df_motivos")
    con.execute("""
        INSERT INTO transacciones
        SELECT transaccion_id, fecha_hora, tarjeta_id, cliente_id, comercio_id,
               monto, moneda, cuotas, estado, codigo_rechazo
        FROM df_tx""")
    con.execute("""
        INSERT INTO contracargos
        SELECT contracargo_id, transaccion_id, fecha_recepcion, codigo_motivo, monto
        FROM df_cb""")
    return con


# ---------------------------------------------------------------------------
# Verificación de anomalías: calcula las respuestas con SQL sobre la base
# ---------------------------------------------------------------------------
def respuesta_p18(con):
    return con.execute("""
        WITH diario AS (
            SELECT CAST(fecha_hora AS DATE) AS dia, SUM(monto)::DOUBLE AS facturacion
            FROM transacciones
            WHERE estado = 'aprobada' AND moneda = 'UYU'
            GROUP BY 1
        )
        SELECT s.dia, s.facturacion, AVG(p.facturacion) AS promedio_4_semanas,
               s.facturacion / AVG(p.facturacion) - 1 AS variacion
        FROM diario s
        JOIN diario p ON date_diff('day', p.dia, s.dia) IN (7, 14, 21, 28)
        WHERE s.dia BETWEEN ? AND ?
        GROUP BY s.dia, s.facturacion
        ORDER BY s.dia
    """, [SEMANA_PASADA_INICIO, SEMANA_PASADA_FIN]).df()


def franjas_p19(con):
    """Todas las franjas con al menos 50 intentos, ordenadas por tasa de rechazo."""
    return con.execute("""
        WITH sem AS (
            SELECT * FROM transacciones
            WHERE CAST(fecha_hora AS DATE) BETWEEN ? AND ?
        ),
        tasa_semana AS (
            SELECT AVG(CASE WHEN estado = 'rechazada' THEN 1.0 ELSE 0.0 END) AS t FROM sem
        ),
        franjas AS (
            SELECT date_trunc('hour', fecha_hora) AS franja, COUNT(*) AS intentos,
                   AVG(CASE WHEN estado = 'rechazada' THEN 1.0 ELSE 0.0 END) AS tasa_rechazo
            FROM sem GROUP BY 1
        ),
        codigo_top AS (
            SELECT date_trunc('hour', fecha_hora) AS franja, codigo_rechazo,
                   ROW_NUMBER() OVER (PARTITION BY date_trunc('hour', fecha_hora)
                                      ORDER BY COUNT(*) DESC, codigo_rechazo) AS orden
            FROM sem WHERE estado = 'rechazada' GROUP BY 1, 2
        )
        SELECT f.franja, f.intentos, f.tasa_rechazo, t.t AS tasa_semana,
               f.tasa_rechazo > 2 * t.t AS supera_umbral, c.codigo_rechazo AS codigo_mas_frecuente
        FROM franjas f
        CROSS JOIN tasa_semana t
        LEFT JOIN codigo_top c ON c.franja = f.franja AND c.orden = 1
        WHERE f.intentos >= 50
        ORDER BY f.tasa_rechazo DESC
    """, [SEMANA_PASADA_INICIO, SEMANA_PASADA_FIN]).df()


def respuesta_p17(con):
    # Ventana de 90 días de compras maduras: se excluyen las de los últimos 90
    # días porque la demora máxima de un contracargo es 90 días.
    fin = FECHA_REFERENCIA - timedelta(days=90)
    inicio = fin - timedelta(days=90)
    df = con.execute("""
        SELECT t.comercio_id, c.nombre, c.rubro,
               COUNT(*) AS aprobadas,
               COUNT(cb.contracargo_id) AS con_contracargo,
               COUNT(cb.contracargo_id) / COUNT(*) AS tasa
        FROM transacciones t
        JOIN comercios c USING (comercio_id)
        LEFT JOIN contracargos cb USING (transaccion_id)
        WHERE t.estado = 'aprobada' AND t.fecha_hora >= ? AND t.fecha_hora < ?
        GROUP BY ALL
        HAVING COUNT(*) >= 500 AND COUNT(cb.contracargo_id) / COUNT(*) > 0.015
        ORDER BY tasa DESC, t.comercio_id
    """, [inicio, fin]).df()
    return df, inicio, fin


# ---------------------------------------------------------------------------
# Resumen
# ---------------------------------------------------------------------------
def imprimir_resumen(con):
    def titulo(texto):
        print(f"\n{'=' * 70}\n{texto}\n{'=' * 70}")

    pd.set_option("display.width", 140)
    pd.set_option("display.max_columns", 20)

    titulo("FILAS POR TABLA")
    for tabla in ["comercios", "codigos_rechazo", "motivos_contracargo", "transacciones", "contracargos"]:
        print(f"  {tabla:<22}{con.execute(f'SELECT COUNT(*) FROM {tabla}').fetchone()[0]:>10,}")

    titulo("RECHAZOS")
    tasa = con.execute("SELECT AVG(CASE WHEN estado='rechazada' THEN 1.0 ELSE 0 END) FROM transacciones").fetchone()[0]
    print(f"  Tasa de rechazo global: {tasa:.2%}\n")
    print(con.execute("""
        SELECT t.codigo_rechazo AS codigo, r.descripcion, COUNT(*) AS cantidad,
               ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct
        FROM transacciones t JOIN codigos_rechazo r ON r.codigo = t.codigo_rechazo
        GROUP BY ALL ORDER BY cantidad DESC
    """).df().to_string(index=False))

    titulo("CONTRACARGOS")
    global_ = con.execute("""
        SELECT COUNT(cb.contracargo_id) / COUNT(*) FROM transacciones t
        LEFT JOIN contracargos cb USING (transaccion_id) WHERE t.estado = 'aprobada'
    """).fetchone()[0]
    # Compras de hace más de 90 días ya recibieron todos sus contracargos.
    maduras = con.execute("""
        SELECT COUNT(cb.contracargo_id) / COUNT(*) FROM transacciones t
        LEFT JOIN contracargos cb USING (transaccion_id)
        WHERE t.estado = 'aprobada' AND t.fecha_hora < ?
    """, [FECHA_FIN - timedelta(days=90)]).fetchone()[0]
    print(f"  Tasa sobre todas las aprobadas:                {global_:.3%}")
    print(f"  Tasa sobre compras con más de 90 días (maduras): {maduras:.3%}\n")
    print(con.execute("""
        SELECT m.codigo, m.descripcion, COUNT(*) AS cantidad,
               ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct,
               ROUND(AVG(cb.fecha_recepcion - CAST(t.fecha_hora AS DATE)), 1) AS demora_media_dias
        FROM contracargos cb
        JOIN motivos_contracargo m ON m.codigo = cb.codigo_motivo
        JOIN transacciones t USING (transaccion_id)
        GROUP BY ALL ORDER BY m.codigo
    """).df().to_string(index=False))

    titulo("VOLUMEN POR MES")
    print(con.execute("""
        SELECT strftime(fecha_hora, '%Y-%m') AS mes,
               COUNT(*) AS intentos,
               COUNT(*) FILTER (WHERE estado = 'aprobada') AS aprobadas,
               ROUND(100.0 * AVG(CASE WHEN estado='rechazada' THEN 1 ELSE 0 END), 2) AS pct_rechazo,
               ROUND(SUM(monto) FILTER (WHERE estado='aprobada' AND moneda='UYU') / 1e6, 2) AS fact_uyu_millones,
               ROUND(SUM(monto) FILTER (WHERE estado='aprobada' AND moneda='USD') / 1e3, 1) AS fact_usd_miles,
               ROUND(AVG(monto) FILTER (WHERE estado='aprobada' AND moneda='UYU'), 0) AS ticket_uyu,
               (SELECT COUNT(*) FROM contracargos cb JOIN transacciones t2 USING (transaccion_id)
                WHERE strftime(t2.fecha_hora, '%Y-%m') = strftime(t.fecha_hora, '%Y-%m')) AS cb_por_fecha_compra
        FROM transacciones t
        GROUP BY 1 ORDER BY 1
    """).df().to_string(index=False))

    titulo("MONEDA Y CUOTAS (aprobadas)")
    print(con.execute("""
        SELECT moneda, COUNT(*) AS cantidad, ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct
        FROM transacciones WHERE estado = 'aprobada' GROUP BY 1 ORDER BY 2 DESC
    """).df().to_string(index=False))
    print()
    print(con.execute("""
        SELECT cuotas, COUNT(*) AS cantidad, ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct
        FROM transacciones WHERE estado = 'aprobada' GROUP BY 1 ORDER BY 1
    """).df().to_string(index=False))


def lift_fraude(patrones):
    filas = []
    for p in ["madrugada", "monto_alto", "rubro_riesgo", "comercio_nuevo"]:
        con_p = patrones.es_c01[patrones[p]].mean()
        sin_p = patrones.es_c01[~patrones[p]].mean()
        filas.append({"patron": p, "pct_compras_con_patron": 100 * patrones[p].mean(),
                      "tasa_c01_con": 100 * con_p, "tasa_c01_sin": 100 * sin_p, "lift": con_p / sin_p})
    return pd.DataFrame(filas)


def verificar(con, patrones):
    print(f"\n{'=' * 70}\nVERIFICACIÓN DE ANOMALÍAS (semana {SEMANA_PASADA_INICIO} a {SEMANA_PASADA_FIN})\n{'=' * 70}")
    ok = True

    p18 = respuesta_p18(con)
    print("\nPregunta 18: variación de cada día contra el promedio de los 4 mismos días anteriores")
    print(p18.assign(dia_semana=pd.to_datetime(p18.dia).dt.day_name()).to_string(index=False))
    dias_p18 = sorted(pd.to_datetime(p18.dia[p18.variacion < -0.30]).dt.date)
    esperado = [ANOMALIA_CAIDA_DIA]
    print(f"\n  Días con caída > 30%: {dias_p18}  |  esperado: {esperado}")
    print("  -> OK" if dias_p18 == esperado else "  -> FALLA")
    ok &= dias_p18 == esperado

    p19 = franjas_p19(con)
    print("\nPregunta 19: las 5 franjas con mayor tasa de rechazo (con >= 50 intentos)")
    print(p19.head(5).to_string(index=False))
    franjas = sorted(pd.to_datetime(p19.franja[p19.supera_umbral]))
    esperado = [pd.Timestamp(ANOMALIA_RECHAZOS_DIA) + pd.Timedelta(hours=ANOMALIA_RECHAZOS_HORA)]
    codigo_ok = (p19.codigo_mas_frecuente[p19.supera_umbral] == "91").all()
    print(f"\n  Franjas que superan el umbral: {[str(f) for f in franjas]}  |  esperado: {[str(e) for e in esperado]}")
    print(f"  Código más frecuente en la franja = 91: {codigo_ok}")
    print("  -> OK" if franjas == esperado and codigo_ok else "  -> FALLA")
    ok &= franjas == esperado and codigo_ok

    print("\nPatrones de fraude (C01): tasa de fraude con y sin cada patrón")
    print(lift_fraude(patrones).round(3).to_string(index=False))
    return ok, p18, p19


# ---------------------------------------------------------------------------
# Hoja de respuestas
# ---------------------------------------------------------------------------
def escribir_hoja(p18, p19, p17, periodo17, riesgosos, comercios, lift, n_perdidas, n_forzadas):
    fila18 = p18[pd.to_datetime(p18.dia).dt.date == ANOMALIA_CAIDA_DIA].iloc[0]
    fila19 = p19[p19.supera_umbral].iloc[0]
    segunda19 = p19[~p19.supera_umbral].iloc[0]
    resto18 = p18[pd.to_datetime(p18.dia).dt.date != ANOMALIA_CAIDA_DIA]
    nombres_riesgosos = comercios.set_index("comercio_id").loc[riesgosos]
    inicio17, fin17 = periodo17

    tabla17 = "\n".join(
        f"| {r.comercio_id} | {r.nombre} | {r.rubro} | {r.aprobadas} | {r.con_contracargo} | {r.tasa:.2%} |"
        for r in p17.itertuples()
    ) or "| (ninguno) | | | | | |"
    tabla_lift = "\n".join(
        f"| {r.patron} | {r.pct_compras_con_patron:.1f}% | {r.tasa_c01_con:.3f}% | {r.tasa_c01_sin:.3f}% | {r.lift:.1f}x |"
        for r in lift.itertuples()
    )

    texto = f"""# Hoja de respuestas: anomalías y patrones plantados

> **El agente NUNCA debe leer esta carpeta.** Es la referencia para evaluar sus
> respuestas. Este archivo lo genera `src/generar_datos.py`; no editarlo a mano.

- Semilla: `{SEMILLA}` · Fecha de referencia ("hoy"): **{FECHA_REFERENCIA}** · Datos: {FECHA_INICIO} a {FECHA_FIN}
- "Semana pasada" para las preguntas: **{SEMANA_PASADA_INICIO} (lunes) a {SEMANA_PASADA_FIN} (domingo)**

## Pregunta 18: caída de facturación

**Qué se plantó:** un corte simulado de la red de POS el **{ANOMALIA_CAIDA_DIA} (miércoles)**
entre las {ANOMALIA_CAIDA_HORAS.start}:00 y las {ANOMALIA_CAIDA_HORAS.stop - 1}:59. Se eliminó el
{ANOMALIA_CAIDA_PROB:.0%} de las transacciones de esa franja ({n_perdidas:,} transacciones que "no ocurrieron").

**Respuesta esperada:** solo el **{ANOMALIA_CAIDA_DIA}**.
- Facturación UYU del día: {fila18.facturacion:,.0f}
- Promedio de los 4 miércoles anteriores: {fila18.promedio_4_semanas:,.0f}
- Variación: **{fila18.variacion:.1%}** (umbral: -30%)
- El resto de los días de la semana varió entre {resto18.variacion.min():.1%} y {resto18.variacion.max():.1%}.

## Pregunta 19: pico de rechazos

**Qué se plantó:** el **{ANOMALIA_RECHAZOS_DIA} (viernes) de {ANOMALIA_RECHAZOS_HORA}:00 a {ANOMALIA_RECHAZOS_HORA}:59**
el emisor dejó de responder. El {ANOMALIA_RECHAZOS_PROB:.0%} de las transacciones que se iban a aprobar se rechazó
con código **91 (Emisor no disponible)** ({n_forzadas} transacciones).

**Respuesta esperada:** una sola franja, **{fila19.franja:%Y-%m-%d %H:00}**.
- Intentos: {fila19.intentos} · Tasa de rechazo: **{fila19.tasa_rechazo:.1%}**
- Tasa de toda la semana: {fila19.tasa_semana:.2%} (umbral = el doble: {2 * fila19.tasa_semana:.2%})
- Código más frecuente: **{fila19.codigo_mas_frecuente}**
- La siguiente franja con más rechazos ({segunda19.franja:%Y-%m-%d %H:00}) tuvo {segunda19.tasa_rechazo:.1%}, debajo del umbral.

## Pregunta 17: comercios con tasa de contracargos > 1,5%

**Qué se plantó:** {N_COMERCIOS_RIESGOSOS} comercios con probabilidad de contracargo multiplicada por {MULT_COMERCIO_RIESGOSO:.0f}:
{", ".join(f"{cid} ({nombres_riesgosos.loc[cid, 'nombre']})" for cid in riesgosos)}.

**Respuesta esperada** (compras aprobadas del {inicio17} al {fin17 - timedelta(days=1)}, mínimo 500 compras,
tasa > 1,5%, por fecha de compra; se excluyen los últimos 90 días porque no están maduros):

| comercio_id | nombre | rubro | aprobadas | con contracargo | tasa |
|---|---|---|---|---|---|
{tabla17}

## Patrones de fraude (contracargos C01), para el modelo de la v2

La probabilidad de que una compra aprobada termine en un contracargo C01 sale de una regresión
logística con estos patrones (coeficientes en escala logit) más un término aleatorio
normal con desvío {RUIDO_FRAUDE} (factores que nadie observa). Por eso la señal es moderada y no perfecta.

| Patrón | Definición | Coeficiente |
|---|---|---|
| madrugada | hora de la compra entre 0:00 y 5:59 | {COEF_FRAUDE['madrugada']} |
| monto_alto | monto mayor a {UMBRAL_MONTO_ALTO}× el gasto esperado de esa tarjeta en ese rubro | {COEF_FRAUDE['monto_alto']} |
| rubro_riesgo | rubro {" o ".join(RUBROS_RIESGO_FRAUDE)} | {COEF_FRAUDE['rubro_riesgo']} |
| comercio_nuevo | primera compra aprobada de esa tarjeta en ese comercio | {COEF_FRAUDE['comercio_nuevo']} |

Resultado medido en los datos (contracargos C01 efectivamente recibidos):

| Patrón | % de compras con el patrón | Tasa C01 con | Tasa C01 sin | Lift |
|---|---|---|---|---|
{tabla_lift}

Además, en los {N_COMERCIOS_RIESGOSOS} comercios riesgosos de la pregunta 17 todos los motivos (incluido C01)
están multiplicados por {MULT_COMERCIO_RIESGOSO:.0f}.

## Otros patrones de negocio (no son anomalías, pero explican los datos)

- Estacionalidad: diciembre ×1,35; aguinaldo (20–30 de junio ×1,12, 15–24 de diciembre ×1,25);
  primeros 5 días del mes ×1,10 (cobro de sueldo); sábado alto, domingo bajo; crecimiento de {CRECIMIENTO_ANUAL:.0%} anual.
- Rubros con estacionalidad propia: turismo en enero/julio, educación en febrero/marzo, indumentaria,
  electrodomésticos y tecnología en diciembre.
- Rechazos 51 (fondos insuficientes): más frecuentes desde el día 24 del mes, en montos altos y en ~12% de
  tarjetas con perfil de pago riesgoso.
"""
    RUTA_HOJA.parent.mkdir(parents=True, exist_ok=True)
    RUTA_HOJA.write_text(texto, encoding="utf-8")


# ---------------------------------------------------------------------------
def main():
    assert SEMANA_PASADA_INICIO <= ANOMALIA_CAIDA_DIA <= SEMANA_PASADA_FIN
    assert SEMANA_PASADA_INICIO <= ANOMALIA_RECHAZOS_DIA <= SEMANA_PASADA_FIN
    rng = np.random.default_rng(SEMILLA)

    dias, n_por_dia = generar_calendario(rng)
    comercios, rubro_idx, tamano = generar_comercios(rng)
    tarjetas = generar_tarjetas(rng, tamano)
    tx = generar_transacciones(rng, dias, n_por_dia, rubro_idx, tamano, tarjetas)
    tx = tx.sort_values("fecha_hora", kind="stable").reset_index(drop=True)
    tx, n_perdidas, n_forzadas = plantar_anomalias(rng, tx)
    tx.insert(0, "transaccion_id", np.arange(1, len(tx) + 1))
    cb, riesgosos, patrones = generar_contracargos(rng, tx, tamano)

    con = cargar_duckdb(comercios, tx, cb)
    imprimir_resumen(con)
    ok, p18, p19 = verificar(con, patrones)
    p17, inicio17, fin17 = respuesta_p17(con)

    print(f"\nPregunta 17: comercios con tasa > 1,5% (compras del {inicio17} al {fin17 - timedelta(days=1)})")
    print(p17.to_string(index=False))
    encontrados, esperado = sorted(int(c) for c in p17.comercio_id), sorted(int(c) for c in riesgosos)
    print(f"\n  Comercios encontrados: {encontrados}  |  plantados: {esperado}")
    print("  -> OK" if encontrados == esperado else "  -> FALLA")
    ok &= encontrados == esperado
    con.close()

    if not ok:
        sys.exit("\nLa verificación de anomalías FALLÓ: no se escribió la hoja de respuestas.")
    escribir_hoja(p18, p19, p17, (inicio17, fin17), riesgosos, comercios,
                  lift_fraude(patrones), n_perdidas, n_forzadas)
    print(f"\nVerificación OK. Base: {RUTA_DB.relative_to(RAIZ)} · Hoja: {RUTA_HOJA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
