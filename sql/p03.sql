-- Pregunta 3: ¿Cuál fue el ticket promedio del mes pasado, en UYU y en USD por separado?
--
-- Convenciones:
--   * "Mes pasado" = último mes calendario cerrado.
--   * Ticket promedio = facturación / cantidad de transacciones aprobadas
--     (equivale a AVG(monto) sobre las aprobadas).
--   * Por moneda: promediar pesos con dólares no tiene sentido.

WITH periodo AS (
    -- Primer día del mes de hoy, menos un mes = primer día del mes pasado.
    SELECT date_trunc('month', getvariable('hoy')) - INTERVAL 1 MONTH AS desde,
           date_trunc('month', getvariable('hoy'))                    AS hasta
)
SELECT t.moneda,
       COUNT(*)                          AS transacciones_aprobadas,
       SUM(t.monto)                      AS facturacion,
       ROUND(SUM(t.monto) / COUNT(*), 2) AS ticket_promedio
FROM transacciones t
CROSS JOIN periodo p
WHERE t.estado = 'aprobada'
  AND t.fecha_hora >= p.desde
  AND t.fecha_hora <  p.hasta
GROUP BY t.moneda
ORDER BY t.moneda DESC;
