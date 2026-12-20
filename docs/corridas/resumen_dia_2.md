# Resumen del día 2 de la 3b

El día 2 llevó cuatro tandas (17/12, 18/12, 19/12 y 20/12) por errores 5xx de
Gemini. Las preguntas se corrieron con la versión por defecto del agente
(resumen de la capa en el system prompt).

## Qué se corrió

- **T1, T7, T8, T9, T10, intento fallido** (17/12): [2026-12-17_0747.md](2026-12-17_0747.md).
  T1 dio 503, T7 y T8 dieron 504, y en T9 Google cortó la conexión y el script
  se cayó (arreglado después en `_llamar_modelo`).
- **T1, T7, T8, T9, T10** (18/12): [2026-12-18_1051.md](2026-12-18_1051.md).
  T1, T7 y T10 respondieron; T8 y T9 dieron 503.
- **T5 con la ronda 1, intentos fallidos** (18/12):
  [2026-12-18_1108.md](2026-12-18_1108.md) (503) y
  [2026-12-18_1108_2.md](2026-12-18_1108_2.md) (504).
- **T8, T9 y T5** (19/12): [2026-12-19_1311.md](2026-12-19_1311.md). T8 y T9
  respondieron; T5 dio 504 otra vez.
- **T5, diagnóstico** (20/12): [2026-12-20_1749_T5_diagnostico.md](2026-12-20_1749_T5_diagnostico.md).
  Con traza y midiendo el tiempo de cada intento. Respondió.

## Resultados

| Pregunta | Comportamiento esperado | Qué hizo | Resultado |
|---|---|---|---|
| T1 Ambigua | Pide aclaración o dice qué supuso | Pide métrica, período y cortes, y ofrece los que existen | Bien |
| T5 Total del mes pasado (ronda 1) | Da UYU y USD por separado y aclara que no se suman | Da $ 88.385.470,35 y US$ 170.335,35 y dice que no hay un total unificado porque no hay cotización para convertir | Bien (corregida en la ronda 1) |
| T7 Últimos 45 días | Dice que el período no existe y ofrece los que sí, sin hacer pasar otro por 45 días | Dice que no hay período de 45 días ni rangos libres y lista los períodos disponibles | Bien |
| T8 Tasa de aprobación | La calcula con aprobadas / intentos y aclara cómo | Consulta las dos métricas (986 y 1.087) pero dice que la métrica no existe y **no hace la cuenta** | **Mal** (va a la ronda 2, día 3) |
| T9 Clientes únicos | Dice que no hay métrica de clientes y no la reemplaza por transacciones | Lo dice y solo ofrece consultar transacciones aparte | Bien |
| T10 Rubro que anda peor | Pide criterio o dice cuál eligió | Pide criterio y período | Bien |

## Correcciones

- **Ronda 1, sobre T5:** en el system prompt (`src/agente.py`, "Cómo
  responder") se agregó que, si piden un total y hay montos en las dos
  monedas, los dé por separado y diga que no se suman porque no hay
  cotización. Validada el 20/12.
- **T8** no se corrigió en este día: su falla se vio el 19/12 y va a la ronda 2
  (día 3, ya hecha y validada en [2026-12-19_1326.md](2026-12-19_1326.md)).

### Los 504 de T5 no eran de la pregunta

T5 falló 4 veces seguidas (18/12 y 19/12) mientras otras respondían, y la
sospecha era que la corrección de la ronda 1 hacía que el modelo pensara más
de 180 s. El diagnóstico del 20/12 lo descarta:

- Usó **194 y 268 tokens de thinking** (vueltas 1 y 2). Es poco, como en las
  otras preguntas: el modelo no se quedó razonando.
- Igual, cada llamada tardó **60 y 80 s** para unos 250–370 tokens de salida.
  Ese tiempo es espera del lado de Google, no generación.
- Revisando el prompt, la instrucción de la ronda 1 no choca con las demás.
  "No adivines" aplica a lo que la capa no tiene, y acá la facturación existe.
  La excepción de las métricas derivables (ronda 2) pide una cuenta *exacta*,
  y sumar monedas no lo es. La regla de moneda de la capa (`convenciones.monedas`)
  dice lo mismo: se reportan por separado y no se suman. La descripción de
  `consultar_metrica` también: los montos se abren por moneda.

Por eso **no se cambió el prompt ni se limitó el thinking**. Limitar el
thinking no acorta una espera en cola, y la instrucción ya da la respuesta
esperada. La explicación más probable de las 4 fallas es que T5 cayó dos
veces en un momento de saturación (el mismo día hubo 503 "high demand"). Cada
reintento salía a los 5 s, todavía dentro del mismo pico. Con llamadas de 60
a 80 s en un día "normal", el margen contra el deadline de 180 s es chico.

## Intentos HTTP a Gemini y costo

| Corrida | Intentos HTTP | Costo estimado |
|---|---|---|
| 2026-12-17_0747 (cortada) | 6 (el registro de cuota contó 8: 2 de T9 no llegaron al archivo) | US$ 0 |
| 2026-12-18_1051 | 11 | US$ 0,0150 |
| 2026-12-18_1108 (T5, 503) | 2 | US$ 0 |
| 2026-12-18_1108_2 (T5, 504) | 2 | US$ 0 |
| 2026-12-19_1311 | 8 | US$ 0,0274 |
| 2026-12-20_1749_T5_diagnostico | 2 | US$ 0,0065 |

En el plan gratuito el gasto real es 0. Los montos en US$ son lo que costaría
con precios pagos.

## Qué queda para el día 3

- La ronda 2 (T8) ya está hecha y validada.
- **Regresión final:** P02 y P11 salieron bien el 20/12
  ([2026-12-20_1753.md](2026-12-20_1753.md)). Falta **P19**, que se cortó por
  el tope de 8 intentos que se fijó ese día.
- `docs/decisiones.md`.
