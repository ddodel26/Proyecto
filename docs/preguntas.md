# Preguntas de negocio del agente

Base del proyecto y set de evaluación: el agente tiene que poder contestar estas
preguntas consultando los datos. **Estado: set v1 cerrado, 14 preguntas
(4 fáciles, 6 medias, 4 difíciles).**

## Criterios de dificultad

- **Fácil**: una tabla, un filtro de fecha y una agregación.
- **Media**: un join, una tasa (cociente) o la comparación de dos períodos.
- **Difícil**: hay que aplicar una definición que no es obvia (qué es "anormal",
  qué períodos son comparables), o la lógica temporal tiene una trampa.

## Convenciones (para que cada pregunta tenga una sola respuesta correcta)

- **Períodos**: "ayer" es el día calendario anterior. "Semana pasada" va de lunes a domingo.
  "Mes pasado" es el último mes calendario cerrado. "Este mes a la fecha" va desde el día 1 hasta ayer
  inclusive, porque hoy todavía está incompleto.
- **Moneda**: los montos en UYU y en USD se reportan por separado y nunca se suman sin convertir.
  Cuando una pregunta dice "en UYU", se consideran solo las transacciones en UYU.
- **Facturación**: suma de montos de transacciones **aprobadas**.
- **Tasa de rechazo**: rechazadas / total de intentos (aprobadas + rechazadas), por cantidad.
- **Compra en cuotas**: transacción aprobada con `cuotas > 1`.
- **Contracargos**:
  - Las **tasas** de contracargo se calculan por **fecha de compra** de la transacción
    original, no por fecha de recepción del contracargo. Así cada contracargo queda asignado al
    período en que se generó el riesgo. Por eso los meses más recientes muestran tasas incompletas:
    los contracargos de esas compras todavía pueden llegar.
  - Una compra está **madura** cuando tiene más de 90 días (la demora máxima de un contracargo).
    Las tasas de riesgo por comercio se miden solo sobre compras maduras.
  - Los **conteos de contracargos recibidos** ("cuántos llegaron") usan la fecha de recepción.
- **Rankings**: se ordenan de mayor a menor. Si hay empate, gana el menor `comercio_id`.

## Preguntas candidatas

Las elegidas (✅) están reescritas para que tengan una sola respuesta correcta.

