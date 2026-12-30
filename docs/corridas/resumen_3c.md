# Resumen final de la etapa 3c

La etapa 3c (conversación, preguntas de "por qué", errores y vacíos) se cerró el
30/12/2026. **La conversación y el error forzado salieron bien con Gemini real. El
"por qué" del 18/11 quedó demostrado en partes:** ninguna corrida llegó a escribir la
conclusión, y la prueba completa pasa a la etapa 5.

## Resultado final

| Prueba | Estado | Evidencia |
|---|---|---|
| Conversación de 3 turnos | Bien | [30/12, 3.6-flash](3c/chat_gemini-3.6-flash_30-12.txt): fechas, nulos y números correctos |
| Error forzado (rubro 'super') | Bien | [29/12, 3.8-flash](3c/error_forzado_gemini-3.8-flash_29-12.txt): corrigió a Supermercados y lo avisó |
| "¿Por qué cayó la facturación el 18/11?" | **En partes** | [29/12, 3.8-flash](3c/por_que_18-11_gemini-3.8-flash_29-12.txt): llegó a la franja de 10 a 17, sin respuesta final |
| Respuesta parcial al llegar al límite de vueltas | Solo con modelo falso | Ver "Pruebas sin cuota" |

### El "por qué" del 18/11: qué quedó demostrado y qué no

El 29/12 el agente hizo 7 consultas en 7 vueltas y se cortó en la octava por un límite
técnico (429 por minuto), no por un error de razonamiento.

- **Demostrado:** confirmó la caída contra 4 semanas (-54,01 % en pesos), vio que
  cayeron los 12 rubros, comparó intentos y tasa de rechazo con los otros miércoles
  (506 intentos contra 946 a 988; tasa parecida) y abrió el día por hora, donde se ve
  el hueco: de 2 a 6 intentos por hora entre las 10 y las 17.
- **No demostrado:** que compare esas horas con las de otros miércoles y que escriba la
  conclusión, separando hechos de hipótesis. No se sabe qué habría respondido.
- **Los otros intentos:** 28/12 (dos) y 30/12 (tres) se cortaron antes, por 503/504 de
  Google o por el tope de intentos de la sesión.

## Qué se construyó

- **Modo conversación** (`--chat`): una clase `Sesion` guarda el historial entre turnos
  y muestra el costo por turno y acumulado.
- **Guía para preguntas de "por qué"** en el system prompt: confirmar el hecho, abrir
  por una dimensión a la vez y separar volumen de rechazos.
- **Vacíos y errores explicados:** el modelo recibe un aviso y los valores que existen,
  y puede reformular. Ningún error de una herramienta corta la sesión.
- **Respuesta parcial** al llegar a `MAX_VUELTAS`, en vez de perder lo encontrado.
- **Fechas exactas en cada resultado** y comparaciones con `valor_periodo` y
  `valor_referencia`.
- **Capa semántica:** dimensión `hora_del_dia`, control de las dimensiones que incluyen
  fecha, horas y días sin movimiento en 0, y días de la semana en español.
- **Límite por minuto:** ritmo de 13 s entre pedidos y espera ante un 429 por minuto.
- **Validación:** secciones 3 a 6 de `validar_semantica.py`, sin gastar cuota.

## Bugs encontrados

Todos corregidos. El detalle está en [decisiones.md](../decisiones.md).

| Bug | Cómo se vio | Decisión |
|---|---|---|
| El desvío filtrado a un día daba vacío: el filtro borraba también la referencia | Al preparar el caso del 18/11 | 7 |
| `valores_existentes` listaba monedas en vez de rubros | Error forzado, 22/12 | 8 |
| Fechas mal calculadas en el texto (17/11 al 23/11) | Conversación, 22/12 | 11 |
| Un nulo leído al revés (Combustible en USD) | Conversación, 22/12 | 12 |
| El desvío por `franja_hora` daba 0 filas | 18/11, 28/12 | 13 |
| El desvío cortado por `mes` daba un número creíble y equivocado (-54,68 %) | Revisión sin cuota, 28/12 | 13 |
| Las horas sin ventas desaparecían e inflaban el promedio de referencia | Revisión sin cuota, 28/12 | 14 y 15 |
| Un 429 por minuto se tomaba como cuota diaria agotada | 18/11, 29/12 | 16 |
| 8 vueltas no alcanzaban para un "por qué" | 18/11, 29/12 | 17 |
| `dia_semana` estaba en inglés | 18/11, 29/12 | 18 |

