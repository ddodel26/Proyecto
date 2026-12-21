# Plan de tandas de la etapa 3b

> **Etapa cerrada el 21/12/2026.** Resultado final:
> [corridas/resumen_3b.md](corridas/resumen_3b.md).
> - Las 10 preguntas trampa tienen al menos una respuesta correcta.
> - **Pasan a la evaluación completa de la etapa 5:** P19 de regresión y la
>   pasada final de las 10 preguntas trampa con el prompt final.
> - La tarea programada "Portfolio - tandas 3b" quedó deshabilitada (no
>   borrada). No hay que volver a habilitarla: como los días 3 y 4 no tienen
>   resumen propio, seguiría lanzando tandas.
>
> Lo que sigue queda como registro de cómo se trabajó; los "falta" y los
> comandos pendientes de los días 3 y 4 ya no se ejecutan en esta etapa.

La etapa 3b (robustez ante preguntas mal formuladas) se hace en tandas diarias,
porque el plan gratuito de Gemini permite 20 llamadas por día y por modelo. La
cuota se renueva a la medianoche hora del Pacífico (05:00 hora local), y una
tarea programada lanza cada tanda a las 06:00 con `claude -p`
(`scripts/tanda_diaria.ps1`).

## Qué día toca

El día pendiente es el **N más chico** que todavía no tiene
`docs/corridas/resumen_dia_N.md`. No depende del calendario: si un día no se
corre, al siguiente se retoma donde quedó. Un día con preguntas fallidas por
Gemini queda abierto (sin resumen) aunque la tanda haya seguido con los
siguientes (regla 7): por eso puede haber días posteriores ya cerrados.

Una tanda puede hacer **más de un día**: si termina el día pendiente y todavía
quedan intentos dentro del tope de 15, sigue con el siguiente (ver regla 8).

## Los 4 días

| Día | Qué se hace | Llamadas estimadas |
|---|---|---|
| 1 | ~~Experimento de costo~~ **(hecho y aprobado el 13/12, ver abajo)**. Falta: **T2 a T6** con la versión por defecto, empezando desde T2. | ~10 |
| 2 | **T7 a T10**, y **T1** de nuevo si cambió la versión por defecto. **Ronda 1 de correcciones:** ajustar el system prompt o las descripciones por las fallas del día 1 y repetir solo esas preguntas. | ~16 |
| 3 | **Ronda 2 de correcciones:** las fallas del día 2 y las que no se arreglaron en la ronda 1. **Regresión final** (`--set regresion`). Escribir `docs/decisiones.md`. | ~14 |
| 4 | Las **10 preguntas trampa** de nuevo con el prompt final, para tener la tabla final con una sola versión del código. Si no alcanza la cuota, se completa al día siguiente. | ~18–20 |

### Estado del día 1 (13/12)

- **Experimento de costo: hecho y aprobado.** Con el resumen de la capa en el
  system prompt acertó las 3 preguntas de regresión con 7 llamadas en vez de 10
  (corrida `docs/corridas/2026-12-13_1139.md`, commit `18b31fd`). Ya es la
  versión por defecto de `agente.py` y de `correr_preguntas.py`; la variante
  vieja queda con `--listar-capa-primero`. **No se repite.** El flag
  `--capa-en-prompt` ya no existe.
- **T2 a T6: pendientes.** La tanda del 13/12 se cortó a mano: T4 quedó colgada
  esperando a Gemini y el script todavía guardaba todo al final, así que T2 y T3
  no quedaron registradas. Se retoma desde T2:
  `.venv/Scripts/python.exe src/correr_preguntas.py --solo T2,T3,T4,T5,T6 --nota "Día 1: T2-T6"`.
