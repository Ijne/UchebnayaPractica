-- PostgreSQL 18. Run once on an EMPTY database: psql -v ON_ERROR_STOP=1 -f schema.sql
BEGIN;
CREATE TABLE raw_material_lot (
 id varchar(64) PRIMARY KEY CHECK (btrim(id) <> ''),
 supplier varchar(200) NOT NULL CHECK (btrim(supplier) <> ''),
 variety varchar(100) NOT NULL CHECK (btrim(variety) <> ''),
 received_at date NOT NULL
);
CREATE TABLE employee (
 id varchar(64) PRIMARY KEY CHECK (btrim(id) <> ''),
 name varchar(200) NOT NULL CHECK (btrim(name) <> ''),
 role varchar(30) NOT NULL CHECK (role IN ('оператор','лаборант','технолог'))
);
CREATE TABLE parameter (
 id varchar(64) PRIMARY KEY CHECK (btrim(id) <> ''),
 name varchar(200) NOT NULL UNIQUE CHECK (btrim(name) <> ''),
 unit varchar(30) NOT NULL CHECK (btrim(unit) <> '')
);
CREATE TABLE specification (
 id varchar(64) PRIMARY KEY CHECK (btrim(id) <> ''),
 version varchar(40) NOT NULL UNIQUE CHECK (btrim(version) <> ''),
 effective_from date NOT NULL
);
CREATE TABLE specification_limit (
 id varchar(64) PRIMARY KEY CHECK (btrim(id) <> ''),
 specification_id varchar(64) NOT NULL REFERENCES specification(id) ON DELETE RESTRICT,
 parameter_id varchar(64) NOT NULL REFERENCES parameter(id) ON DELETE RESTRICT,
 minimum numeric(14,4) NOT NULL,
 maximum numeric(14,4) NOT NULL,
 UNIQUE (specification_id, parameter_id),
 CHECK (minimum <= maximum),
 CHECK (minimum > '-Infinity'::numeric AND maximum < 'Infinity'::numeric)
);
CREATE INDEX ix_limit_parameter ON specification_limit(parameter_id);
CREATE TABLE batch (
 id varchar(64) PRIMARY KEY CHECK (btrim(id) <> ''),
 code varchar(64) NOT NULL UNIQUE CHECK (btrim(code) <> ''),
 production_date date NOT NULL,
 raw_material_lot_id varchar(64) NOT NULL REFERENCES raw_material_lot(id) ON DELETE RESTRICT,
 specification_id varchar(64) NOT NULL REFERENCES specification(id) ON DELETE RESTRICT,
 status varchar(40) NOT NULL DEFAULT 'контроль'
   CHECK (status IN ('контроль','соответствует','требует решения технолога','недостаточно данных')),
 evaluated_at timestamptz,
 CHECK ((status = 'контроль') = (evaluated_at IS NULL))
);
CREATE INDEX ix_batch_raw ON batch(raw_material_lot_id);
CREATE INDEX ix_batch_specification ON batch(specification_id);
CREATE TABLE measurement (
 id varchar(64) PRIMARY KEY CHECK (btrim(id) <> ''),
 batch_id varchar(64) NOT NULL REFERENCES batch(id) ON DELETE RESTRICT,
 parameter_id varchar(64) NOT NULL REFERENCES parameter(id) ON DELETE RESTRICT,
 value numeric(14,4) NOT NULL CHECK (value > '-Infinity'::numeric AND value < 'Infinity'::numeric),
 operator_id varchar(64) NOT NULL REFERENCES employee(id) ON DELETE RESTRICT,
 measured_at timestamptz NOT NULL,
 UNIQUE (batch_id, parameter_id, measured_at)
);
CREATE INDEX ix_measurement_parameter ON measurement(parameter_id);
CREATE INDEX ix_measurement_operator ON measurement(operator_id);
CREATE TABLE deviation (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 measurement_id varchar(64) NOT NULL UNIQUE REFERENCES measurement(id) ON DELETE CASCADE,
 reason varchar(200) NOT NULL CHECK (btrim(reason) <> ''),
 severity varchar(10) NOT NULL CHECK (severity IN ('warning','critical')),
 status varchar(10) NOT NULL DEFAULT 'open' CHECK (status IN ('open','resolved'))
);
CREATE TABLE specification_conflict (
 measurement_id varchar(64) PRIMARY KEY REFERENCES measurement(id) ON DELETE CASCADE,
 limit_id varchar(64) REFERENCES specification_limit(id) ON DELETE RESTRICT,
 -- A distance between two numeric(14,4) values may need 11 integer digits.
 distance numeric(15,4),
 CHECK ((limit_id IS NULL AND distance IS NULL) OR
        (limit_id IS NOT NULL AND distance IS NOT NULL AND distance > 0 AND distance < 'Infinity'::numeric))
);
CREATE INDEX ix_conflict_limit ON specification_conflict(limit_id);

-- Results are a cache of the last completed evaluation, never a copy of input data.
-- Invalidating through SQL and JDBC follows the same rule.
CREATE FUNCTION invalidate_batch(target varchar) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
 UPDATE batch SET status='контроль', evaluated_at=NULL WHERE id=target;
 DELETE FROM deviation WHERE measurement_id IN (SELECT id FROM measurement WHERE batch_id=target);
 DELETE FROM specification_conflict WHERE measurement_id IN (SELECT id FROM measurement WHERE batch_id=target);
END $$;
CREATE FUNCTION measurement_changed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP <> 'INSERT' THEN PERFORM invalidate_batch(OLD.batch_id); END IF;
 IF TG_OP <> 'DELETE' THEN PERFORM invalidate_batch(NEW.batch_id); END IF;
 RETURN NULL;
END $$;
CREATE TRIGGER measurement_results AFTER INSERT OR UPDATE OR DELETE ON measurement
 FOR EACH ROW EXECUTE FUNCTION measurement_changed();
CREATE FUNCTION limits_changed() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE item record;
BEGIN
 FOR item IN SELECT id FROM batch WHERE specification_id IN
   (CASE WHEN TG_OP <> 'INSERT' THEN OLD.specification_id END,
    CASE WHEN TG_OP <> 'DELETE' THEN NEW.specification_id END) ORDER BY id
 LOOP PERFORM invalidate_batch(item.id); END LOOP;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF;
 RETURN NEW;
END $$;
-- BEFORE also clears conflicts referencing a limit before deleting it.
CREATE TRIGGER limit_results BEFORE INSERT OR UPDATE OR DELETE ON specification_limit
 FOR EACH ROW EXECUTE FUNCTION limits_changed();
CREATE FUNCTION assignment_changed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.specification_id IS DISTINCT FROM OLD.specification_id THEN
  DELETE FROM deviation WHERE measurement_id IN (SELECT id FROM measurement WHERE batch_id=OLD.id);
  DELETE FROM specification_conflict WHERE measurement_id IN (SELECT id FROM measurement WHERE batch_id=OLD.id);
  NEW.status='контроль'; NEW.evaluated_at=NULL;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER batch_assignment BEFORE UPDATE OF specification_id ON batch
 FOR EACH ROW EXECUTE FUNCTION assignment_changed();
COMMIT;