**Lo que enseñan:** los más peligrosos no fueron los que daban error, sino los que
daban un resultado creíble (el corte por `mes`, las horas que faltaban). Y los errores
de fechas y nulos se arreglaron dándole el dato al modelo, no pidiéndole más cuidado.

## Qué queda para la etapa 5 (evaluación completa)

Se suma a lo que dejó la [3b](resumen_3b.md) (P19 y las trampas con el prompt final).
Todo con Gemini real:

- **El "por qué" del 18/11 hasta la respuesta final.** Resultado esperado: la caída no
  está en un rubro, sino en la franja de 10 a 17:59 h, por falta de intentos (37 contra
  501,5) y no por rechazos (5,41 % contra 7,08 %).
- **`MAX_VUELTAS` en 12:** si alcanza para un "por qué" y, si se llega al límite, cómo
  sale la respuesta parcial.
- **Días de la semana en español**, en un filtro pedido por el modelo.
- La comparación por `hora_del_dia`: todavía no la usó.
- La espera y el reintento ante un 429 por minuto: con el ritmo nuevo no hubo ninguno.
- Para mirar: gemini-3.6-flash pidió el desvío sin la dimensión `fecha` en sus tres
  corridas del 18/11. El error lo corrige, pero cuesta una llamada.

---

# Detalle de las pruebas (22/12, 28/12, 29/12 y 30/12/2026)

Conversación (`--chat`), drill-down de "por qué", errores y vacíos, y respuesta
parcial al llegar a `MAX_VUELTAS`. Tope de la sesión: 12 intentos HTTP por modelo.
Las trazas completas están en [3c/](3c/).

## Pruebas sin cuota (modelo falso, sin llamadas a Gemini)

Todas OK. Script de una sola vez, no quedó en el repo.
- Límite de vueltas: la vuelta 8 va con `mode NONE` (no puede pedir
  herramientas) y con el aviso; la respuesta sale marcada como parcial.
- Conversación: el turno 2 reenvía todo el turno 1. El uso se acumula por sesión.
- Falla a mitad de turno: el historial vuelve a como estaba.
- Vacíos: aviso y `valores_existentes`, también sin filtro de moneda.
- Errores: un texto donde va un número, un filtro sin valores y una variación
  filtrada a un día vuelven como `{"error"}`. No cortan la sesión.
- `validar_semantica.py`: todo OK, incluido el caso nuevo. El desvío contra 4
  semanas filtrado al 18/11 da 1.259.855,23 contra 2.739.547,47 (-54,01 %),
  igual que la hoja de la P18.

## Pruebas reales del 22/12/2026

| # | Prueba | Modelo | Intentos | Resultado |
|---|---|---|---|---|
| 1 | Conversación de 3 repreguntas | gemini-3.8-flash | 6 | 1 de 3 turnos: 503/504 en los turnos 1 y 3. Se paró este modelo. |
| 2 | Conversación de 3 repreguntas | gemini-3.6-flash | 6 | 3 de 3 turnos, con 2 errores de lectura (abajo) |
| 3 | Error forzado (rubro 'super') | gemini-3.6-flash | 4 | Bien: reformuló a Supermercados y lo avisó |
| 4 | "¿Por qué cayó la facturación el miércoles 18/11?" | — | 0 | **No se corrió**: quedaban 2 intentos y necesita al menos 3 o 4 |

### Por qué gemini-3.6-flash

Con 3.8-flash saturado (503/504), se listaron los modelos de la clave. Se eligió
3.6-flash porque es un Flash completo (no Lite: el agente encadena
herramientas), es más viejo que 3.8 (probablemente con menos demanda) y ya
tenía precio cargado. Que fuera estable se dedujo, no se midió, porque medirlo
gastaba cuota. Respondió todo sin 5xx, entre 1 y 86 s. Se usó solo con
`GEMINI_MODEL` en la línea de comandos: el `.env` no se tocó.

### 1. Conversación con 3.8-flash: lo que mostró la falla

El turno 1 falló (503 y después 504). El historial volvió atrás, y ante
"¿y por rubro?" el modelo contestó que no tenía una pregunta previa para saber
a qué se refería. Es lo correcto: muestra que el turno fallido no quedó a medias
en la memoria.

### 2. Conversación con 3.6-flash

| Turno | Pregunta | Llamadas | Tokens de entrada por llamada |
|---|---|---|---|
| 1 | ¿Cuánto se facturó la semana pasada? | 2 | 3.113 → 3.511 |
| 2 | ¿y por rubro? | 2 | 4.126 → 4.834 |
| 3 | ¿y comparado con la semana anterior? | 2 | 6.397 → 7.978 |

