import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/** Run each regression independently so baseline failures remain observable. */
public final class AlgorithmEdgeTest {
    private AlgorithmEdgeTest() { }
    public static void main(String[] args) {
        String test = args[0];
        Batch batch = new Batch("B", "B", "2026-10-28", "R", "S", "контроль");
        QualityControlService service = new QualityControlService();
        Measurement measurement = new Measurement("M", "B", "p", 2, "U", "2026-10-28T10:00:00+03:00");
        List<Specification> specs = Collections.singletonList(new Specification("S", "1", "2026-01-01",
            Collections.singletonList(new SpecificationLimit("L", "p", 1, 3))));
        switch (test) {
            case "empty":
                check("недостаточно данных".equals(service.formBatchProtocol(batch, Collections.emptyList(),
                    Collections.emptyList(), Collections.emptyList()).getStatus()), "Пустая партия признана соответствующей");
                break;
            case "nan-measurement":
                rejects(() -> new Measurement("M", "B", "p", Double.NaN, "U", "2026-10-28T10:00:00+03:00")); break;
            case "nan-limit": rejects(() -> new SpecificationLimit("L", "p", Double.NaN, 3)); break;
            case "duplicate-conflicts":
                rejects(() -> service.assessBatchConflicts(batch, Arrays.asList(measurement, measurement), specs)); break;
            default: throw new IllegalArgumentException(test);
        }
        System.out.println("PASS " + test);
    }
    private static void rejects(Runnable action) {
        try { action.run(); } catch (IllegalArgumentException expected) { return; }
        throw new AssertionError("Ожидался отказ некорректным данным");
    }
    private static void check(boolean value, String message) { if (!value) { throw new AssertionError(message); } }
}
