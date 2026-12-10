import java.math.BigDecimal;
import java.math.RoundingMode;
import java.sql.Connection;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Map;

/** One connection/transaction per operation. Business algorithms remain in QualityControlService. */
public final class DbQualityService {
    @FunctionalInterface
    private interface Work<T> { T run(JdbcQualityRepository repository) throws SQLException; }

    private <T> T transaction(String batchId, Work<T> work) throws SQLException {
        try (Connection connection = DbConfig.open()) {
            connection.setAutoCommit(false);
            connection.setTransactionIsolation(Connection.TRANSACTION_REPEATABLE_READ);
            try {
                JdbcQualityRepository repository = new JdbcQualityRepository(connection);
                repository.lockBatch(batchId);
                T result = work.run(repository);
                connection.commit();
                return result;
            } catch (SQLException | RuntimeException error) {
                try { connection.rollback(); } catch (SQLException rollbackError) { error.addSuppressed(rollbackError); }
                throw error;
            }
        }
    }

    public Map<String, Object> evaluate(String batchId) throws SQLException {
        return transaction(batchId, repository -> {
            InputData data = repository.load(batchId);
            QualityControlService algorithms = new QualityControlService();
            List<Deviation> deviations = algorithms.validateMeasurements(
                data.getBatch(), data.getMeasurements(), data.getSpecifications());
            List<SpecificationConflict> conflicts = algorithms.assessBatchConflicts(
                data.getBatch(), data.getMeasurements(), data.getSpecifications());
            BatchProtocol protocol = algorithms.formBatchProtocol(data.getBatch(), data.getMeasurements(), deviations, conflicts);
            repository.saveResults(batchId, deviations, conflicts, protocol.getStatus());
            return repository.protocol(batchId);
        });
    }

    public Map<String, Object> protocol(String batchId) throws SQLException {
        return transaction(batchId, repository -> repository.protocol(batchId));
    }

    public List<Map<String, Object>> validate(String batchId) throws SQLException {
        return transaction(batchId, repository -> {
            InputData data = repository.load(batchId);
            return QualityControlService.maps(new QualityControlService().validateMeasurements(
                data.getBatch(), data.getMeasurements(), data.getSpecifications()), Deviation::toMap);
        });
    }

    public List<Map<String, Object>> conflicts(String batchId) throws SQLException {
        return transaction(batchId, repository -> {
            InputData data = repository.load(batchId);
            return QualityControlService.maps(new QualityControlService().assessBatchConflicts(
                data.getBatch(), data.getMeasurements(), data.getSpecifications()), SpecificationConflict::toMap);
        });
    }

    public void add(String batchId, String id, String parameter, BigDecimal value, String operator,
                    OffsetDateTime time) throws SQLException {
        BigDecimal exact = exactValue(value);
        transaction(batchId, repository -> { repository.addMeasurement(id,batchId,parameter,exact,operator,time); return null; });
    }

    public void update(String batchId, String id, BigDecimal value) throws SQLException {
        BigDecimal exact = exactValue(value);
        transaction(batchId, repository -> { repository.updateMeasurement(id,batchId,exact); return null; });
    }

    public void delete(String batchId, String id) throws SQLException {
        transaction(batchId, repository -> { repository.deleteMeasurement(id,batchId); return null; });
    }

    private BigDecimal exactValue(BigDecimal value) {
        BigDecimal exact = value.setScale(4, RoundingMode.UNNECESSARY);
        if (exact.precision() > 14) { throw new IllegalArgumentException("Значение не помещается в numeric(14,4)"); }
        return exact;
    }
}
