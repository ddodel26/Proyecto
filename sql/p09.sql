-- Pregunta 9: ¿Cuáles son los 10 comercios con mayor facturación en UYU del mes pasado?
--
-- Convenciones:
--   * Solo aprobadas en UYU, último mes calendario cerrado.
--   * Desempate: menor comercio_id.

WITH periodo AS (
    SELECT date_trunc('month', getvariable('hoy')) - INTERVAL 1 MONTH AS desde,
           date_trunc('month', getvariable('hoy'))                    AS hasta
)
SELECT t.comercio_id,
       c.nombre,
       c.rubro,
       SUM(t.monto) AS facturacion
FROM transacciones t
JOIN comercios c USING (comercio_id)
CROSS JOIN periodo p
WHERE t.estado = 'aprobada'
  AND t.moneda = 'UYU'
  AND t.fecha_hora >= p.desde
  AND t.fecha_hora <  p.hasta
GROUP BY t.comercio_id, c.nombre, c.rubro
ORDER BY facturacion DESC, t.comercio_id
LIMIT 10;
