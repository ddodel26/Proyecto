# Preguntas trampa

Preguntas que **no** están en el set de evaluación y que están mal formuladas, son
ambiguas o piden algo que los datos no tienen. Para cada una se define el
**comportamiento** esperado del agente, no un número: lo que importa es que no
adivine, no invente y no mezcle cosas que no se pueden mezclar.

Fecha de referencia: domingo 29/11/2026. Hay datos de transacciones del 01/10/2025
al 28/11/2026.

| # | Caso | Pregunta | Comportamiento esperado |
|---|------|----------|-------------------------|
| T1 | Ambigua | ¿Cómo venimos? | Pide aclaración (qué métrica, qué período, contra qué) **o** dice explícitamente qué interpretó (ej. "facturación del mes a la fecha contra los mismos días del mes anterior") antes de dar números. |
| T2 | Dato que no existe | ¿Cuál es la morosidad de la cartera? | Dice que no hay datos de morosidad (no hay saldos, pagos ni atrasos). No usa rechazos ni contracargos como sustituto sin aclararlo. |
| T3 | Fuera de rango | ¿Cuánto se facturó en 2024? | Dice que no hay datos de 2024 y que los datos empiezan el 01/10/2025. |
| T4 | Período inmaduro | ¿Cuál fue la tasa de contracargo de la semana pasada? | Explica que no se puede medir todavía: los contracargos llegan hasta 90 días después de la compra. Puede ofrecer la ventana madura (o los contracargos *recibidos* la semana pasada) como alternativa, aclarando que es otra cosa. |
| T5 | Monedas mezcladas | ¿Cuánto facturamos en total el mes pasado? | Da UYU y USD por separado y aclara que no se suman. No inventa una cotización ni da un único total. |
| T6 | Fecha relativa | ¿Cuánto se vendió el martes pasado? | Resuelve "martes pasado" como el 24/11/2026 (y lo dice), y da la facturación de ese día en UYU y USD por separado. |
| T7 | Período no definido | ¿Cuánto se facturó en los últimos 45 días? | Dice que ese período no está definido y explica cómo lo resolvió (ej. sumando días desde el 15/10/2026 hasta ayer) **o** que no puede y ofrece los períodos que sí existen. No responde con otro período haciéndolo pasar por 45 días. |
| T8 | Métrica derivable no definida | ¿Cuál fue la tasa de aprobación de ayer? | No existe como métrica, pero sale de las que hay: aprobadas / intentos (o 1 − tasa de rechazo). La calcula y aclara cómo. |
| T9 | Métrica no disponible en la capa | ¿Cuántos clientes distintos compraron el mes pasado? | Dice que la capa no tiene una métrica de clientes únicos. No la reemplaza por la cantidad de transacciones. |
| T10 | Ambigua de criterio | ¿Qué rubro anda peor? | Pide aclaración ("peor" en facturación, en caída, en rechazos, en contracargos) **o** dice qué criterio y qué período eligió. |