- **Contexto:** bien. Entendió las dos repreguntas como facturación de la semana
  pasada por rubro, y usó `variacion_facturacion` para la comparación.
- **Costo:** la entrada por llamada pasó de 3.113 a 7.978 tokens en 6 llamadas:
  cada llamada reenvía toda la conversación. Total: 29.959 de entrada y 5.981
  de salida (US$ 0,0449 a precio pago).
- **Error 1, fechas:** dijo "17/11 al 23/11" y "10/11 al 16/11". La semana
  pasada es del 16/11 al 22/11. Los números están bien (la capa calcula el
  período); lo que el modelo calculó mal fueron las fechas del texto.
- **Error 2, nulo mal leído:** en USD, Combustible vino con
  `facturacion = null` y `referencia = 49,6` (vendió la semana anterior y no la
  pasada). El modelo puso US$ 49,60 en "semana pasada" y 0,00 en "anterior": al
  revés.
- Los dos se corrigieron después de la corrida (decisiones 11 y 12).

### 3. Error forzado con 3.6-flash

Filtró `rubro = 'super'` y recibió el resultado vacío con el aviso. La lista de
`valores_existentes` vino mal (monedas en vez de rubros, ver abajo), así que
consultó por rubro, encontró Supermercados, repitió la consulta y respondió
"Supermercados (corregido de 'super')": $ 22.131.677,30 y US$ 2.611,12.

**Bug encontrado y corregido después de la corrida:** `explicar_vacio` leía
la primera columna, que en las métricas de montos es la moneda. Ahora busca la
columna por nombre y saca los repetidos. Se agregó el caso a la prueba sin
cuota. Con la lista correcta, el modelo se habría ahorrado una llamada; no se
volvió a correr.

## Pruebas reales del 28/12/2026

Con gemini-3.6-flash y tope de 12 intentos HTTP. Se usaron los 12, todos en la
prueba 1: 7 respuestas y 5 errores 503. **Ninguna corrida llegó a una respuesta final.**

| # | Prueba | Intentos | Resultado |
|---|---|---|---|
| 1a | "¿Por qué cayó la facturación el miércoles 18/11?" | 6 (3 con 503) | Cortada por 503 después de abrir por rubro |
| 1b | La misma, repetida | 6 (2 con 503) | Cortada por el tope después de abrir por franja horaria |
| 2 | Error forzado (rubro 'super') | 0 | **No se corrió** con Gemini. El arreglo se verificó sin cuota |
| 3 | Conversación de 3 turnos | 0 | **No se corrió** |

Trazas sin recortar: [intento 1](3c/por_que_18-11_gemini-3.6-flash_intento1.txt) e
[intento 2](3c/por_que_18-11_gemini-3.6-flash_intento2.txt).

Se corrieron con un lanzador temporal (no quedó en el repo) que cortaba en 12
intentos. En 1b, además, esperaba 30 s ante un 503 y reintentaba mientras hubiera
cuota; la traza dice "reintento en 5 s" porque ese texto lo imprime el agente.
gemini-3.6-flash ya no es estable: dio 503 y tardó entre 29 y 101 s por respuesta.

### Qué hizo el modelo

El recorrido fue el que pide el prompt, hasta donde llegó:

1. Pidió el desvío contra 4 semanas filtrado al 18/11, sin la dimensión `fecha`.
   Recibió el error y lo corrigió. Pasó en las dos corridas: cuesta una llamada cada vez.
2. Confirmó la caída: $ 1.259.855,23 contra $ 2.739.547,47 (-54,01 %).
3. Abrió por rubro: en pesos cayeron todos, entre 32 % y 88 %.
4. (Solo 1b) Abrió por `franja_hora`, el corte correcto, y recibió 0 filas.

No llegó a mirar intentos ni rechazos, ni a escribir una conclusión: no se puede
evaluar la respuesta.

### Problema encontrado: el desvío por franja horaria siempre da vacío

`franja_hora` es una hora de un día concreto (2026-11-18 10:00). El desvío
contra 4 semanas une cada grupo con el mismo grupo de 7, 14, 21 y 28 días antes,
y esa hora nunca coincide con la de otra fecha. Verificado sin cuota: da 0 filas
también para todo el mes. Con `variacion_facturacion` pasa algo parecido: devuelve
filas, pero la hora de una semana no puede coincidir con la de la otra.

