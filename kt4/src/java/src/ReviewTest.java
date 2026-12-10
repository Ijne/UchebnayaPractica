import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/** Регрессионные проверки замечаний взаимного рецензирования. */
public final class ReviewTest {
    private ReviewTest() {}

    public static void main(String[] args) {
        Batch batch = new Batch("B-1", "B", "2026-11-22", "R-1", "SP-1", "контроль");
        Measurement foreign = new Measurement("M-FOREIGN", "B-OTHER", "p", 2,
                "U-1", "2026-11-22T13:00:00+03:00");
        List<Measurement> measurements = Collections.singletonList(foreign);
        List<Specification> specifications = Collections.singletonList(new Specification(
                "SP-1", "1", "2026-11-22", Collections.singletonList(
                        new SpecificationLimit("L-1", "p", 1, 3))));
        QualityControlService service = new QualityControlService();
        rejects(() -> service.validateMeasurements(batch, measurements, specifications), "batch_id");
        rejects(() -> service.assessBatchConflicts(batch, measurements, specifications), "batch_id");
        rejects(() -> service.formBatchProtocol(batch, measurements,
                Collections.emptyList(), Collections.emptyList()), "batch_id");
        Measurement valid = new Measurement("M-1", "B-1", "moisture", 7.8,
                "U-1", "2026-11-22T13:00:00+03:00");
        List<Measurement> own = Collections.singletonList(valid);
        List<Specification> duplicate = Collections.singletonList(new Specification(
                "SP-1", "1", "2026-11-22", Arrays.asList(
                        new SpecificationLimit("L-DUP", "moisture", 0, 4),
                        new SpecificationLimit("L-1", "moisture", 5, 8))));
        rejects(() -> service.validateMeasurements(batch, own, duplicate), "parameter_id");
        rejects(() -> service.assessBatchConflicts(batch, own, duplicate), "parameter_id");
        rejects(() -> service.validateMeasurements(batch, Collections.emptyList(), duplicate),
                "parameter_id");
        List<SpecificationConflict> onlyConflicts = Collections.singletonList(
                new SpecificationConflict("B-1", "M-1", "SP-1", "L-DUP", 3.8));
        if (!"требует решения технолога".equals(service.formBatchProtocol(
                batch, own, Collections.emptyList(), onlyConflicts).getStatus())) {
            throw new AssertionError("Конфликт должен влиять на итоговый статус");
        }
        if (!"соответствует".equals(service.formBatchProtocol(batch, own,
                Collections.emptyList(), Collections.emptyList()).getStatus())) {
            throw new AssertionError("Чистый протокол должен соответствовать требованиям");
        }
        System.out.println("ReviewTest: все проверки пройдены");
    }

    private static void rejects(Runnable action, String field) {
        try {
            action.run();
        } catch (IllegalArgumentException error) {
            if (error.getMessage().contains(field)) return;
            throw new AssertionError("Нет имени поля в сообщении", error);
        }
        throw new AssertionError("Ожидалось отклонение неверного входа: " + field);
    }
}
