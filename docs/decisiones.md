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

# Decisiones de la etapa 3c

Conversación, preguntas de "por qué", errores y vacíos, límite de vueltas.
Pruebas: [corridas/resumen_3c.md](corridas/resumen_3c.md).

## 6. Conversación: el historial completo se reenvía en cada llamada

- **Cambio:** `preguntar` pasó a una clase `Sesion` que guarda el historial
  entre turnos. `python src/agente.py --chat` abre una conversación.
  `preguntar()` sigue con la misma firma para `correr_preguntas.py`.
- **Por qué así:** el modelo no recuerda nada entre llamadas. La memoria es el
  historial, que incluye las llamadas a herramientas y sus resultados. Así "¿y
  por rubro?" ve los datos anteriores sin volver a consultarlos.
- **Costo:** cada llamada reenvía toda la conversación, así que la entrada por
  llamada crece con cada turno y el total crece más rápido que lineal. En la
  prueba pasó de 3.113 a 7.978 tokens por llamada en 3 turnos. Se muestran el
  turno y el acumulado para que se vea. Opciones si hiciera falta (no se
  hicieron): recortar resultados viejos de herramientas, resumir turnos
  anteriores o limitar la cantidad de turnos.
- **Si un turno falla** (503, timeout), el historial vuelve a como estaba. Si
  no, queda una llamada a herramienta sin respuesta, o una pregunta sin
  contestar que el modelo leería como parte de la conversación.

## 7. Filtrar un día en una comparación contra semanas anteriores

- **Falla:** `desvio_facturacion_vs_4_semanas` filtrado a `fecha = 2026-11-18`
  devolvía vacío: el filtro recortaba también la serie de referencia (los 4
  miércoles anteriores).
- **Cambio:** en esa comparación, los filtros de calendario (`fecha`, `mes`,
  `dia_semana`) se aplican sobre el resultado ya comparado. Validado contra la
  hoja de la P18 en `validar_semantica.py`.
- **Contra el período anterior (`variacion_facturacion`, `aumento_facturacion`)
  se da un error:** el período anterior no contiene el día filtrado, así que no
  hay referencia posible. El error dice que se use el desvío contra 4 semanas.

## 8. Resultados vacíos: aviso y valores que existen

- **Falla:** un vacío volvía como `filas: []` sin explicación, y un total sin
  cortes sobre nada volvía como una fila con `null`.
- **Cambio:** los dos casos llevan un `aviso` (no es un 0) y, por cada filtro,
  los valores que existen en ese período, para que el modelo corrija un valor
  mal escrito. Además, `ejecutar_herramienta` atrapa cualquier excepción.

## 9. Al llegar a MAX_VUELTAS, respuesta parcial

- **Antes:** se cortaba con un mensaje fijo, y lo que había encontrado se perdía.
- **Cambio:** la última vuelta va con `function_calling_config` en modo NONE y
  un aviso para que cierre con lo que tiene. Sale marcada como parcial. Usa la
  misma llamada que antes se gastaba en pedir otra herramienta.

## 10. System prompt: "por qué", vacíos y repreguntas

- Una sección genérica para preguntas de "por qué": confirmar el hecho contra
  una referencia, abrir por una dimensión a la vez, decir cuándo un corte no
  explica la diferencia, separar volumen de rechazos, y separar hechos de
  hipótesis. No menciona el 18/11.
- Qué hacer ante un vacío o un error (reformular una vez, no repetir lo mismo),
  cómo filtrar un día puntual, y que una repregunta corta sigue a la anterior.

## 11. Las fechas exactas van en cada resultado

- **Falla:** en la conversación del 22/12, el modelo dijo "17/11 al 23/11" por
  la semana del 16/11 al 22/11. Los números estaban bien: el error fue calcular
  las fechas para el texto.
- **Cambio:** `consultar_metrica` devuelve `periodo` (desde y hasta, inclusive,
  con el día de la semana) y, en las comparaciones, `referencia` con su
  descripción y sus fechas. Las calcula DuckDB con las mismas expresiones que
  la consulta (`fechas_del_periodo` en `semantica.py`). El prompt pide copiarlas
  textuales.
