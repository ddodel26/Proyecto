-- Pregunta 12: ¿Cuál fue la tasa de rechazo de ayer, y cuáles fueron los 3 códigos
-- de rechazo con más cantidad de rechazos?
--
-- Convenciones:
--   * Tasa de rechazo = rechazadas / total de intentos del día, por cantidad.
--   * Los códigos se ordenan por cantidad de rechazos; desempate por código.
--   * La tasa del día se repite en cada fila para responder todo en una sola consulta.

WITH ayer AS (
    SELECT *
    FROM transacciones
    WHERE CAST(fecha_hora AS DATE) = getvariable('hoy') - 1
),
tasa AS (
    SELECT COUNT(*)                                     AS intentos,
           COUNT(*) FILTER (WHERE estado = 'rechazada') AS rechazadas,
           ROUND(100.0 * COUNT(*) FILTER (WHERE estado = 'rechazada') / COUNT(*), 2) AS tasa_rechazo_pct
    FROM ayer
)
SELECT tasa.intentos,
       tasa.rechazadas,
       tasa.tasa_rechazo_pct,
       a.codigo_rechazo,
       r.descripcion,
       COUNT(*) AS cantidad
FROM ayer a
JOIN codigos_rechazo r ON r.codigo = a.codigo_rechazo  -- solo las rechazadas tienen código
CROSS JOIN tasa
GROUP BY ALL
ORDER BY cantidad DESC, a.codigo_rechazo
LIMIT 3;
