-- Pregunta 16: ¿Cuántos contracargos se recibieron el mes pasado (por fecha de recepción)
-- y por qué monto total en UYU, abiertos por motivo?
--
-- Convenciones:
--   * Es un conteo de lo que LLEGÓ: se filtra por fecha_recepcion, no por fecha de compra.
--   * cantidad = todos los contracargos recibidos, de cualquier moneda.
--   * monto_uyu = suma solo de los contracargos de compras en UYU (la moneda sale de
--     la transacción original). Los de USD se cuentan aparte para no perderlos de vista.
--   * Se listan todos los motivos, aunque alguno tenga 0.

WITH periodo AS (
    -- fecha_recepcion es DATE (sin hora): se castea el período a DATE.
    SELECT CAST(date_trunc('month', getvariable('hoy')) - INTERVAL 1 MONTH AS DATE) AS desde,
           CAST(date_trunc('month', getvariable('hoy')) AS DATE)                    AS hasta
),
recibidos AS (
    SELECT cb.codigo_motivo, cb.monto, t.moneda
    FROM contracargos cb
    JOIN transacciones t USING (transaccion_id)
    CROSS JOIN periodo p
    WHERE cb.fecha_recepcion >= p.desde
      AND cb.fecha_recepcion <  p.hasta
)
SELECT m.codigo,
       m.descripcion,
       COUNT(r.codigo_motivo)                                    AS cantidad,
       COALESCE(SUM(r.monto) FILTER (WHERE r.moneda = 'UYU'), 0) AS monto_uyu,
       COUNT(r.codigo_motivo) FILTER (WHERE r.moneda = 'USD')    AS cantidad_usd
FROM motivos_contracargo m
-- LEFT JOIN para que aparezcan también los motivos sin contracargos en el mes.
LEFT JOIN recibidos r ON r.codigo_motivo = m.codigo
GROUP BY m.codigo, m.descripcion
ORDER BY m.codigo;