| # | Tipo | Pregunta | Dificultad | Tablas y campos necesarios | ¿Queda? |
|---|------|----------|------------|----------------------------|---------|
| 1 | Métrica simple | ¿Cuánto se facturó la semana pasada, en UYU y en USD por separado? | Fácil | `transacciones`: fecha_hora, monto, moneda, estado | ✅ |
| 2 | Métrica simple | ¿Cuántas transacciones aprobadas hubo ayer? | Fácil | `transacciones`: fecha_hora, estado | ✅ |
| 3 | Métrica simple | ¿Cuál fue el ticket promedio (facturación / cantidad de transacciones aprobadas) del mes pasado, en UYU y en USD por separado? | Fácil | `transacciones`: fecha_hora, monto, moneda, estado | ✅ |
| 4 | Métrica simple | Del total de transacciones aprobadas del mes pasado, ¿qué porcentaje (por cantidad) fue en cuotas, y cuál es el promedio de cuotas de esas compras en cuotas? | Media | `transacciones`: fecha_hora, cuotas, estado | ✅ |
| 5 | Comparación | ¿Cuánto varió en % la facturación en UYU del mes pasado contra el mes anterior? Cálculo: (mes pasado − mes anterior) / mes anterior. | Media | `transacciones`: fecha_hora, monto, moneda, estado | ✅ |
| 6 | Comparación | ¿Cuánto varió en % la facturación en UYU de este mes a la fecha (día 1 hasta ayer) contra los mismos días del mes anterior? | Difícil | `transacciones`: fecha_hora, monto, moneda, estado | ✅ |
| 7 | Comparación | ¿Qué rubro tuvo el mayor aumento de facturación en UYU (diferencia en monto, no en %) del mes pasado contra el mes anterior? | Media | `transacciones`: comercio_id, fecha_hora, monto, moneda, estado · `comercios`: comercio_id, rubro | ✅ |
| 8 | Comparación | Montevideo contra interior: facturación y cantidad de transacciones del mes pasado. | Media | `transacciones`: comercio_id, monto, estado · `comercios`: departamento | ❌ |
| 9 | Ranking | ¿Cuáles son los 10 comercios con mayor facturación en UYU del mes pasado? | Fácil | `transacciones`: comercio_id, fecha_hora, monto, moneda, estado · `comercios`: nombre | ✅ |
| 10 | Ranking | ¿Cuáles son los 5 rubros con más compras en 6 cuotas o más? | Media | `transacciones`: comercio_id, cuotas, estado · `comercios`: rubro | ❌ |
| 11 | Ranking | ¿Qué 10 comercios tuvieron la mayor tasa de rechazo el mes pasado, considerando solo los que tuvieron al menos 100 intentos? | Media | `transacciones`: comercio_id, fecha_hora, estado · `comercios`: nombre | ✅ |
| 12 | Rechazos | ¿Cuál fue la tasa de rechazo de ayer, y cuáles fueron los 3 códigos de rechazo con más cantidad de rechazos? | Media | `transacciones`: fecha_hora, estado, codigo_rechazo · `codigos_rechazo`: codigo, descripcion | ✅ |
| 13 | Rechazos | ¿Cuánto monto se dejó de vender por rechazos por fondos insuficientes (código 51) el mes pasado, por rubro? | Media | `transacciones`: monto, estado, codigo_rechazo, comercio_id · `comercios`: rubro | ❌ |
| 14 | Rechazos | Del total de rechazos de la semana pasada, ¿qué porcentaje fue técnico y qué porcentaje fue atribuible al cliente? | Media | `transacciones`: codigo_rechazo · `codigos_rechazo`: codigo, categoria | ❌ |
| 15 | Rechazos | ¿Qué tarjetas tuvieron 3 o más rechazos por PIN incorrecto (código 55) en un mismo día la semana pasada? | Difícil | `transacciones`: tarjeta_id, fecha_hora, codigo_rechazo | ❌ |
| 16 | Contracargos | ¿Cuántos contracargos se recibieron el mes pasado (por fecha de recepción) y por qué monto total en UYU, abiertos por motivo? | Media | `contracargos`: fecha_recepcion, codigo_motivo, monto, transaccion_id · `motivos_contracargo`: codigo, descripcion · `transacciones`: moneda | ✅ |
| 17 | Contracargos | ¿Qué comercios tienen una tasa de contracargos mayor a 1,5%? Ventana: compras aprobadas de los 90 días que terminan 90 días antes de hoy (desde hoy − 180 días hasta hoy − 91 días, inclusive). Se excluyen las de los últimos 90 días porque todavía no recibieron todos sus contracargos. Tasa = transacciones con contracargo / transacciones aprobadas, por cantidad. Solo comercios con al menos 500 transacciones aprobadas en la ventana. | Difícil | `contracargos`: transaccion_id · `transacciones`: transaccion_id, comercio_id, fecha_hora, estado · `comercios`: nombre | ✅ |
| 18 | Algo raro | ¿Qué días de la semana pasada tuvieron una facturación en UYU más de 30% por debajo del promedio del mismo día de la semana en las 4 semanas anteriores? (Puede no haber ninguno.) | Difícil | `transacciones`: fecha_hora, monto, moneda, estado | ✅ |
| 19 | Algo raro | ¿En qué franjas de una hora de la semana pasada la tasa de rechazo fue más del doble de la tasa de rechazo de toda esa semana (solo franjas con al menos 50 intentos)? Para cada franja, ¿cuál fue el código de rechazo más frecuente? | Difícil | `transacciones`: fecha_hora, estado, codigo_rechazo · `codigos_rechazo`: codigo, descripcion | ✅ |
| 20 | Algo raro | ¿Algún comercio que vendía todas las semanas dejó de vender (o cayó más de 50%) la semana pasada? | Difícil | `transacciones`: comercio_id, fecha_hora, monto, estado · `comercios`: nombre | ❌ |