- **Por qué en la herramienta y no en el prompt:** pedirle que calcule mejor
  no garantiza nada; darle el dato sí.

## 12. Comparaciones: valor_periodo y valor_referencia, con 0 si no hubo ventas

- **Falla:** en USD, Combustible vino con `facturacion = null` y
  `facturacion_referencia = 49,6`, y el modelo los puso al revés.
- **Cambio:** en las métricas derivadas, la base sale como `valor_periodo` y
  la referencia como `valor_referencia`. Si la base es una suma o un conteo, un
  nulo pasa a 0 (no hubo ventas). Si es una tasa o un promedio, queda nulo,
  porque sin datos no es 0. Las fórmulas que dividen usan `NULLIF`: DuckDB
  devuelve `inf` al dividir por 0, y una variación sin base es nula, no
  infinita. Efecto: `aumento_facturacion` de un rubro que no vendió en uno de
  los períodos ahora es el monto completo, no nulo.
- **Validación:** `validar_semantica.py` tiene una sección 3 con los dos casos
  (fechas de la semana pasada y de su referencia, y Combustible USD = 0 contra 49,60).

## 13. Dimensiones con fecha en comparaciones contra otras fechas

- **Falla:** el 28/12 Gemini abrió la caída del 18/11 por `franja_hora`, el
  corte correcto, y recibió 0 filas. `franja_hora` es "18/11 10:00": esa hora no
  existe en otro miércoles, así que ningún grupo encontraba su par.
- **Otros casos encontrados al revisar:**
  - `fecha` en `variacion_facturacion`: 14 filas y ninguna cruzaba.
  - `mes` como corte en el desvío: el peor, porque daba un número creíble y
    equivocado (-54,68 % en vez de -54,01 % el 18/11). Descartaba de la
    referencia el miércoles que caía en octubre.
- **Cambio:** en el YAML, `incluye_fecha: true` marca esas dimensiones, y cada
  comparación dice si es `contra_otras_fechas` y qué dimensiones sabe alinear.
  `semantica.py` lee eso y da un error que sugiere el `equivalente_sin_fecha`.
  Una dimensión nueva solo necesita su marca.
- **Nueva dimensión `hora_del_dia`** (0 a 23), que sí se repite entre fechas.
  `franja_hora` sigue sirviendo contra el total del período (P19).
- **`dia_semana` no lleva la marca:** "lunes" existe en las dos semanas. Antes
  filtrarlo en `variacion_facturacion` daba error; ahora funciona. Reemplaza lo
  que decía la decisión 7 sobre los filtros de calendario.
- **Prompt:** el resumen de la capa agrega una línea, armada desde la marca, con
  las dimensiones que incluyen fecha. Sin ella el modelo solo lo sabría por el
  error, que cuesta una llamada.
- **Validación:** sección 4 de `validar_semantica.py`, con valores calculados
  aparte con SQL directo.

## 14. Horas y días sin ventas aparecen con 0 en las métricas derivadas

- **Falla:** un `GROUP BY` no devuelve grupos sin filas. En un corte total de
  varias horas, esas horas desaparecían: la caída más grave era la que no se veía.
- **Cambio:** si una métrica derivada se corta por una dimensión de tiempo,
  `_con_grilla` (`semantica.py`) genera todas las horas reloj del período y
  completa las que faltan. Las sumas y conteos quedan en 0; las tasas, nulas. Vale
  para cualquier dimensión de tiempo, porque usa la expresión que tiene en el YAML.
- **La referencia también cuenta los ceros:** el promedio de 4 semanas se divide
  siempre entre 4. Antes ignoraba los días sin ventas y quedaba inflado: USD el
  18/11 a las 11 h pasó de US$ 488,57 a US$ 244,28. No cambian los totales por
  día ni la P18; sí los cortes finos (rubro u hora) con días sin ventas.
- **Un filtro sin ningún dato sigue dando vacío:** los grupos salen de los datos,
  así que un rubro mal escrito no se convierte en ceros que parecen reales.