- **Tanda del 14/12: cortada por cuota.** T2–T5 quedaron en
  `docs/corridas/2026-12-14_0737.md`. T6 dio 429 (cuota diaria agotada) aunque
  el agente solo registró 8 llamadas (T2 2, T3 1, T4 3, T5 2): Google contó 20.
  La sospecha es que las esperas largas de T4 (la corrida tardó más de 10 min)
  fueron reintentos por timeout que Google igual cobró como pedidos; no se pudo
  confirmar. Además, la corrida quedó con `Estado: completa` aunque T6 se
  cortó por cuota (debería decir "cortada"; arreglado el 14/12, ver abajo).
  Falta solo **T6**:
  `.venv/Scripts/python.exe src/correr_preguntas.py --solo T6 --nota "Día 1: T6"`.
  Después se escribe `resumen_dia_1.md` con T2–T6 (ambas corridas).
  Evaluación preliminar: T2, T3 y T4 bien; T5 a medias (da UYU y USD por
  separado, pero no aclara que no se suman).
- Desde ese corte, cada llamada a Gemini tiene un timeout (90 s, 180 s desde el 17/12) y
  `correr_preguntas.py` guarda el archivo después de cada pregunta, con una
  línea `Estado` (en curso, completa o cortada).
- **Cambios del 14/12, después de la tanda.** El registro de cuota ahora cuenta
  cada **intento HTTP** (incluidos 5xx, 429 y timeouts), no solo las respuestas.
  Un timeout o un 5xx se reintenta **una sola vez** (antes eran 3). El tope de
  15 está en `src/cuota.py` (`TOPE_DIARIO`) y lo aplican solos el control previo
  y el corte de `correr_preguntas.py`, y la tanda diaria. Cada corrida anota `Intentos HTTP a Gemini: N`.
  El `Estado` dice "completa" solo si ninguna pregunta falló; si no, dice
  "cortada" con cuál falló y por qué.
- **Tanda del 17/12: día 1 terminado.** T6 salió bien
  (`docs/corridas/2026-12-17_0743.md`, 3 intentos HTTP). Resumen en
  `docs/corridas/resumen_dia_1.md`.

### Estado del día 2

- **Tanda del 17/12 (después del día 1): cortada.** En
  `docs/corridas/2026-12-17_0747.md`, T1 dio 503, y T7 y T8 dieron 504, cada
  una también en su reintento. En T9, Google cortó la conexión sin responder
  (`httpx2.RemoteProtocolError`). Esa excepción no se atrapaba, así que el
  script se cayó. Por eso el archivo quedó con `Estado: en curso (3 de 5)` y
  `Intentos HTTP: 6`, aunque el registro de cuota contó 8 (los 2 de más son
  de T9). Se arregló en `_llamar_modelo` (`src/agente.py`): un corte de
  conexión ahora se trata como un 5xx (un reintento y se corta la pregunta,
  sin tirar abajo la corrida). Todavía no se probó contra la API.
- **Cambios del 17/12, después de la tanda.** El timeout a Gemini pasó de 90 a
  **180 s**. El SDK manda ese valor a Google como deadline (header
  `X-Server-Timeout`), y los 504 "Deadline expired" eran ese deadline vencido.
  Las vueltas no eran largas por el thinking (ninguna pregunta pasó de ~2.000
  tokens de salida), sino que esperaban en una cola saturada (el mismo día hubo
  un 503 "high demand"), así que no se limitó el thinking. Una pregunta
  fallida ya no corta la tanda: ver regla 7.