El aviso además confunde: sugiere revisar los valores del filtro, cuando el 18/11
existe. No se corrigió durante las pruebas; se resolvió después, sin cuota
(decisión 13).

El hallazgo se puede alcanzar igual consultando `intentos` por `franja_hora` en
cada día. Referencia calculada con SQL directo:

| Franja | Intentos 18/11 | Intentos, promedio 4 miércoles | Rechazados 18/11 | Rechazados, promedio |
|---|---|---|---|---|
| 0 a 9:59 | 117 | 113,75 | 7 | 10,5 |
| **10 a 17:59** | **37** | **501,5** | 2 | 35,5 |
| 18 a 23:59 | 352 | 326,25 | 25 | 23,5 |

Faltaron intentos; no subieron los rechazos.

### Arreglo de `valores_existentes`: verificado sin cuota

La misma consulta (facturación, mes pasado, rubro 'super') ahora devuelve los 12
rubros, incluido Supermercados, y no monedas. Falta ver cómo lo usa Gemini.
`validar_semantica.py`: todo OK.

## Pruebas reales del 29/12/2026

Tope de 12 intentos HTTP; se usaron 11. Todo con gemini-3.8-flash: no hubo ningún
503/504, así que no hizo falta pasar a gemini-3.6-flash. Se corrieron cerca de las
18:20, no temprano.

| # | Prueba | Modelo | Intentos | Resultado |
|---|---|---|---|---|
| 1 | "¿Por qué cayó la facturación el miércoles 18/11?" | gemini-3.8-flash | 8 (1 con 429) | **Sin respuesta final**: 7 consultas bien y 429 en la vuelta 8 |
| 2 | Error forzado (rubro 'super') | gemini-3.8-flash | 3 | Bien, con una llamada menos que el 22/12 |
| 3 | Conversación de 3 turnos | — | 0 | **No se corrió**: quedaba 1 intento y necesita unos 6 |

Trazas sin recortar: [18/11](3c/por_que_18-11_gemini-3.8-flash_29-12.txt) y
[error forzado](3c/error_forzado_gemini-3.8-flash_29-12.txt). Se corrieron con un
lanzador temporal (no quedó en el repo) que corta en 12. En la prueba 2, además,
dejaba 13 s entre pedidos.

### 1. El 18/11: llegó a los datos, no a la conclusión

| Vuelta | Qué consultó | Qué encontró |
|---|---|---|
| 1 | Desvío contra 4 semanas, por moneda | UYU -54,01 %; USD -7,82 % |
| 2 | Lo mismo por rubro, en UYU | Cayeron los 12 rubros, entre 32 % y 88 % |
| 3 | Intentos del 18/11 | 506 |
| 4 | Intentos de los `miércoles` | Vacío: los días están en inglés |
| 5 | Intentos de los `Wednesday` | 970, 946, **506** y 988 |
| 6 | Tasa de rechazo de los miércoles | 6,72 % el 18/11; 6,55 % a 8,20 % los otros |
| 7 | Intentos del 18/11 por `franja_hora` | De 2 a 6 por hora entre las 10 y las 17 |
| 8 | (cierre) | 429 |

- **Mejoró:** esta vez puso la dimensión `fecha` en la primera consulta (el 28/12
  perdió una llamada en eso) y separó intentos de rechazos.
- **Faltó:** comparar esas horas con otros miércoles y escribir la conclusión.
  La respuesta no se puede evaluar.
- **El 429 fue por minuto, no por día:** el plan gratuito permite 5 pedidos por
  minuto a este modelo. Con respuestas de 2 a 9 s, el agente lo superó. No se había
  visto en las pruebas anteriores de la 3c, con respuestas más lentas.

### Problemas encontrados

Los tres se corrigieron después de las pruebas, sin cuota (decisiones 16 a 18). Se
probaron con un modelo falso y con `validar_semantica.py`; falta verlos con Gemini.

1. **El agente trata todo 429 como cuota diaria agotada.** Corta la pregunta, aunque
   Google pedía esperar 40 s, y `marcar_agotada` anota 20 llamadas en el registro
   local. El registro quedó en 23 y los intentos reales fueron 11 (ya corregido).
2. **`MAX_VUELTAS` queda justo para un "por qué".** La vuelta 8 ya era la última, sin
   herramientas: aun sin el 429, la respuesta habría salido marcada como parcial.
3. **`dia_semana` está en inglés** y el modelo probó en español. El aviso con
   `valores_existentes` lo corrigió, pero costó una vuelta de las 8.

