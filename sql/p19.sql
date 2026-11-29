-- Pregunta 19: ¿En qué franjas de una hora de la semana pasada la tasa de rechazo fue
-- más del doble de la tasa de rechazo de toda esa semana (solo franjas con al menos
-- 50 intentos)? Para cada franja, ¿cuál fue el código de rechazo más frecuente?
--
-- Convenciones:
--   * Franja = hora reloj de un día concreto (ej. viernes 20:00 a 20:59), no "todas las 20 h".
--   * La tasa de referencia es la de TODA la semana (incluida la propia franja).
--   * Tasa por cantidad; mínimo 50 intentos para no marcar franjas con 3 intentos.
--   * Código más frecuente: desempate por código.

WITH semana AS (
    SELECT *
    FROM transacciones
    WHERE fecha_hora >= date_trunc('week', getvariable('hoy')) - INTERVAL 7 DAY
      AND fecha_hora <  date_trunc('week', getvariable('hoy'))
),
tasa_semana AS (
    SELECT COUNT(*) FILTER (WHERE estado = 'rechazada') / COUNT(*) AS tasa
    FROM semana
),
franjas AS (
    SELECT date_trunc('hour', fecha_hora)                          AS franja,
           COUNT(*)                                                AS intentos,
           COUNT(*) FILTER (WHERE estado = 'rechazada') / COUNT(*) AS tasa
    FROM semana
    GROUP BY 1
),
codigos AS (
    -- Ranking de códigos dentro de cada franja; orden = 1 es el más frecuente.
    SELECT date_trunc('hour', fecha_hora) AS franja,
           codigo_rechazo,
           ROW_NUMBER() OVER (PARTITION BY date_trunc('hour', fecha_hora)
                              ORDER BY COUNT(*) DESC, codigo_rechazo) AS orden
    FROM semana
    WHERE estado = 'rechazada'
    GROUP BY 1, 2
)
SELECT f.franja,
       f.intentos,
       ROUND(100.0 * f.tasa, 2) AS tasa_rechazo_pct,
       ROUND(100.0 * s.tasa, 2) AS tasa_semana_pct,
       c.codigo_rechazo         AS codigo_mas_frecuente,
       r.descripcion
FROM franjas f
CROSS JOIN tasa_semana s
JOIN codigos c         ON c.franja = f.franja AND c.orden = 1
JOIN codigos_rechazo r ON r.codigo = c.codigo_rechazo
WHERE f.intentos >= 50
  AND f.tasa > 2 * s.tasa
ORDER BY f.franja;
