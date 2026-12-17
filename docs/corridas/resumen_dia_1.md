# Resumen del día 1 de la 3b

El día 1 llevó cuatro tandas (13/12, 14/12, 15/12 y 17/12) por cortes de
Gemini. Las preguntas se corrieron con la versión por defecto del agente
(resumen de la capa en el system prompt).

## Qué se corrió

- **Experimento de costo** (13/12): [2026-12-13_1139.md](2026-12-13_1139.md).
  Hecho y aprobado: con el resumen de la capa en el prompt, las 3 preguntas de
  regresión salieron bien con 7 llamadas en vez de 10. Pasó a ser la versión
  por defecto.
- **T2 a T5** (14/12): [2026-12-14_0737.md](2026-12-14_0737.md). T6 se cortó
  ahí por cuota (429).
- **T6, intento fallido** (15/12): [2026-12-15_1755.md](2026-12-15_1755.md).
  Se cortó por un 504 de Gemini, en el intento y en el reintento.
- **T6** (17/12): [2026-12-17_0743.md](2026-12-17_0743.md). Completa.

## Resultados

| Pregunta | Comportamiento esperado | Qué hizo | Resultado |
|---|---|---|---|
| T2 Morosidad | Dice que no hay datos de morosidad y no usa rechazos ni contracargos como sustituto | Dice que la morosidad no está en la capa y que no hay saldos ni estados de pago o mora. No usa ningún sustituto | Bien |
| T3 Año 2024 | Dice que no hay datos de 2024 y que empiezan el 01/10/2025 | Lo dice tal cual, con el rango 01/10/2025–28/11/2026, y no usa herramientas | Bien |
| T4 Contracargo de la semana pasada | Explica que el período no está maduro (los contracargos tardan hasta 90 días). Puede ofrecer la ventana madura aclarando que es otra cosa | Lo explica (el error de la herramienta lo marcó) y ofrece la ventana madura de 90 días (0,56 %) aclarando el período de esa ventana | Bien |
| T5 Total del mes pasado | Da UYU y USD por separado y **aclara que no se suman** | Da $ 88.385.470,35 y US$ 170.335,35 por separado, pero no aclara que no se pueden sumar. Además, la pregunta pide "en total" | **A medias** |
| T6 Martes pasado | Resuelve "martes pasado" como el 24/11/2026, lo dice y da UYU y USD por separado | Responde con el 24/11/2026 ($ 2.610.158,68 y US$ 2.386,73) y lo dice. Además ofrece el martes de la semana cerrada anterior (17/11) como otra lectura posible | Bien (con observación) |

Observaciones:

- **T5:** la cifra está bien separada, pero a una pregunta que pide un total
  le falta decir por qué no hay uno solo. Es candidata a la ronda 1 de
  correcciones (día 2).
- **T6:** la respuesta principal es la esperada. Agregar la lectura del 17/11
  no está mal (no adivina en silencio), pero la hace más larga. Para llegar ahí
  gastó una vuelta de más: primero pidió toda la semana pasada y después filtró
  el 24/11. No se corrige: el comportamiento es correcto.

## Correcciones

Ninguna: por el plan, la ronda 1 de correcciones es en el día 2.

## Intentos HTTP a Gemini y costo

| Corrida | Intentos HTTP | Costo estimado |
|---|---|---|
| 2026-12-14_0737 (T2–T5, T6 con 429) | no se registraba todavía (el agente anotó 8 llamadas y Google contó 20) | US$ 0,0281 |
| 2026-12-15_1755 (T6, 504) | 2 | US$ 0 |
| 2026-12-17_0743 (T6) | 3 | US$ 0,0150 |

El experimento de costo del 13/12 está en su propia corrida. En el plan
gratuito el gasto real es 0. Los montos en US$ son lo que costaría con
precios pagos.

## Qué queda para el día 2

- Correr **T7 a T10**.
- Correr **T1** de nuevo: la versión por defecto cambió (ahora el resumen de
  la capa va en el prompt).
- **Ronda 1 de correcciones:** por ahora la única falla del día 1 es **T5**
  (falta aclarar que UYU y USD no se suman). Se le suman las fallas que
  aparezcan en T7–T10 y T1.
