# Respuestas esperadas del set v1

> **El agente NUNCA debe leer esta carpeta.** Generado por `src/respuestas_esperadas.py`; no editar a mano.

Fecha de referencia ("hoy"): **2026-11-29**. Ayer: 2026-11-28.

## Pregunta 1: ¿Cuánto se facturó la semana pasada, en UYU y en USD por separado?

Consulta: `sql/p01.sql`

| moneda | facturacion |
|---|---|
| UYU | 17216143.34 |
| USD | 38741.49 |

## Pregunta 2: ¿Cuántas transacciones aprobadas hubo ayer?

Consulta: `sql/p02.sql`

| transacciones_aprobadas |
|---|
| 986 |

## Pregunta 3: ¿Cuál fue el ticket promedio del mes pasado, en UYU y en USD por separado?

Consulta: `sql/p03.sql`

| moneda | transacciones_aprobadas | facturacion | ticket_promedio |
|---|---|---|---|
| UYU | 27285 | 88385470.35 | 3239.34 |
| USD | 598 | 170335.35 | 284.84 |

## Pregunta 4: Del total de transacciones aprobadas del mes pasado, ¿qué porcentaje (por cantidad) fue en cuotas, y cuál es el promedio de cuotas de esas compras en cuotas?

Consulta: `sql/p04.sql`

| aprobadas | en_cuotas | pct_en_cuotas | promedio_cuotas |
|---|---|---|---|
| 27883 | 9562 | 34.29 | 6.39 |

## Pregunta 5: ¿Cuánto varió en % la facturación en UYU del mes pasado contra el mes anterior? Cálculo: (mes pasado - mes anterior) / mes anterior.

Consulta: `sql/p05.sql`

| mes_anterior | mes_pasado | variacion_pct |
|---|---|---|
| 80561411.05 | 88385470.35 | 9.71 |

## Pregunta 6: ¿Cuánto varió en % la facturación en UYU de este mes a la fecha (día 1 hasta ayer) contra los mismos días del mes anterior?

Consulta: `sql/p06.sql`

| dias_comparados | mismos_dias_mes_anterior | mes_actual_a_la_fecha | variacion_pct |
|---|---|---|---|
| 28 | 79358198.39 | 75167657.02 | -5.28 |

## Pregunta 7: ¿Qué rubro tuvo el mayor aumento de facturación en UYU (diferencia en monto, no en %) del mes pasado contra el mes anterior?

Consulta: `sql/p07.sql`

| rubro | mes_anterior | mes_pasado | aumento |
|---|---|---|---|
| Supermercados | 20425408.32 | 22131677.30 | 1706268.98 |
| Turismo | 2660125.30 | 4080479.53 | 1420354.23 |
| Electrodomésticos | 11720624.93 | 12901638.88 | 1181013.95 |

## Pregunta 9: ¿Cuáles son los 10 comercios con mayor facturación en UYU del mes pasado?

Consulta: `sql/p09.sql`

| comercio_id | nombre | rubro | facturacion |
|---|---|---|---|
| 124 | Electro Hogar del Puerto 2 | Electrodomésticos | 6181988.32 |
| 2 | Supermercado Austral | Supermercados | 3777865.68 |
| 127 | Informática La Esquina | Tecnología | 3449022.05 |
| 119 | Electrodomésticos Unión | Electrodomésticos | 2228882.63 |
| 94 | Boutique Sayago | Indumentaria | 2091057.08 |
| 15 | Autoservice Carrasco | Supermercados | 2079195.11 |
| 104 | Moda Oriental | Indumentaria | 2015069.55 |
| 16 | Supermercado Punta Carretas | Supermercados | 1908460.46 |
| 134 | Informática del Este | Tecnología | 1599647.24 |
| 17 | Almacén Punta Carretas 2 | Supermercados | 1468743.71 |

## Pregunta 11: ¿Qué 10 comercios tuvieron la mayor tasa de rechazo el mes pasado, considerando solo los que tuvieron al menos 100 intentos?

