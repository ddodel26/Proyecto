-- Pregunta 2: ¿Cuántas transacciones aprobadas hubo ayer?
--
-- Convenciones:
--   * "Ayer" = día calendario anterior a hoy, de 00:00:00 a 23:59:59.
--   * Se cuentan solo las aprobadas (no los intentos rechazados).

SELECT COUNT(*) AS transacciones_aprobadas
FROM transacciones
WHERE estado = 'aprobada'
  -- Se compara la FECHA (sin hora) contra ayer. Comparar fecha_hora = ayer
  -- directamente solo matchearía las transacciones de la medianoche exacta.
  AND CAST(fecha_hora AS DATE) = getvariable('hoy') - 1;