### Por qué estas y no las otras

- **Quedan las de todos los días.** Cuánto se facturó (1, 2, 3), cómo venimos contra el mes pasado (5, 6),
  quiénes venden más (9) y la salud de las autorizaciones (11, 12, 19). Son las que se miran cada
  lunes. La 4 entra porque las cuotas son centrales en tarjetas propias en Uruguay.
- **Contracargos (16, 17).** La 16 es el conteo operativo ("qué llegó") y la 17 es el monitoreo de riesgo
  por comercio, que además trae la trampa de la fecha de compra.
- **Se descartan:**
  - **8, 13, 14 y 20**: son útiles pero más de análisis puntual que del lunes. La 13 y la 14 se solapan con la 12.
  - **10**: se solapa con la 4.
  - **15**: es más de prevención de fraude que de BI, y la retomamos en la v2.

## Tablas que surgen del set v1 (borrador, todavía no se crean)

Solo los campos que usa alguna pregunta elegida.

| Tabla | Campos | Usada en |
|-------|--------|----------|
| `transacciones` | transaccion_id, fecha_hora, tarjeta_id, cliente_id, comercio_id, monto, moneda (UYU/USD), cuotas, estado (aprobada/rechazada), codigo_rechazo (nulo si fue aprobada) | todas (tarjeta_id y cliente_id: reservados para la v2) |
| `comercios` | comercio_id, nombre, rubro | 7, 9, 11, 17 |
| `codigos_rechazo` | codigo, descripcion | 12, 19 |
| `contracargos` | contracargo_id, transaccion_id, fecha_recepcion, codigo_motivo, monto | 16, 17 |
| `motivos_contracargo` | codigo, descripcion | 16 |

Respecto del primer borrador, salieron `comercios.departamento` (la 8) y
`codigos_rechazo.categoria` (la 14). `tarjeta_id` y `cliente_id` no los usa
ninguna pregunta v1, pero se generan desde ya para que el modelo de fraude de la
v2 tenga historial por tarjeta y por cliente sin tener que regenerar los datos.

## Pendiente para la v2: modelo de riesgo de fraude

Solo para tenerlo en el radar. **No se agrega a las tablas todavía.**

Regla de oro: cada variable tiene que estar disponible **en el momento de la autorización**.
Si usamos información que se conoce después, como un contracargo posterior, el modelo
"hace trampa" en el entrenamiento y falla en producción (*data leakage*).

**De la transacción**
- Hora del día y día de la semana (ya se derivan de `fecha_hora`).
- Canal: presencial, online o contactless.
- Modo de entrada: chip, banda, manual, token o billetera.
- Si la compra online pasó autenticación 3DS.
- Compra internacional o nacional, y moneda.
- Rubro / MCC del comercio (ya existe `rubro`).

**De la tarjeta y el cliente**
- `tarjeta_id` y `cliente_id`, para poder armar historial.
- Antigüedad de la tarjeta (fecha de emisión) y del cliente (fecha de alta).
- Límite de crédito y porcentaje de uso al momento de la compra.
- Cambios recientes en la cuenta: reimpresión de tarjeta, cambio de teléfono o dirección.

**Historial (variables derivadas, *velocity*)**
- Cantidad y monto de transacciones de la tarjeta en las últimas 1 h, 24 h y 7 días.
- Rechazos previos de la tarjeta en las últimas 24 h, sobre todo por PIN (lo de la pregunta 15).
- Monto de la compra contra el ticket habitual del cliente.
- Si es la primera compra del cliente en ese comercio o en ese rubro.
- Distancia o cambio de ubicación respecto de la compra anterior.

**Del comercio**
- Antigüedad del comercio adherido.
- Tasa histórica de contracargos por fraude del comercio (calculada solo con datos pasados).

**Etiqueta (lo que el modelo aprende a predecir)**
- `es_fraude`: fraude confirmado, a partir de contracargos con motivo de fraude o reclamos del cliente.
  Sin esta etiqueta no hay modelo. Hay que definir cuánto tiempo esperar para darla por
  confirmada, porque los contracargos llegan tarde.