Consulta: `sql/p11.sql`

| comercio_id | nombre | intentos | rechazadas | tasa_rechazo_pct |
|---|---|---|---|---|
| 75 | Café Carrasco 2 | 166 | 21 | 12.65 |
| 156 | Odontología Oriental | 377 | 42 | 11.14 |
| 3 | Supermercado del Sur | 390 | 42 | 10.77 |
| 94 | Boutique Sayago | 661 | 71 | 10.74 |
| 28 | Farmacia La Rambla | 417 | 43 | 10.31 |
| 173 | Ferretería Punta Carretas | 137 | 14 | 10.22 |
| 7 | Almacén Carrasco | 208 | 21 | 10.10 |
| 22 | Almacén Austral 2 | 259 | 26 | 10.04 |
| 33 | Farmacia Unión | 133 | 13 | 9.77 |
| 150 | Odontología Sayago | 185 | 18 | 9.73 |

## Pregunta 12: ¿Cuál fue la tasa de rechazo de ayer, y cuáles fueron los 3 códigos de rechazo con más cantidad de rechazos?

Consulta: `sql/p12.sql`

| intentos | rechazadas | tasa_rechazo_pct | codigo_rechazo | descripcion | cantidad |
|---|---|---|---|---|---|
| 1087 | 101 | 9.29 | 51 | Fondos insuficientes | 59 |
| 1087 | 101 | 9.29 | 05 | No autorizada | 10 |
| 1087 | 101 | 9.29 | 59 | Sospecha de fraude | 6 |

## Pregunta 16: ¿Cuántos contracargos se recibieron el mes pasado (por fecha de recepción) y por qué monto total en UYU, abiertos por motivo?

Consulta: `sql/p16.sql`

| codigo | descripcion | cantidad | monto_uyu | cantidad_usd |
|---|---|---|---|---|
| C01 | No reconocida por el titular (fraude) | 46 | 212069.44 | 2 |
| C02 | Mercadería no recibida | 34 | 122312.11 | 0 |
| C03 | Producto no conforme | 24 | 68556.35 | 0 |
| C04 | Cargo duplicado | 20 | 44438.53 | 0 |
| C05 | Servicio cancelado | 17 | 41363.45 | 0 |

## Pregunta 17: ¿Qué comercios tienen una tasa de contracargos mayor a 1,5%? Ventana: compras aprobadas desde hoy - 180 días hasta hoy - 91 días (inclusive).

Consulta: `sql/p17.sql`

| comercio_id | nombre | rubro | aprobadas | con_contracargo | tasa_pct |
|---|---|---|---|---|---|
| 156 | Odontología Oriental | Salud | 956 | 33 | 3.45 |
| 20 | Autoservice del Este | Supermercados | 937 | 24 | 2.56 |
| 57 | Estación de Servicio del Sur | Combustible | 728 | 15 | 2.06 |

## Pregunta 18: ¿Qué días de la semana pasada tuvieron una facturación en UYU más de 30% por debajo del promedio del mismo día de la semana en las 4 semanas anteriores?

Consulta: `sql/p18.sql`

| dia | dia_semana | facturacion | promedio_4_semanas | variacion_pct |
|---|---|---|---|---|
| 2026-11-18 | Wednesday | 1259855.23 | 2739547.47 | -54.01 |

## Pregunta 19: ¿En qué franjas de una hora de la semana pasada la tasa de rechazo fue más del doble de la tasa de rechazo de toda esa semana (solo franjas con al menos 50 intentos)? Para cada franja, ¿cuál fue el código de rechazo más frecuente?

Consulta: `sql/p19.sql`

| franja | intentos | tasa_rechazo_pct | tasa_semana_pct | codigo_mas_frecuente | descripcion |
|---|---|---|---|---|---|
| 2026-11-20 20:00 | 88 | 45.45 | 7.82 | 91 | Emisor no disponible |
