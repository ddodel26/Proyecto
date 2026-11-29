-- Pregunta 7: ¿Qué rubro tuvo el mayor aumento de facturación en UYU (diferencia en
-- monto, no en %) del mes pasado contra el mes anterior?
--
-- Convenciones:
--   * Aumento = facturación mes pasado - facturación mes anterior, en pesos.
--     Se usa el monto y no el %, para que un rubro chico no gane por tener base baja.
--   * Solo aprobadas en UYU. El rubro sale de la tabla comercios.
--   * La respuesta es la PRIMERA fila; las otras dos se muestran para ver el margen.

WITH meses AS (
    SELECT date_trunc('month', getvariable('hoy')) - INTERVAL 2 MONTH AS inicio_anterior,
           date_trunc('month', getvariable('hoy')) - INTERVAL 1 MONTH AS inicio_pasado,
           date_trunc('month', getvariable('hoy'))                    AS fin_pasado
),
por_rubro AS (
    SELECT c.rubro,
           SUM(t.monto) FILTER (WHERE t.fecha_hora >= m.inicio_anterior
                                  AND t.fecha_hora <  m.inicio_pasado) AS mes_anterior,
           SUM(t.monto) FILTER (WHERE t.fecha_hora >= m.inicio_pasado
                                  AND t.fecha_hora <  m.fin_pasado)    AS mes_pasado
    FROM transacciones t
    JOIN comercios c USING (comercio_id)
    CROSS JOIN meses m
    WHERE t.estado = 'aprobada'
      AND t.moneda = 'UYU'
    GROUP BY c.rubro
)
SELECT rubro,
       mes_anterior,
       mes_pasado,
       mes_pasado - mes_anterior AS aumento
FROM por_rubro
ORDER BY aumento DESC, rubro
LIMIT 3;