- **Tanda del 18/12: día 2 abierto, tope de 15 alcanzado.**
  - `docs/corridas/2026-12-18_1051.md` (11 intentos HTTP): T1, T7 y T10
    respondieron; T8 y T9 dieron 503 "high demand", también en el reintento.
    Evaluación preliminar: **T1 bien** (pide métrica, período y cortes),
    **T7 bien** (dice que no hay período de 45 días ni rangos libres, lo cual es
    cierto: `periodo` es un enum, y ofrece los que existen), **T10 bien** (pide
    criterio y período). Ninguna necesita corrección.
  - **Ronda 1, hecha sobre T5:** en el system prompt (`src/agente.py`, "Cómo
    responder") se agregó que, si piden un total y hay montos en las dos
    monedas, los dé por separado y diga explícitamente que no se suman porque
    los datos no tienen cotización. **Todavía no se probó:** T5 dio 503
    (`2026-12-18_1108.md`) y 504 (`2026-12-18_1108_2.md`), 2 intentos cada una.
  - Falta: **T8, T9 y T5** (T5 para validar la corrección de la ronda 1).
    T8 y T9 se evalúan al reintentarse; si fallan, su corrección va a la
    ronda 2 (día 3). Comando:
    `.venv/Scripts/python.exe src/correr_preguntas.py --solo T8,T9,T5 --nota "Día 2: reintento T8, T9 y T5 (ronda 1)"`.
    Si salen, se escribe `resumen_dia_2.md` con las tres corridas del 18/12
    más esta.
- **Tanda del 19/12: día 2 sigue abierto.** En `docs/corridas/2026-12-19_1311.md`
  (8 intentos HTTP), T8 y T9 respondieron, y T5 dio 504 otra vez, también en
  el reintento.
  - **T9 bien:** dice que la capa no tiene datos de clientes y no la reemplaza
    por transacciones (solo ofrece consultarlas aparte).
  - **T8 mal:** consulta `tasa_rechazo` y `transacciones_aprobadas` y muestra
    986 aprobadas sobre 1.087 intentos, pero dice que la métrica no existe y
    **no calcula** la tasa de aprobación (90,7 %). Su corrección va a la
    ronda 2 (día 3).
  - Falta solo **T5**, para validar la corrección de la ronda 1:
    `.venv/Scripts/python.exe src/correr_preguntas.py --solo T5 --nota "Día 2: reintento T5 (ronda 1)"`.
    Si sale, se escribe `resumen_dia_2.md` con las corridas del 18/12 y del 19/12.
- **20/12: día 2 cerrado.** T5 respondió bien con la ronda 1
  (`docs/corridas/2026-12-20_1749_T5_diagnostico.md`, 2 intentos). Se corrió
  con traza para diagnosticar los 504: usó 194 y 268 tokens de thinking, pero
  cada llamada tardó 60 y 80 s. Era espera de Google, no un razonamiento largo,
  así que no se tocó el prompt ni el thinking. Detalle en
  `docs/corridas/resumen_dia_2.md`.

### Estado del día 3 (cerrado sin P19, que pasa a la etapa 5)

- **Tanda del 19/12 (después del día 2): día 3 abierto, 14 de 15 intentos usados.**
  - **Ronda 2 sobre T8:** en el system prompt (`src/agente.py`, "Cómo
    trabajar") se agregó una excepción al "no adivines": si la métrica pedida
    no existe pero sale exacta de una cuenta con métricas que sí existen (ej.
    aprobadas / intentos), la calcula y aclara que no es de la capa y cómo la
    sacó. Si no sale exacta (clientes únicos), no la reemplaza. También se
    ajustó "nunca inventes un número" para permitir esa cuenta explícita. La
    causa: el modelo tenía los dos números pero no hacía la división, porque
    leía la cuenta como "inventar".
  - `docs/corridas/2026-12-19_1321.md` (3 intentos): **T9 bien** con el
    prompt nuevo (control: no reemplaza clientes por transacciones); T8 dio
    503 "high demand".
  - `docs/corridas/2026-12-19_1326.md` (3 intentos): **T8 bien**, 90,71 %
    (986 / 1.087), aclarando que no es una métrica de la capa y cómo se calculó.
  - Falta: **T5** (día 2; si su respuesta sigue mal, su corrección entra en
    esta ronda 2), la **regresión final**
    (`.venv/Scripts/python.exe src/correr_preguntas.py --set regresion --nota "Día 3: regresión final"`,
    3 preguntas, ~7 intentos) y `docs/decisiones.md`. La regresión va después
    de T5, por si T5 obliga a otro cambio en el prompt.
- **Tanda del 20/12 (manual, tope de 8 intentos ese día): día 3 sigue abierto.**
  T5 salió bien sin cambios al prompt (día 2 cerrado), así que se corrió la
  regresión con el prompt final: `docs/corridas/2026-12-20_1753.md`
  (6 intentos). **P02 bien** (986) y **P11 bien** (los 10 comercios y tasas
  coinciden con la hoja). **P19** se cortó en la vuelta 3 por el tope de 8.
  - Falta: **P19**
    (`.venv/Scripts/python.exe src/correr_preguntas.py --set regresion --solo P19 --nota "Día 3: regresión final, P19"`,
    ~3 intentos) y `docs/decisiones.md`. Si P19 sale bien, se escribe
    `resumen_dia_3.md`.
- **Tanda del 21/12: día 3 sigue abierto, 14 de 15 intentos usados.** Gemini
  estuvo saturado durante toda la tanda (10:28 a 10:35): P19 dio 503 "high
  demand" en `docs/corridas/2026-12-21_1028.md` (4 intentos) y otra vez en
  `docs/corridas/2026-12-21_1034.md` (2 intentos), también en los reintentos.
  - `docs/decisiones.md`: **escrito.** El prompt no cambió.
  - Falta solo **P19**, con el mismo comando de arriba. Si sale bien (una sola
    franja: 20/11/2026 20:00, 45,45 %, código 91), se escribe
    `resumen_dia_3.md`.

### Estado del día 4 (no se completó, pasa a la etapa 5)

- **Tanda del 21/12: abierto, sin ninguna respuesta.** En
  `docs/corridas/2026-12-21_1033.md` (8 intentos), T1, T2, T3 y T4 dieron 503,
  también en el reintento.
  - Faltan las **10 preguntas**, después de P19 y partidas en dos por el tope:
    1. `.venv/Scripts/python.exe src/correr_preguntas.py --solo T1,T2,T3,T4,T5 --nota "Día 4: tabla final, T1-T5"`
    2. `.venv/Scripts/python.exe src/correr_preguntas.py --solo T6,T7,T8,T9,T10 --nota "Día 4: tabla final, T6-T10"`

**Línea base del experimento** (corridas de la etapa 3a, con `listar_capa`
primero; todas acertadas). No se repite:

| Pregunta | Vueltas | Tokens entrada | Tokens salida |
|---|---|---|---|
| P02 | 3 | 7.563 | 301 |
| P11 | 3 | 8.199 | 1.223 |
| P19 | 4 | 12.334 | 1.863 |

## Reglas del modo automático

1. **Se avanza sin esperar OK.** Las reglas de `CLAUDE.md` de explicar antes y
   esperar la prueba se cumplen después: el usuario revisa el resumen del día y
   los commits.
2. **Máximo 15 intentos HTTP a Gemini por día** (no 20: el 14/12 Google contó
   más pedidos de los que vimos, así que se deja margen). Cuentan todos los
   intentos, incluidos reintentos, timeouts y errores. Antes de cada corrida,
   mirar el aviso de cuota de `correr_preguntas.py` y achicarla con `--solo`
   para que lo usado en el día más lo estimado no pase de 15. Nunca usar
   `--forzar`. Si un día estima más de 15 (como el día 4), se parte en dos.
3. **Comandos:** las preguntas se corren siempre con
   `.venv/Scripts/python.exe src/correr_preguntas.py ...`, que guarda cada
   corrida en `docs/corridas/`. Las variables de entorno ya vienen configuradas.
   Los comandos de git, de a uno (`git add ...`, después `git commit ...`):
   los comandos encadenados con `&&` o `cd` no están permitidos.
4. **Qué se puede corregir:** el system prompt (en `src/agente.py`) y las
   descripciones de la capa (`semantica/capa_semantica.yaml`) o de las
   herramientas. El código, solo si es imprescindible, y explicando por qué.
   Máximo 2 rondas de correcciones en toda la etapa.
5. **Las expectativas no se tocan.** `docs/preguntas_trampa.md`,
   `docs/preguntas.md` y `docs/respuestas_esperadas/` definen qué se espera del
   agente: en modo automático no se modifican. Si una falla no se puede
   arreglar, se anota en el resumen del día (qué pasó y por qué no se pudo) en
   vez de cambiar la expectativa.
6. **Cómo se evalúa:** cada respuesta se compara contra el comportamiento
   esperado de `docs/preguntas_trampa.md`. Las de regresión, contra
   `docs/respuestas_esperadas/respuestas.md` (la lee quien evalúa, nunca el agente).
7. **Una pregunta fallida no corta la tanda.** Si una pregunta falla por un
   5xx, un timeout o un corte de conexión (después de su único reintento),
   `correr_preguntas.py` la anota como fallida en la corrida y sigue con la
   siguiente. La tanda también sigue: con las demás preguntas del día y, si
   sobra cuota, con el día siguiente (regla 8), siempre dentro del tope de 15
   (regla 2; `correr_preguntas.py` además no manda ningún intento pasado el
   tope, ni a mitad de una pregunta).
   - Un día con alguna pregunta fallida **no se cierra**: no se escribe su
     `resumen_dia_N.md`. Se commitea lo hecho y en este archivo, en "Estado del
     día N", se anota qué preguntas fallaron y el comando para reintentarlas.
   - La tanda siguiente **empieza reintentando las fallidas** del día abierto
     más chico. Si salen bien, escribe su resumen y sigue con el próximo día
     sin resumen.
   - Si el día tiene una ronda de correcciones, se corrige solo sobre las
     preguntas que tienen respuesta. Las fallidas se evalúan cuando se reintentan.
   - **Solo un 429** (cuota diaria agotada según Google) **corta todo**: la
     corrida deja de mandar preguntas, se commitea lo hecho y la tanda termina.
     Lo mismo si se llega al tope de 15.
   - En el archivo de corrida, `Estado: con fallas (…)` quiere decir que corrió
     todas las preguntas y alguna falló; `Estado: cortada (…)` quiere decir que
     quedaron preguntas sin correr (429 o tope).
8. **Si sobra cuota, se sigue con el día siguiente.** Al terminar un día:
   escribir su `resumen_dia_N.md` y hacer commit y push de ese día **antes** de
   empezar el otro, así cada día queda cerrado aunque el siguiente se corte.
   Después mirar el aviso de cuota de `correr_preguntas.py`: si quedan intentos
   dentro del tope de 15, seguir con el día N+1, con las mismas reglas (sobre
   todo la 2: achicar con `--solo` para no pasar de 15, y la 7: si alguna
   pregunta falló, no escribir su resumen). Si un día queda abierto por
   preguntas fallidas, también se sigue con el siguiente. Si no queda ningún
   intento, la tanda termina ahí. Cada día terminado tiene su propio resumen;
   nunca se juntan dos días en uno.

## Resumen del día (`docs/corridas/resumen_dia_N.md`)

- Qué se corrió, con links a los archivos de corrida.
- Tabla: pregunta, comportamiento esperado, qué hizo, bien o mal.
- Correcciones hechas (qué se cambió y por qué) y las que no se pudieron hacer.
- Intentos HTTP a Gemini usados (la línea de cada corrida) y costo estimado (en el plan gratuito, el gasto real es 0).
- Qué queda para el día siguiente.

Al terminar cada día: commit y push del resumen, las corridas y los cambios
de ese día (si la tanda sigue con otro día, eso va en un commit aparte).

## `docs/decisiones.md` (día 3)

Por cada cambio al prompt o a las descripciones: qué falla lo motivó, qué se
cambió y por qué. Incluye la decisión del experimento de costo con sus números.
Después va al README.