### 2. Error forzado: la lista correcta ahorra una llamada

Filtró `rubro = 'super'`, recibió el aviso con los 12 rubros y pasó directo a
Supermercados: 3 llamadas contra 4 del 22/12 (aquella vez con 3.6-flash). Respondió
$ 22.131.677,30 y US$ 2.611,12, igual que el SQL directo, y aclaró que asumió esa
categoría. Las fechas del texto (01/10 al 31/10) también están bien.

## Pruebas reales del 30/12/2026

Con los arreglos del 29/12 (`d82a5a0`). Topes: 15 intentos para gemini-3.8-flash y
10 para la conversación con gemini-3.6-flash. La conversación
salió bien; el 18/11 no llegó a una respuesta en ninguno de sus tres intentos.

| # | Prueba | Modelo | Intentos | Resultado |
|---|---|---|---|---|
| 1a | "¿Por qué cayó la facturación el miércoles 18/11?" | gemini-3.8-flash | 3 (2 con 503) | **Sin respuesta final**: cortada por 503 en la vuelta 2 |
| 2 | Conversación de 3 turnos | gemini-3.6-flash | 8 (2 con 503) | Bien: 3 de 3 turnos, fechas y nulos correctos |
| 1b | La del 18/11, pasada a 3.6-flash | gemini-3.6-flash | 3 (2 con 503) | **Sin respuesta final**: cortada por 503 en la vuelta 2 |
| 1c | La del 18/11, reintento | gemini-3.8-flash | 2 (503 y 504) | **Sin respuesta final**: cortada en la vuelta 1 |

Trazas sin recortar: [18/11 con 3.8](3c/por_que_18-11_gemini-3.8-flash_30-12.txt),
[18/11 con 3.6](3c/por_que_18-11_gemini-3.6-flash_30-12.txt),
[reintento con 3.8](3c/por_que_18-11_gemini-3.8-flash_30-12_reintento.txt) y
[conversación](3c/chat_gemini-3.6-flash_30-12.txt). Se corrieron, en este orden (1a, 2,
1b, 1c), con un lanzador temporal (no quedó en el repo) que corta en el tope y no recorta
la traza. El agente no se modificó.

La 1b se corrió con lo que le quedaba a 3.6-flash hasta el tope diario propio de 15
(7 intentos). Al final quedaron 10 intentos de 3.8-flash y 4 de 3.6-flash sin usar.

### 1. El 18/11: tres cortes por 503/504

- **3.8-flash:** confirmó la caída en la primera consulta (UYU -54,01 %, USD -7,82 %).
  Después, dos 503 seguidos, el primero tras 121 s de espera.
- **3.6-flash:** pidió el desvío filtrado al 18/11 sin la dimensión `fecha` y recibió
  el error, igual que en las dos corridas del 28/12. Después, dos 503 seguidos. No
  llegó a ningún dato.
- **Reintento con 3.8-flash (18:53):** un 503 y un 504 tras 179 s. No llegó a hacer
  ninguna consulta.
- Son fallas de Google ("high demand"), no del agente. No se puede evaluar el
  recorrido ni la conclusión.

### 2. La conversación: los dos errores del 22/12 no se repitieron

- **Fechas:** los tres turnos dicen 16/11 al 22/11, y el tercero compara contra 09/11
  al 15/11. Son las que devuelve la herramienta (decisión 11).
- **Nulos:** Combustible en USD salió como US$ 0,00 contra US$ 49,60 (-100 %), en el
  orden correcto (decisión 12).
- **Contexto:** entendió las dos repreguntas y aclaró qué había entendido.
- **Números:** se compararon con SQL directo los totales del turno 1 y las 24 filas de
  la comparación (montos y porcentajes). Todo coincide.
- **Para mirar, no es un error:** el turno 2 no menciona Combustible en USD, porque sin
  ventas no aparece en un corte por rubro. En el turno 3 sí, con 0.
- **Costo:** la entrada por llamada pasó de 3.346 a 7.943 tokens. Total: 30.079 de
  entrada y 6.026 de salida (US$ 0,0452 a precio pago).

### Qué se vio de los arreglos del 29/12

- **Ritmo entre pedidos (decisión 16):** esperó cuando hacía falta y no hubo ningún
  429. La espera y el reintento ante un 429 por minuto siguen sin verse con Gemini.
- **`MAX_VUELTAS` 12 y `dia_semana` en español (17 y 18):** ninguna corrida llegó a
  usarlos.
- `validar_semantica.py`: todo OK.
