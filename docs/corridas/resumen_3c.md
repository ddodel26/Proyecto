# Etapa 3c: pruebas del 22/12/2026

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

## Pruebas reales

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
- No se corrigieron en esta etapa. Se anotan como pendientes.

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

## Pendiente

- La prueba de drill-down del 18/11, con cuota nueva. Resultado esperado: la
  caída no está en un rubro (todos caen entre 32 % y 88 %, ver
  `docs/respuestas_esperadas/anomalias.md`), sino en la franja de 10 a 17:59 h.
- Volver a correr el error forzado para confirmar el arreglo de `valores_existentes`.
- ~~Los dos errores de lectura de la conversación~~: corregidos en la
  herramienta el 22/12 (decisiones 11 y 12). Falta confirmarlos con Gemini
  repitiendo el turno 3 de la conversación.
- La respuesta parcial al llegar a `MAX_VUELTAS` solo se probó con el modelo
  falso: falta verla con Gemini.
