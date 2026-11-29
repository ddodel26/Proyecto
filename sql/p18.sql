-- Pregunta 18: ¿Qué días de la semana pasada tuvieron una facturación en UYU más de 30%
-- por debajo del promedio del mismo día de la semana en las 4 semanas anteriores?
--
-- Convenciones:
--   * Semana pasada = lunes a domingo anterior.
--   * Base de comparación: el mismo día de la semana 7, 14, 21 y 28 días antes
--     (comparar un miércoles contra un sábado no sería justo).
--   * Solo aprobadas en UYU. Puede no haber ningún día (resultado vacío).

WITH diario AS (
    SELECT CAST(fecha_hora AS DATE) AS dia,
           SUM(monto)               AS facturacion
    FROM transacciones
    WHERE estado = 'aprobada'
      AND moneda = 'UYU'
    GROUP BY 1
),
semana AS (
    SELECT CAST(date_trunc('week', getvariable('hoy')) - INTERVAL 7 DAY AS DATE) AS lunes
),
comparacion AS (
    SELECT s.dia,
           dayname(s.dia)     AS dia_semana,
           s.facturacion,
           AVG(p.facturacion) AS promedio_4_semanas
    FROM diario s
    CROSS JOIN semana w
    JOIN diario p ON date_diff('day', p.dia, s.dia) IN (7, 14, 21, 28)
    -- Acá BETWEEN es seguro porque 'dia' es DATE, sin hora.
    WHERE s.dia BETWEEN w.lunes AND w.lunes + 6
    GROUP BY s.dia, s.facturacion
)
SELECT dia,
       dia_semana,
       facturacion,
       ROUND(promedio_4_semanas, 2)                             AS promedio_4_semanas,
       ROUND(100.0 * (facturacion / promedio_4_semanas - 1), 2) AS variacion_pct
FROM comparacion
WHERE facturacion < 0.70 * promedio_4_semanas
ORDER BY dia;
