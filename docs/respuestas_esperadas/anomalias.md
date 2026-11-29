# Hoja de respuestas: anomalías y patrones plantados

> **El agente NUNCA debe leer esta carpeta.** Es la referencia para evaluar sus
> respuestas. Este archivo lo genera `src/generar_datos.py`; no editarlo a mano.

- Semilla: `42` · Fecha de referencia ("hoy"): **2026-11-29** · Datos: 2025-10-01 a 2026-11-28
- "Semana pasada" para las preguntas: **2026-11-16 (lunes) a 2026-11-22 (domingo)**

## Pregunta 18: caída de facturación

**Qué se plantó:** un corte simulado de la red de POS el **2026-11-18 (miércoles)**
entre las 10:00 y las 17:59. Se eliminó el
92% de las transacciones de esa franja (454 transacciones que "no ocurrieron").

**Respuesta esperada:** solo el **2026-11-18**.
- Facturación UYU del día: 1,259,855
- Promedio de los 4 miércoles anteriores: 2,739,547
- Variación: **-54.0%** (umbral: -30%)
- El resto de los días de la semana varió entre -16.0% y 3.2%.

## Pregunta 19: pico de rechazos

**Qué se plantó:** el **2026-11-20 (viernes) de 20:00 a 20:59**
el emisor dejó de responder. El 42% de las transacciones que se iban a aprobar se rechazó
con código **91 (Emisor no disponible)** (32 transacciones).

**Respuesta esperada:** una sola franja, **2026-11-20 20:00**.
- Intentos: 88 · Tasa de rechazo: **45.5%**
- Tasa de toda la semana: 7.82% (umbral = el doble: 15.63%)
- Código más frecuente: **91**
- La siguiente franja con más rechazos (2026-11-19 21:00) tuvo 12.9%, debajo del umbral.

## Pregunta 17: comercios con tasa de contracargos > 1%

**Qué se plantó:** 3 comercios con probabilidad de contracargo multiplicada por 5:
57 (Estación de Servicio del Sur), 20 (Autoservice del Este), 156 (Odontología Oriental).

**Respuesta esperada** (compras aprobadas del 2026-08-01 al 2026-10-31, mínimo 100 compras, por fecha de compra):

| comercio_id | nombre | rubro | aprobadas | con contracargo | tasa |
|---|---|---|---|---|---|
| 156 | Odontología Oriental | Salud | 954 | 27 | 2.83% |
| 20 | Autoservice del Este | Supermercados | 967 | 22 | 2.28% |
| 129 | Tecno San Martín 2 | Tecnología | 182 | 4 | 2.20% |
| 122 | Electrodomésticos San Martín | Electrodomésticos | 100 | 2 | 2.00% |
| 131 | Informática Punta Carretas | Tecnología | 170 | 3 | 1.76% |
| 57 | Estación de Servicio del Sur | Combustible | 737 | 13 | 1.76% |
| 136 | Informática San Martín | Tecnología | 179 | 3 | 1.68% |
| 158 | Odontología La Rambla | Salud | 120 | 2 | 1.67% |
| 132 | Informática La Rambla | Tecnología | 260 | 4 | 1.54% |
| 96 | Boutique del Este | Indumentaria | 132 | 2 | 1.52% |
| 99 | Tienda del Puerto | Indumentaria | 276 | 4 | 1.45% |
| 190 | Cine San Martín 2 | Entretenimiento | 140 | 2 | 1.43% |
| 130 | Tecno Pocitos | Tecnología | 153 | 2 | 1.31% |
| 62 | Restaurante Centro | Restaurantes | 643 | 8 | 1.24% |
| 159 | Óptica Oriental | Salud | 248 | 3 | 1.21% |
| 137 | Informática La Rambla 2 | Tecnología | 169 | 2 | 1.18% |
| 184 | Parque de Diversiones Sayago | Entretenimiento | 256 | 3 | 1.17% |
| 105 | Tienda Austral 2 | Indumentaria | 177 | 2 | 1.13% |
| 144 | Hotel del Prado | Turismo | 177 | 2 | 1.13% |
| 91 | Tienda Centro | Indumentaria | 671 | 7 | 1.04% |
| 13 | Almacén Carrasco 2 | Supermercados | 994 | 10 | 1.01% |

## Patrones de fraude (contracargos C01), para el modelo de la v2

La probabilidad de que una compra aprobada termine en un contracargo C01 sale de una regresión
logística con estos patrones (coeficientes en escala logit) más un término aleatorio
normal con desvío 0.8 (factores que nadie observa). Por eso la señal es moderada y no perfecta.

| Patrón | Definición | Coeficiente |
|---|---|---|
| madrugada | hora de la compra entre 0:00 y 5:59 | 1.4 |
| monto_alto | monto mayor a 2.5× el gasto esperado de esa tarjeta en ese rubro | 1.1 |
| rubro_riesgo | rubro Tecnología o Turismo | 0.9 |
| comercio_nuevo | primera compra aprobada de esa tarjeta en ese comercio | 0.9 |

Resultado medido en los datos (contracargos C01 efectivamente recibidos):

| Patrón | % de compras con el patrón | Tasa C01 con | Tasa C01 sin | Lift |
|---|---|---|---|---|
| madrugada | 2.1% | 0.641% | 0.176% | 3.6x |
| monto_alto | 7.8% | 0.475% | 0.162% | 2.9x |
| rubro_riesgo | 4.3% | 0.451% | 0.174% | 2.6x |
| comercio_nuevo | 49.8% | 0.267% | 0.107% | 2.5x |

Además, en los 3 comercios riesgosos de la pregunta 17 todos los motivos (incluido C01)
están multiplicados por 5.

## Otros patrones de negocio (no son anomalías, pero explican los datos)

- Estacionalidad: diciembre ×1,35; aguinaldo (20–30 de junio ×1,12, 15–24 de diciembre ×1,25);
  primeros 5 días del mes ×1,10 (cobro de sueldo); sábado alto, domingo bajo; crecimiento de 8% anual.
- Rubros con estacionalidad propia: turismo en enero/julio, educación en febrero/marzo, indumentaria,
  electrodomésticos y tecnología en diciembre.
- Rechazos 51 (fondos insuficientes): más frecuentes desde el día 24 del mes, en montos altos y en ~12% de
  tarjetas con perfil de pago riesgoso.
