import java.math.BigDecimal;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.time.DateTimeException;

/** User input/output only. No SQL or algorithm implementation. */
public final class DbCli {
    private DbCli() { }

    public static void main(String[] args) {
        try {
            Object result = run(args);
            System.out.println(SimpleJson.stringify(result));
        } catch (SQLException error) {
            // Do not leak credentials, connection strings or server diagnostics.
            System.err.println("Ошибка базы данных; SQLSTATE=" + error.getSQLState());
            System.exit(1);
        } catch (IllegalArgumentException | ArithmeticException | DateTimeException error) {
            System.err.println("Ошибка входных данных: " + error.getMessage());
            System.exit(2);
        }
    }

    private static Object run(String[] args) throws SQLException {
        if (args.length < 2) { throw new IllegalArgumentException(usage()); }
        DbQualityService service = new DbQualityService();
        switch (args[0]) {
            case "validate": require(args,2); return service.validate(args[1]);
            case "conflicts": require(args,2); return service.conflicts(args[1]);
            case "evaluate": require(args,2); return service.evaluate(args[1]);
            case "protocol": require(args,2); return service.protocol(args[1]);
            case "add":
                require(args,7);
                service.add(args[1],args[2],args[3],new BigDecimal(args[4]),args[5],OffsetDateTime.parse(args[6]));
                return "измерение добавлено";
            case "update":
                require(args,4); service.update(args[1],args[2],new BigDecimal(args[3]));
                return "измерение изменено";
            case "delete": require(args,3); service.delete(args[1],args[2]); return "измерение удалено";
            default: throw new IllegalArgumentException(usage());
        }
    }

    private static void require(String[] args, int count) {
        if (args.length != count) { throw new IllegalArgumentException(usage()); }
    }

    private static String usage() {
        return "DbCli validate|conflicts|evaluate|protocol BATCH; add BATCH ID PARAM VALUE OP TIME; "
            + "update BATCH ID VALUE; delete BATCH ID";
    }
}
