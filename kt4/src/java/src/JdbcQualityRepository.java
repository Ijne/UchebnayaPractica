import java.math.BigDecimal;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Types;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** SQL and row mapping only. The caller owns the connection and transaction. */
public final class JdbcQualityRepository {
    private final Connection connection;

    public JdbcQualityRepository(Connection connection) { this.connection = connection; }

    public void lockBatch(String id) throws SQLException {
        try (PreparedStatement query = connection.prepareStatement("SELECT id FROM batch WHERE id=? FOR UPDATE")) {
            query.setString(1, id);
            try (ResultSet rows = query.executeQuery()) {
                if (!rows.next()) { throw new IllegalArgumentException("Партия не найдена: " + id); }
            }
        }
    }

    public InputData load(String id) throws SQLException {
        Batch batch;
        try (PreparedStatement query = connection.prepareStatement("SELECT * FROM batch WHERE id=?")) {
            query.setString(1, id);
            try (ResultSet row = query.executeQuery()) {
                if (!row.next()) { throw new IllegalArgumentException("Партия не найдена: " + id); }
                batch = new Batch(id, row.getString("code"), row.getString("production_date"),
                    row.getString("raw_material_lot_id"), row.getString("specification_id"), row.getString("status"));
            }
        }
        List<Measurement> measurements = new ArrayList<>();
        try (PreparedStatement query = connection.prepareStatement("SELECT * FROM measurement WHERE batch_id=? ORDER BY id")) {
            query.setString(1, id);
            try (ResultSet row = query.executeQuery()) {
                while (row.next()) {
                    measurements.add(new Measurement(row.getString("id"), id, row.getString("parameter_id"),
                        row.getBigDecimal("value").doubleValue(), row.getString("operator_id"),
                        row.getObject("measured_at", OffsetDateTime.class).toString()));
                }
            }
        }
        List<SpecificationLimit> limits = new ArrayList<>();
        try (PreparedStatement query = connection.prepareStatement(
                "SELECT * FROM specification_limit WHERE specification_id=? ORDER BY id")) {
            query.setString(1, batch.getSpecificationId());
            try (ResultSet row = query.executeQuery()) {
                while (row.next()) {
                    limits.add(new SpecificationLimit(row.getString("id"), row.getString("parameter_id"),
                        row.getBigDecimal("minimum").doubleValue(), row.getBigDecimal("maximum").doubleValue()));
                }
            }
        }
        Specification specification;
        try (PreparedStatement query = connection.prepareStatement("SELECT * FROM specification WHERE id=?")) {
            query.setString(1, batch.getSpecificationId());
            try (ResultSet row = query.executeQuery()) {
                if (!row.next()) { throw new IllegalStateException("Нарушена ссылка на спецификацию"); }
                specification = new Specification(row.getString("id"), row.getString("version"),
                    row.getString("effective_from"), limits);
            }
        }
        return new InputData(Collections.emptyList(), Collections.emptyList(), Collections.emptyList(),
            batch, measurements, Collections.singletonList(specification));
    }

    public void saveResults(String batchId, List<Deviation> deviations,
                            List<SpecificationConflict> conflicts, String status) throws SQLException {
        for (String table : new String[]{"deviation", "specification_conflict"}) {
            // Only compile-time table names, never user input.
            try (PreparedStatement query = connection.prepareStatement(
                    "DELETE FROM " + table + " WHERE measurement_id IN (SELECT id FROM measurement WHERE batch_id=?)")) {
                query.setString(1, batchId);
                query.executeUpdate();
            }
        }
        try (PreparedStatement query = connection.prepareStatement(
                "INSERT INTO deviation(measurement_id,reason,severity) VALUES (?,?,?)")) {
            for (Deviation deviation : deviations) {
                query.setString(1, (String) deviation.toMap().get("measurement_id"));
                query.setString(2, deviation.getReason());
                query.setString(3, deviation.getSeverity());
                query.addBatch();
            }
            query.executeBatch();
        }
        try (PreparedStatement query = connection.prepareStatement(
                "INSERT INTO specification_conflict(measurement_id,limit_id,distance) VALUES (?,?,?)")) {
            for (SpecificationConflict conflict : conflicts) {
                query.setString(1, (String) conflict.toMap().get("measurement_id"));
                query.setString(2, conflict.getLimitId());
                if (conflict.getDistance() == null) { query.setNull(3, Types.NUMERIC); }
                else { query.setBigDecimal(3, BigDecimal.valueOf(conflict.getDistance())); }
                query.addBatch();
            }
            query.executeBatch();
        }
        try (PreparedStatement query = connection.prepareStatement(
                "UPDATE batch SET status=?,evaluated_at=CURRENT_TIMESTAMP WHERE id=?")) {
            query.setString(1, status); query.setString(2, batchId); query.executeUpdate();
        }
    }

