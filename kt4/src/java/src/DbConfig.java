import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.util.Properties;

/** Connection settings come only from the process environment. */
public final class DbConfig {
    private DbConfig() { }

    public static Connection open() throws SQLException {
        String url = required("QC_DB_URL");
        if (!url.startsWith("jdbc:postgresql:")) {
            throw new IllegalArgumentException("QC_DB_URL должен указывать PostgreSQL");
        }
        Properties properties = new Properties();
        properties.setProperty("user", required("QC_DB_USER"));
        properties.setProperty("password", System.getenv().getOrDefault("QC_DB_PASSWORD", ""));
        properties.setProperty("connectTimeout", "5");
        properties.setProperty("socketTimeout", "30");
        properties.setProperty("ApplicationName", "potato-quality-kt4");
        return DriverManager.getConnection(url, properties);
    }

    private static String required(String key) {
        String value = System.getenv(key);
        if (value == null || value.isBlank()) {
            throw new IllegalArgumentException("Не задана переменная " + key);
        }
        return value;
    }
}
