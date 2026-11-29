-- Pregunta 4: Del total de transacciones aprobadas del mes pasado, ¿qué porcentaje
-- (por cantidad) fue en cuotas, y cuál es el promedio de cuotas de esas compras en cuotas?
--
-- Convenciones:
--   * Compra en cuotas = aprobada con cuotas > 1 (1 cuota es pago contado).
--   * El porcentaje es por CANTIDAD de transacciones, no por monto.
--   * El promedio de cuotas se calcula SOLO sobre las compras en cuotas;
--     incluir las de 1 cuota lo bajaría y respondería otra pregunta.
--   * Incluye todas las monedas: la pregunta no habla de montos.

WITH periodo AS (
    SELECT date_trunc('month', getvariable('hoy')) - INTERVAL 1 MONTH AS desde,
           date_trunc('month', getvariable('hoy'))                    AS hasta
),
aprobadas AS (
    SELECT t.cuotas
    FROM transacciones t
    CROSS JOIN periodo p
    WHERE t.estado = 'aprobada'
      AND t.fecha_hora >= p.desde
      AND t.fecha_hora <  p.hasta
)
SELECT COUNT(*)                                                        AS aprobadas,
       COUNT(*) FILTER (WHERE cuotas > 1)                              AS en_cuotas,
       ROUND(100.0 * COUNT(*) FILTER (WHERE cuotas > 1) / COUNT(*), 2) AS pct_en_cuotas,
       ROUND(AVG(cuotas) FILTER (WHERE cuotas > 1), 2)                 AS promedio_cuotas
FROM aprobadas;