    public Map<String, Object> protocol(String id) throws SQLException {
        InputData data = load(id);
        List<Deviation> deviations = new ArrayList<>();
        try (PreparedStatement query = connection.prepareStatement(
                "SELECT d.* FROM deviation d JOIN measurement m ON m.id=d.measurement_id WHERE m.batch_id=? ORDER BY m.id")) {
            query.setString(1, id);
            try (ResultSet row = query.executeQuery()) {
                while (row.next()) { deviations.add(new Deviation(id, row.getString("measurement_id"),
                    row.getString("reason"), row.getString("severity"))); }
            }
        }
        List<SpecificationConflict> conflicts = new ArrayList<>();
        try (PreparedStatement query = connection.prepareStatement(
                "SELECT c.* FROM specification_conflict c JOIN measurement m ON m.id=c.measurement_id WHERE m.batch_id=? ORDER BY m.id")) {
            query.setString(1, id);
            try (ResultSet row = query.executeQuery()) {
                while (row.next()) {
                    BigDecimal distance = row.getBigDecimal("distance");
                    conflicts.add(new SpecificationConflict(id, row.getString("measurement_id"),
                        data.getBatch().getSpecificationId(), row.getString("limit_id"),
                        distance == null ? null : distance.doubleValue()));
                }
            }
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("batch", data.getBatch().toMap());
        result.put("measurements", QualityControlService.maps(data.getMeasurements(), Measurement::toMap));
        result.put("deviations", QualityControlService.maps(deviations, Deviation::toMap));
        result.put("conflicts", QualityControlService.maps(conflicts, SpecificationConflict::toMap));
        result.put("status", data.getBatch().toMap().get("status"));
        return result;
    }

    public void addMeasurement(String id, String batchId, String parameter, BigDecimal value,
                               String operator, OffsetDateTime time) throws SQLException {
        try (PreparedStatement query = connection.prepareStatement("INSERT INTO measurement VALUES (?,?,?,?,?,?)")) {
            query.setString(1, id); query.setString(2, batchId); query.setString(3, parameter);
            query.setBigDecimal(4, value); query.setString(5, operator); query.setObject(6, time);
            query.executeUpdate();
        }
    }

    public void updateMeasurement(String id, String batchId, BigDecimal value) throws SQLException {
        try (PreparedStatement query = connection.prepareStatement("UPDATE measurement SET value=? WHERE id=? AND batch_id=?")) {
            query.setBigDecimal(1, value); query.setString(2, id); query.setString(3, batchId);
            if (query.executeUpdate() != 1) { throw new IllegalArgumentException("Измерение партии не найдено: " + id); }
        }
    }

    public void deleteMeasurement(String id, String batchId) throws SQLException {
        try (PreparedStatement query = connection.prepareStatement("DELETE FROM measurement WHERE id=? AND batch_id=?")) {
            query.setString(1, id); query.setString(2, batchId);
            if (query.executeUpdate() != 1) { throw new IllegalArgumentException("Измерение партии не найдено: " + id); }
        }
    }
}
