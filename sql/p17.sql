-- Pregunta 17: ¿Qué comercios tienen una tasa de contracargos mayor a 1,5%?
-- Ventana: compras aprobadas desde hoy - 180 días hasta hoy - 91 días (inclusive).
--
-- Convenciones:
--   * Por FECHA DE COMPRA: cada contracargo cuenta en el período de la compra original.
--   * Se excluyen las compras de los últimos 90 días: la demora máxima de un contracargo
--     es 90 días, así que esas compras todavía pueden recibir contracargos y su tasa
--     daría artificialmente baja.
--   * Tasa = transacciones con contracargo / transacciones aprobadas, por cantidad.
--   * Mínimo 500 compras aprobadas en la ventana, para que la tasa no sea ruido.

WITH ventana AS (
    SELECT getvariable('hoy') - 180 AS desde,  -- inclusive
           getvariable('hoy') - 90  AS hasta   -- exclusive: el último día incluido es hoy - 91
),
compras AS (
    SELECT t.transaccion_id, t.comercio_id
    FROM transacciones t
    CROSS JOIN ventana v
    WHERE t.estado = 'aprobada'
      AND t.fecha_hora >= v.desde
      AND t.fecha_hora <  v.hasta
)
SELECT co.comercio_id,
       c.nombre,
       c.rubro,
       COUNT(*)                 AS aprobadas,
       COUNT(cb.contracargo_id) AS con_contracargo,
       ROUND(100.0 * COUNT(cb.contracargo_id) / COUNT(*), 2) AS tasa_pct
FROM compras co
JOIN comercios c USING (comercio_id)
-- LEFT JOIN: las compras SIN contracargo tienen que quedar en el denominador.
-- Con un JOIN común solo quedarían las que tienen contracargo y la tasa daría 100%.
LEFT JOIN contracargos cb USING (transaccion_id)
GROUP BY co.comercio_id, c.nombre, c.rubro
HAVING COUNT(*) >= 500
   AND COUNT(cb.contracargo_id) / COUNT(*) > 0.015
ORDER BY COUNT(cb.contracargo_id) / COUNT(*) DESC, co.comercio_id;
