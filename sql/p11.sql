-- Pregunta 11: ¿Qué 10 comercios tuvieron la mayor tasa de rechazo el mes pasado,
-- considerando solo los que tuvieron al menos 100 intentos?
--
-- Convenciones:
--   * Tasa de rechazo = rechazadas / intentos (aprobadas + rechazadas), por cantidad.
--   * El mínimo de 100 intentos evita que gane un comercio con 3 intentos y 2 rechazos.
--   * Todas las monedas: es una tasa sobre cantidad, no sobre montos.
--   * Desempate: menor comercio_id.

WITH periodo AS (
    SELECT date_trunc('month', getvariable('hoy')) - INTERVAL 1 MONTH AS desde,
           date_trunc('month', getvariable('hoy'))                    AS hasta
)
SELECT t.comercio_id,
       c.nombre,
       COUNT(*)                                       AS intentos,
       COUNT(*) FILTER (WHERE t.estado = 'rechazada') AS rechazadas,
       ROUND(100.0 * COUNT(*) FILTER (WHERE t.estado = 'rechazada') / COUNT(*), 2) AS tasa_rechazo_pct
FROM transacciones t
JOIN comercios c USING (comercio_id)
CROSS JOIN periodo p
WHERE t.fecha_hora >= p.desde
  AND t.fecha_hora <  p.hasta
GROUP BY t.comercio_id, c.nombre
-- HAVING y no WHERE: el mínimo es sobre el total del comercio, después de agrupar.
HAVING COUNT(*) >= 100
-- Se ordena por la tasa sin redondear, para que el redondeo no genere empates falsos.
ORDER BY COUNT(*) FILTER (WHERE t.estado = 'rechazada') / COUNT(*) DESC, t.comercio_id
LIMIT 10;
