-- Pregunta 5: ¿Cuánto varió en % la facturación en UYU del mes pasado contra el mes anterior?
-- Cálculo: (mes pasado - mes anterior) / mes anterior.
--
-- Convenciones:
--   * Solo transacciones aprobadas en UYU.
--   * Meses calendario completos: mes pasado = M-1, mes anterior = M-2.

WITH meses AS (
    SELECT date_trunc('month', getvariable('hoy')) - INTERVAL 2 MONTH AS inicio_anterior,
           date_trunc('month', getvariable('hoy')) - INTERVAL 1 MONTH AS inicio_pasado,
           date_trunc('month', getvariable('hoy'))                    AS fin_pasado
),
facturacion AS (
    SELECT SUM(t.monto) FILTER (WHERE t.fecha_hora >= m.inicio_anterior
                                  AND t.fecha_hora <  m.inicio_pasado) AS mes_anterior,
           SUM(t.monto) FILTER (WHERE t.fecha_hora >= m.inicio_pasado
                                  AND t.fecha_hora <  m.fin_pasado)    AS mes_pasado
    FROM transacciones t
    CROSS JOIN meses m
    WHERE t.estado = 'aprobada'
      AND t.moneda = 'UYU'
)
SELECT mes_anterior,
       mes_pasado,
       ROUND(100.0 * (mes_pasado - mes_anterior) / mes_anterior, 2) AS variacion_pct
FROM facturacion;