- **Costo:** más filas (el 18/11 por hora pasa de 34 a 48) y más -100 % en grupos
  chicos, donde no vender en una hora es normal. Por eso el YAML pide mirar el
  monto y no solo el porcentaje.
- **Validación:** sección 5 de `validar_semantica.py`. Además se probó una vez,
  en una copia en memoria, un corte total de 10 a 17:59: las 8 horas salen en 0.

## 15. La misma grilla en métricas simples y ratios

- **Motivo:** el prompt pide mirar `intentos` y la tasa de rechazo para separar
  falta de compras de rechazos. Si la hora sin intentos no aparece, esa
  comprobación falla justo en un corte total.
- **Cambio:** `armar_consulta` aplica `_con_grilla` también a simples y ratios.
  Sumas y conteos en 0; tasas y promedios, nulos.
- **Los grupos se buscan sin los filtros de tiempo:** "el 18/11 por hora" da 24
  ceros aunque ese día no tenga ninguna fila. Un rubro inexistente no tiene datos
  en todo el período, así que sigue dando el aviso de vacío.
- **`valores_existentes` lista solo valores con movimiento:** se arma con una
  métrica simple, y con la grilla habría listado días sin datos.
- **Contracargos:** los días no maduros no entran en la grilla. Están excluidos
  de la métrica, no son días sin ventas.
- **Límite:** la grilla necesita un corte de tiempo. Un total sin cortes sobre un
  día sin ventas (ej. `facturacion` filtrada a esa fecha) sigue dando el aviso.
- **Validación:** cuatro casos más en la sección 5. Además se compararon una vez
  880 consultas contra la versión anterior: ninguna fila cambió y las agregadas
  están todas en 0 o nulo.

## 16. 429 por minuto: esperar y reintentar, y un ritmo mínimo entre pedidos

- **Falla:** Google usa el mismo código 429 para el límite por minuto (5 pedidos) y
  el diario (20). El agente tomaba los dos como diario: el 29/12 cortó el "por qué"
  del 18/11 en la vuelta 8 y anotó el día como agotado.
- **Distinguirlos:** se lee el `quotaId` del detalle del error (`PerMinute` o
  `PerDay`) y, si no viene, el texto. Si no dice ninguno, o dice los dos, se trata
  como diario: es mejor cortar que insistir.
- **Por minuto:** se espera lo que pide Google (60 s si no lo dice) y se reintenta,
  hasta 2 veces. El intento se cuenta como uno, igual que los otros fallidos.
- **Diario:** corta y marca el día, como antes, pero con un tipo propio
  (`CuotaDiariaAgotada`). `correr_preguntas.py` corta la tanda solo con ese.
- **Ritmo:** 13 s entre pedidos al mismo modelo. 12 es el límite justo; el segundo
  extra es margen. La hora del último pedido se guarda en el registro local y no en
  memoria, para que valga también entre dos corridas seguidas.
- **Costo:** una pregunta de 3 llamadas tarda al menos 26 s, y una de 12, casi 2
  minutos y medio.

## 17. MAX_VUELTAS pasa de 8 a 12

- **Motivo:** la última vuelta es solo para cerrar, así que con 8 quedaban 7
  consultas. El "por qué" del 18/11 las usó todas sin llegar a comparar las horas.
- **Costo:** es un techo, las preguntas simples siguen usando 2 o 3. Pero un "por
  qué" que llegue a 12 se lleva casi todo el tope propio de 15 intentos por día.

## 18. `dia_semana` en español

- **Falla:** los valores salían de `dayname()`, en inglés. El modelo filtró
  "miércoles", como dice la pregunta, y recibió un vacío.
- **Cambio:** en el YAML, una lista en español indexada con `isodow`. Vale para
  cortes y filtros, porque los dos usan esa expresión.
- **No cambia:** `sql/p18.sql` y la hoja de respuestas siguen con "Wednesday". Son
  la referencia independiente de la capa, y la validación no compara esa columna.

## 19. Cierre de la 3c con el "por qué" del 18/11 demostrado en partes

