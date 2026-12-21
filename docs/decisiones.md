# Decisiones de la etapa 3b

Qué se cambió en el agente durante la etapa 3b (robustez ante preguntas mal
formuladas), qué falla lo motivó y por qué se resolvió así. Los cambios de
texto están todos en el system prompt (`src/agente.py`). Las descripciones de
la capa semántica y de las herramientas no se tocaron en esta etapa.

| # | Decisión | Qué la motivó | Commit | Validación |
|---|---|---|---|---|
| 1 | Rango de fechas con datos en el prompt | T3 (año 2024) | `c04fdcd` | [2026-12-14_0737](corridas/2026-12-14_0737.md) |
| 2 | Resumen de la capa en el prompt | Límite de llamadas por día | `18b31fd` | [2026-12-13_1139](corridas/2026-12-13_1139.md) |
| 3 | Aclarar que UYU y USD no se suman | T5 (ronda 1) | `eb50c2d` | [2026-12-20_1749](corridas/2026-12-20_1749_T5_diagnostico.md) |
| 4 | Permitir métricas derivables exactas | T8 (ronda 2) | `f543d89` | [2026-12-19_1326](corridas/2026-12-19_1326.md) |
| 5 | Timeout de 180 s, sin limitar el thinking | 504 de Gemini | `d14b50b` | [2026-12-20_1749](corridas/2026-12-20_1749_T5_diagnostico.md) |

## 1. El rango de datos va en el prompt

- **Motivo:** ante "¿Cuánto se facturó en 2024?" (T3), el modelo no tenía cómo
  saber desde cuándo hay datos. Se agregó al preparar las preguntas trampa,
  antes de la primera corrida registrada: no hay una respuesta fallida guardada.
- **Cambio:** el prompt dice desde y hasta qué fecha hay transacciones, y pide
  avisar si la pregunta queda fuera de ese rango.
- **Por qué así:** el rango se lee de la base al arrancar. Un texto fijo
  quedaría viejo si se regeneran los datos.

## 2. El resumen de la capa va en el prompt (experimento de costo)

- **Motivo:** el agente gastaba una vuelta por pregunta en llamar a
  `listar_capa`, y el plan gratuito de Gemini limita las llamadas por día (20).
- **Cambio:** el prompt incluye una línea por métrica y por período, más la
  lista de dimensiones. `listar_capa` sigue disponible para pedir más detalle.

| Pregunta | Llamadas antes | Llamadas después | Tokens entrada antes | Tokens entrada después | Tokens salida antes | Tokens salida después |
|---|---|---|---|---|---|---|
| P02 | 3 | 2 | 7.563 | 5.091 | 301 | 230 |
| P11 | 3 | 2 | 8.199 | 5.757 | 1.223 | 1.235 |
| P19 | 4 | 3 | 12.334 | 19.670 | 1.863 | 1.948 |
| **Total** | **10** | **7** | **28.096** | **30.518** | **3.387** | **3.413** |

- **Resultado:** las 3 respuestas siguieron siendo correctas, con 30 % menos
  llamadas.
- **No ahorró plata:** con precios pagos serían US$ 0,0357 contra US$ 0,0338.
  P02 y P11 bajaron, pero P19 subió: esa vez el modelo pidió todas las franjas
  de la semana en lugar de filtrar en la consulta, y ese resultado se reenvía
  en la vuelta siguiente.
- **Por qué se eligió igual:** en el plan gratuito lo escaso son las llamadas,
  no los tokens. Con facturación paga habría que volver a medirlo.
- **Límite de la prueba:** es una sola corrida por variante, y el modelo no
  siempre consulta igual.

## 3. Si piden un total en dos monedas, aclarar que no se suman

- **Falla:** en T5 ("¿Cuánto facturamos en total el mes pasado?") dio pesos y
  dólares por separado, pero no explicó por qué no había un total único.
- **Cambio:** el prompt ya decía "nunca sumes pesos con dólares". Se agregó
  que, si piden un total, lo diga explícitamente y dé el motivo: los datos no
  tienen cotización.
- **Por qué así:** la regla anterior evitaba el error, pero no obligaba a
  explicarlo, y quien pregunta por un total espera un solo número.

## 4. Calcular métricas que salen exactas de otras

- **Falla:** en T8 ("¿Cuál fue la tasa de aprobación de ayer?") consultó las
  986 aprobadas y los 1.087 intentos, pero respondió que la métrica no existe y
  no hizo la división.
- **Causa probable:** las reglas "no adivines" y "nunca inventes un número que
  no salió de una herramienta" no distinguían inventar de hacer una cuenta.
- **Cambio:** una excepción. Si la métrica sale *exacta* de otras que existen,
  la calcula y aclara cómo. Si no sale exacta, no la reemplaza.
- **Por qué así:** la condición de exactitud evita que la excepción abra la
  puerta a sustitutos. Por eso se volvió a correr T9 (clientes únicos) como
  control: siguió sin reemplazar clientes por transacciones
  ([2026-12-19_1321](corridas/2026-12-19_1321.md)).
- **Otra opción posible (no se probó):** agregar `tasa_aprobacion` a la capa.
  Resolvería esta pregunta, pero no la próxima métrica derivable.

## 5. Más tiempo de espera, sin limitar el thinking

No es un cambio al prompt, pero afectó qué se podía validar.

- **Falla:** varias preguntas daban 504 "Deadline expired".
- **Cambio:** el timeout pasó de 90 a 180 s. El SDK le manda ese valor a Google
  como plazo, así que un timeout corto provocaba parte de los 504.
- **Por qué no se limitó el thinking:** con T5 se midieron 194 y 268 tokens de
  thinking en llamadas de 60 y 80 s. La demora era espera de Google, no
  razonamiento. Subir el timeout no elimina los errores: T5 volvió a dar 504
  con 180 s, y los 503 por alta demanda siguen apareciendo.
