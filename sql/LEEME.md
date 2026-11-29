# Consultas de las respuestas esperadas

Cada `pNN.sql` responde la pregunta NN de `docs/preguntas.md`, aplicando sus convenciones.

Todas usan la variable `hoy` (fecha de referencia) en lugar de la fecha real, para que
el resultado no cambie según el día en que se corren. Para ejecutarlas a mano en DuckDB:

```sql
SET VARIABLE hoy = DATE '2026-11-29';
.read sql/p01.sql
```

`src/respuestas_esperadas.py` las corre todas y guarda los resultados en
`docs/respuestas_esperadas/respuestas.md`.
