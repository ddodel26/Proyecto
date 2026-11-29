-- Pregunta 1: ¿Cuánto se facturó la semana pasada, en UYU y en USD por separado?
--
-- Convenciones:
--   * "Semana pasada" = lunes a domingo anterior a la semana de hoy.
--   * Facturación = suma de montos de transacciones APROBADAS.
--   * UYU y USD se reportan por separado (nunca se suman).

WITH periodo AS (
    -- date_trunc('week', ...) devuelve el lunes de la semana de hoy.
    -- La semana pasada es [ese lunes - 7 días, ese lunes): intervalo semiabierto,
    -- así el domingo entra completo hasta las 23:59:59.
    SELECT date_trunc('week', getvariable('hoy')) - INTERVAL 7 DAY AS desde,
           date_trunc('week', getvariable('hoy'))                  AS hasta
)
SELECT t.moneda,
       SUM(t.monto) AS facturacion
FROM transacciones t
CROSS JOIN periodo p
WHERE t.estado = 'aprobada'
  AND t.fecha_hora >= p.desde
  AND t.fecha_hora <  p.hasta
GROUP BY t.moneda
ORDER BY t.moneda DESC;  -- UYU primero
