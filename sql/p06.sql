-- Pregunta 6: ¿Cuánto varió en % la facturación en UYU de este mes a la fecha
-- (día 1 hasta ayer) contra los mismos días del mes anterior?
--
-- Convenciones:
--   * "Este mes a la fecha" = desde el día 1 hasta AYER inclusive (hoy está incompleto).
--   * Se compara contra la MISMA cantidad de días desde el 1 del mes anterior,
--     NO contra el mes anterior completo (eso mostraría una caída que no existe).
--   * Solo aprobadas en UYU.

WITH periodos AS (
    SELECT date_trunc('month', getvariable('hoy'))                    AS inicio_actual,
           getvariable('hoy')                                         AS fin_actual,  -- exclusive: deja afuera hoy
           date_trunc('month', getvariable('hoy')) - INTERVAL 1 MONTH AS inicio_anterior,
           -- Días transcurridos del 1 hasta ayer; se aplica la misma cantidad al mes anterior.
           date_diff('day', date_trunc('month', getvariable('hoy')), getvariable('hoy')) AS dias
),
facturacion AS (
    SELECT p.dias,
           SUM(t.monto) FILTER (WHERE t.fecha_hora >= p.inicio_actual
                                  AND t.fecha_hora <  p.fin_actual)                        AS mes_actual_a_la_fecha,
           SUM(t.monto) FILTER (WHERE t.fecha_hora >= p.inicio_anterior
                                  AND t.fecha_hora <  p.inicio_anterior + to_days(p.dias)) AS mismos_dias_mes_anterior
    FROM transacciones t
    CROSS JOIN periodos p
    WHERE t.estado = 'aprobada'
      AND t.moneda = 'UYU'
    GROUP BY p.dias
)
SELECT dias AS dias_comparados,
       mismos_dias_mes_anterior,
       mes_actual_a_la_fecha,
       ROUND(100.0 * (mes_actual_a_la_fecha - mismos_dias_mes_anterior) / mismos_dias_mes_anterior, 2) AS variacion_pct
FROM facturacion;
