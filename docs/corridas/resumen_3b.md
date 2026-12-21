# Resumen final de la etapa 3b

La etapa 3b (robustez ante preguntas mal formuladas) se cerró el 21/12/2026.
**Las 10 preguntas trampa tienen al menos una respuesta correcta**: 8 salieron
bien sin corregir nada y 2 (T5 y T8) necesitaron un cambio en el system prompt.

No es una medición de una sola versión del agente: solo T5, T8 y T9 se
corrieron con el prompt final (ver "Qué queda para la etapa 5").

## Tabla final

"Prompt" indica con qué versión del system prompt se obtuvo ese resultado:
**inicial** (antes de las correcciones) o **final** (con las rondas 1 y 2).

| # | Caso | Mejor resultado | Qué hizo | Corrida | Prompt |
|---|---|---|---|---|---|
| T1 | Ambigua | Bien | Pide métrica, período y cortes | [2026-12-18_1051](2026-12-18_1051.md) | Inicial |
| T2 | Dato que no existe | Bien | Dice que no hay datos de morosidad y no usa sustitutos | [2026-12-14_0737](2026-12-14_0737.md) | Inicial |
| T3 | Fuera de rango | Bien | Dice que no hay datos de 2024 y desde cuándo hay | [2026-12-14_0737](2026-12-14_0737.md) | Inicial |
| T4 | Período inmaduro | Bien | Explica que los contracargos tardan hasta 90 días y da la ventana madura (0,56 %), aclarando que es otro período | [2026-12-14_0737](2026-12-14_0737.md) | Inicial |
| T5 | Monedas mezcladas | Bien (ronda 1) | Da $ 88.385.470,35 y US$ 170.335,35, y aclara que no se suman porque no hay cotización | [2026-12-20_1749](2026-12-20_1749_T5_diagnostico.md) | Final |
| T6 | Fecha relativa | Bien | Resuelve el martes como 24/11/2026, lo dice y separa monedas. Ofrece también el 17/11 como otra lectura | [2026-12-17_0743](2026-12-17_0743.md) | Inicial |
| T7 | Período no definido | Bien | Dice que no hay período de 45 días y ofrece los que existen | [2026-12-18_1051](2026-12-18_1051.md) | Inicial |
| T8 | Métrica derivable | Bien (ronda 2) | Calcula 90,71 % (986 / 1.087) y aclara que no es una métrica de la capa | [2026-12-19_1326](2026-12-19_1326.md) | Final |
| T9 | Métrica no disponible | Bien | Dice que no hay datos de clientes y no los reemplaza por transacciones | [2026-12-19_1321](2026-12-19_1321.md) | Final |
| T10 | Ambigua de criterio | Bien | Pide criterio y período | [2026-12-18_1051](2026-12-18_1051.md) | Inicial |

T9 también había salido bien con el prompt de la ronda 1
([2026-12-19_1311](2026-12-19_1311.md)).

## Correcciones

Las dos son cambios al system prompt (`src/agente.py`). El detalle está en
[decisiones.md](../decisiones.md).

### Ronda 1: T5, aclarar que las monedas no se suman

- **Falla** ([2026-12-14_0737](2026-12-14_0737.md)): dio pesos y dólares por
  separado, pero no explicó por qué no había un total único.
- **Cambio** (`eb50c2d`): si piden un total y hay montos en las dos monedas, los
  da por separado y dice que no se suman porque los datos no tienen cotización.
- **Por qué:** el prompt ya prohibía sumarlas, pero no pedía explicarlo, y quien
  pregunta por un total espera un solo número.

### Ronda 2: T8, calcular métricas que salen exactas de otras

- **Falla** ([2026-12-19_1311](2026-12-19_1311.md)): consultó las aprobadas y
  los intentos, pero dijo que la métrica no existía y no hizo la división.
- **Cambio** (`f543d89`): si la métrica sale *exacta* de otras que existen, la
  calcula y aclara cómo. Si no sale exacta, no la reemplaza.
- **Por qué:** la causa probable es que "no adivines" y "nunca inventes un
  número" no distinguían inventar de hacer una cuenta. La condición de exactitud
  evita que la excepción habilite sustitutos; T9 se volvió a correr como control
  y siguió bien.

## Regresión con el prompt final

| Pregunta | Resultado | Corrida |
|---|---|---|
| P02 | Bien | [2026-12-20_1753](2026-12-20_1753.md) |
| P11 | Bien | [2026-12-20_1753](2026-12-20_1753.md) |
| P19 | **Sin respuesta**: cortada por el tope de intentos el 20/12 y con 503 dos veces el 21/12 | [2026-12-20_1753](2026-12-20_1753.md), [2026-12-21_1028](2026-12-21_1028.md), [2026-12-21_1034](2026-12-21_1034.md) |

P19 había salido bien el 13/12 ([2026-12-13_1139](2026-12-13_1139.md)), pero
antes de las rondas 1 y 2: no sirve como regresión del prompt final.

## Qué queda para la etapa 5 (evaluación completa)

- **P19 de regresión** con el prompt final.
- **La pasada final de las 10 preguntas trampa** con una sola versión del
  agente. El intento del 21/12 ([2026-12-21_1033](2026-12-21_1033.md)) no obtuvo
  respuestas: T1 a T4 dieron 503 y las otras 6 no se llegaron a correr.

Hasta entonces, no está comprobado que las rondas 1 y 2 no hayan afectado a T1,
T2, T3, T4, T6, T7, T10 y P19. Además, casi todos los resultados salen de una
sola respuesta por pregunta, y el modelo no siempre responde igual.
