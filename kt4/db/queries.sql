-- Read-only verification. Before evaluation seed batches have status 'контроль'.
SELECT id, specification_id, status, evaluated_at IS NOT NULL AS evaluated FROM batch ORDER BY id;
SELECT m.id,m.batch_id,m.parameter_id,m.value,l.minimum,l.maximum,
 CASE WHEN l.id IS NULL THEN 'норматив не задан'
      WHEN m.value BETWEEN l.minimum AND l.maximum THEN 'в допуске' ELSE 'вне допуска' END AS check_result
FROM measurement m JOIN batch b ON b.id=m.batch_id
LEFT JOIN specification_limit l ON l.specification_id=b.specification_id AND l.parameter_id=m.parameter_id
ORDER BY m.id;
SELECT m.batch_id,d.measurement_id,d.reason,d.severity,d.status
FROM deviation d JOIN measurement m ON m.id=d.measurement_id ORDER BY m.batch_id,m.id;
SELECT m.batch_id,c.measurement_id,c.limit_id,c.distance
FROM specification_conflict c JOIN measurement m ON m.id=c.measurement_id ORDER BY m.batch_id,m.id;
-- Independent SQL oracle for both algorithms: after evaluation of all seed batches returns 0.
WITH expected AS (
 SELECT m.id, l.id AS limit_id,
 CASE WHEN l.id IS NULL THEN NULL ELSE least(abs(m.value-l.minimum),abs(m.value-l.maximum)) END AS distance
 FROM measurement m JOIN batch b ON b.id=m.batch_id
 LEFT JOIN specification_limit l ON l.specification_id=b.specification_id AND l.parameter_id=m.parameter_id
 WHERE b.evaluated_at IS NOT NULL AND (l.id IS NULL OR m.value<l.minimum OR m.value>l.maximum)
), differences AS (
 (SELECT id,limit_id,distance FROM expected EXCEPT SELECT measurement_id,limit_id,distance FROM specification_conflict)
 UNION ALL
 (SELECT measurement_id,limit_id,distance FROM specification_conflict EXCEPT SELECT id,limit_id,distance FROM expected)
) SELECT count(*) AS conflict_mismatches FROM differences;
SELECT conrelid::regclass AS table_name, conname, pg_get_constraintdef(oid) AS definition
FROM pg_constraint WHERE connamespace='public'::regnamespace ORDER BY 1,2;
SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY tablename,indexname;