- **Situación:** de seis corridas, ninguna llegó a la respuesta final. La mejor (29/12)
  hizo 7 consultas, llegó a la franja de 10 a 17 y se cortó por el límite por minuto.
  Las tres del 30/12 se cortaron por 503/504 de Google.
- **Decisión:** cerrar la etapa y pasar la prueba completa a la evaluación de la etapa
  5, junto con `MAX_VUELTAS` en 12 y los días en español con Gemini real.
- **Por qué:** lo que falta depende de la disponibilidad del plan gratuito, no de un
  cambio en el agente. Los límites propios que cortaron la corrida del 29/12 ya están
  corregidos (decisiones 16 y 17).
- **Qué no se puede afirmar:** que el agente explica la caída. Encontró la franja, pero
  no la comparó con otros miércoles ni escribió una conclusión.
- **Resumen de la etapa** (qué se construyó, bugs y pendientes):
  [corridas/resumen_3c.md](corridas/resumen_3c.md).

# Decisiones de la etapa 4

Servidor MCP: `listar_capa` y `consultar_metrica` para cualquier cliente compatible
(`src/servidor_mcp.py`). El cliente pone el modelo y el bucle; el servidor solo
contesta pedidos, sin API key ni cuota.

## 20. API de bajo nivel del SDK, para no duplicar los esquemas

- **Decisión:** `Server` y no `MCPServer` (la de decoradores), del SDK oficial `mcp` 2.4.1.
- **Por qué:** la de decoradores arma el esquema desde la firma de Python, y habría que
  reescribir los parámetros. Con `Server` pasa tal cual el que arma
  `declarar_herramientas()` desde el YAML: una métrica nueva aparece en los dos lados.
- **Reutilizado de `agente.py`:** `ejecutar_herramienta`, `declarar_herramientas`,
  `resumen_capa_compacto` y `armar_system_prompt`. El único cambio ahí es `abrir_base()`,
  que sale de `Sesion`: la solo lectura y el "hoy" se definen una vez.
- **Costo:** `Server` no valida los argumentos contra el esquema. Los valores mal elegidos
  ya dan un error claro, pero si falta un parámetro obligatorio el mensaje es pobre
  (`'metrica'`). Pasa lo mismo en el agente.

## 21. Qué recibe el cliente además de las herramientas

- **`instructions`** (al conectarse): cuatro reglas cortas, la fecha de referencia, el
  rango de datos y el resumen de la capa. Las reglas son las que evitan respuestas
  equivocadas: no sumar UYU con USD, no inventar números, copiar las fechas del
  resultado y avisar si la pregunta es ambigua.
- **Recurso `capa://resumen`:** fecha, rango y resumen, para leerlos cuando haga falta.
- **Prompt `analista_medios_de_pago`:** el system prompt completo, el mismo texto que usa
  el agente. MCP no tiene rol "system" en los prompts, así que entra como mensaje del usuario.
- **La fecha se repite en la descripción de `consultar_metrica`:** cada cliente decide si
  le pasa las `instructions` al modelo. Sin la fecha, "ayer" sería el día real.
- **Duplicación aceptada:** las reglas cortas (`REGLAS_CLAVE`) resumen las del system
  prompt. Si cambia una de esas cuatro, hay que cambiarla en los dos lugares.

## 22. Errores, stdout y concurrencia

- **Errores:** un error de la herramienta vuelve como resultado con `is_error`, no como
  falla del protocolo, para que el modelo lo lea y corrija.
- **stdout es el canal del protocolo:** el servidor no imprime nada, y por eso llama a las
  herramientas sin traza.
- **Una consulta por vez:** DuckDB bloquea el bucle mientras consulta. Alcanza para un
  cliente local y evita usar la conexión desde dos hilos.
- **Validación:** `src/probar_mcp.py` levanta el servidor por stdio, con el protocolo
  actual y el anterior, y compara cada resultado con el de la llamada directa. También
  comprueba que la conexión rechace una escritura.
- **Sin probar todavía:** un modelo real usando el servidor. Llega con Claude Desktop.
