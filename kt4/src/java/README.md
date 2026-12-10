# КТ4. Контроль технологических параметров партий сухого картофельного пюре

Чудаев Иван Сергеевич, ИКБО-10-24. Руководитель: Синицын Анатолий Васильевич.

## Среда

Проверено: Windows, Microsoft OpenJDK 11.0.30, PostgreSQL 18.0, pgJDBC 42.7.15, Python 3.12. Сборка — javac --release 11, без Maven/Gradle. Python 3.9+ нужен только для тестов; используется стандартная библиотека. Команды — PowerShell. run.ps1 выбирает java рядом с javac, поскольку первой в PATH может быть Java 8.

Единственная зависимость приложения — JDBC JAR. build.ps1 скачивает его с официального сайта и проверяет SHA-256 9776fca62dfc84f312d5c1aff9791f6f3cf56d518a8eca4a3a8dca7a95ef8881. JAR, out и .git не входят в сдаваемый архив. Для первой сборки нужен Интернет; для автономной сборки заранее положите этот JAR в src/java/lib/.

## Новая учебная база

Откройте PowerShell в КОРНЕ распакованного архива (там db, models, src, tests, vcs). schema.sql и seed.sql предназначены для новой пустой БД, не выполняют DROP и не являются миграциями. Укажите свои пути; ниже — пути машины проверки:

```powershell
$env:JAVA_HOME = 'C:\Program Files\.jdks\ms-11.0.30'
$env:PG_BIN = 'C:\Program Files\PostgreSQL\18\bin'
$env:PATH = "$env:PG_BIN;$env:PATH"
& "$env:JAVA_HOME\bin\java.exe" -version
psql --version
```

На работающем локальном PostgreSQL создайте отдельную роль один раз. psql спросит пароль администратора. Команда \password запросит новый пароль без сохранения в файлах:

```powershell
psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -v ON_ERROR_STOP=1 -c 'CREATE ROLE qc_user LOGIN CREATEDB;'
psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -c '\password qc_user'
```

CREATEDB требуется для автоматических тестов, создающих временную БД. Для обычной работы приложения оно не нужно; используйте отдельную тестовую роль.

```powershell
$env:QC_DB_URL = 'jdbc:postgresql://127.0.0.1:5432/quality_kt4'
$env:QC_DB_USER = 'qc_user'
$secret = Read-Host 'Пароль qc_user' -AsSecureString
$env:QC_DB_PASSWORD = [Net.NetworkCredential]::new('', $secret).Password
$env:PGPASSWORD = $env:QC_DB_PASSWORD
createdb -h 127.0.0.1 -p 5432 -U qc_user quality_kt4
if ($LASTEXITCODE -ne 0) { throw 'База не создана; не продолжайте на существующей БД' }
psql -h 127.0.0.1 -p 5432 -U qc_user -d quality_kt4 -X -v ON_ERROR_STOP=1 -f db/schema.sql
if ($LASTEXITCODE -ne 0) { throw 'Ошибка схемы' }
psql -h 127.0.0.1 -p 5432 -U qc_user -d quality_kt4 -X -v ON_ERROR_STOP=1 -f db/seed.sql
if ($LASTEXITCODE -ne 0) { throw 'Ошибка данных' }
& ./src/java/build.ps1 -Clean
```

В ходе задания использовался отдельный временный кластер на 127.0.0.1:55434, роль kt4_owner. Это параметры прогона, не обязательная настройка для проверяющего. QC_DB_* — единственный источник конфигурации, реальные пароли не включены в проект. При ошибках CLI выводит SQLSTATE, не печатает URL/пароль.

## Операции

```powershell
& ./src/java/run.ps1 validate B-2026-001
& ./src/java/run.ps1 conflicts B-2026-001
& ./src/java/run.ps1 evaluate B-2026-001
# Новый процесс JVM читает сохранённые результаты:
& ./src/java/run.ps1 protocol B-2026-001
& ./src/java/run.ps1 evaluate B-GOOD
& ./src/java/run.ps1 evaluate B-EMPTY
& ./src/java/run.ps1 evaluate B-MISSING
& ./src/java/run.ps1 evaluate B-OLD
psql -h 127.0.0.1 -p 5432 -U qc_user -d quality_kt4 -X -v ON_ERROR_STOP=1 -f db/queries.sql
```

B-2026-001: M-1=7.8 входит в [5;8]; M-2=91 не входит в [70;85]. validate возвращает одно warning-отклонение M-2; conflicts — один конфликт L-2, distance=6; evaluate записывает эти результаты и статус «требует решения технолога». B-GOOD: точно 5 и 85 — «соответствует». Пустая B-EMPTY — «недостаточно данных». B-MISSING — critical для density без норматива, limit_id/distance NULL. B-OLD использует назначенную SP-2025.4 и выявляет 7.8 > 7. Демонстрационные пределы учебные, не промышленный регламент.

validate и conflicts — независимые операции чтения. evaluate атомарно выполняет оба алгоритма и сохраняет отклонения, конфликты, статус и время проверки. protocol читает последнюю сохранённую оценку; до оценки либо после изменения входа статус «контроль». JDBC выводит время в UTC; это тот же момент, что +03:00 в JSON КТ3.

Регистрация, исправление и удаление измерений:

```powershell
& ./src/java/run.ps1 add B-2026-001 M-NEW moisture 6 U-1 '2026-10-28T11:00:00+03:00'
& ./src/java/run.ps1 update B-2026-001 M-NEW 8.0001
& ./src/java/run.ps1 evaluate B-2026-001
& ./src/java/run.ps1 delete B-2026-001 M-NEW
& ./src/java/run.ps1 evaluate B-2026-001
```

Код возврата: 0 — успех, 1 — SQLSTATE, 2 — неверный ввод. Десятичный разделитель — точка; максимум 10 цифр до точки и 4 после. Лишняя точность отклоняется без скрытого округления. PostgreSQL numeric(14,4) сохраняет десятичные значения, прежние алгоритмы Java используют double. Сравнения на 4 знаках проверены; промышленная численная метрология потребует BigDecimal в доменной модели.

## Архитектура

DbCli — ввод/вывод. DbQualityService — операции и транзакции. QualityControlService — прежние алгоритмы. JdbcQualityRepository — подготовленные запросы и отображение строк в классы КТ3. Конкатенируются только константные имена двух таблиц результатов в DELETE; пользовательский ввод всегда передаётся параметрами. DbConfig — окружение. Классы, интерфейс ValidationRule, его две реализации и наследники QualityIssue сохранены. Файловый App оставлен для сравнения с Python, основной запуск КТ4 — DbCli.

Одна операция использует одно соединение с autoCommit=false, REPEATABLE_READ и блокировкой партии FOR UPDATE. Частичная запись отклонений/конфликтов откатывается. При 40001/40P01 вызывающий повторяет всю операцию; автоматического повтора нет. SQL-триггеры сбрасывают статус/результаты при изменении измерения, нормативов или назначенной спецификации. Измерения нельзя случайно удалить вместе с партией: RESTRICT; результаты при удалении измерения — CASCADE. Остальные связи и индексы описаны в отчёте и models/README.md.

validateMeasurements: Map нормативов и проход измерений O(n+m), память O(n+m) вместе с результатами. assessBatchConflicts сохраняет вложенный перебор O(n*m+n+m), обычно O(n*m); память O(n+m). n — измерения партии, m — нормативы назначенной спецификации. Для пустых наборов остаётся линейная проверка входа; при JSON со списком s спецификаций дополнительно O(s) для выбора версии. Загрузка JDBC, SQL и блокировки в оценку не входят.

## Все проверки

Java-тесты: src/java/src/*Test.java; общий прогон: tests/run_tests.py. Копии тестов не нужны.

```powershell
& ./src/java/build.ps1 -Clean
python -X utf8 tests/run_tests.py
if ($LASTEXITCODE -ne 0) { throw 'Тесты не пройдены' }
```

Скрипт использует QC_DB_URL для адреса сервера, QC_DB_USER и QC_DB_PASSWORD. Имя основной БД из URL не очищается. Создаётся собственная kt4_test_<uuid>, в ней выполняются schema.sql и seed.sql; перед каждым сценарием исходное состояние восстанавливается. Каждый вызов CLI — отдельная JVM. Результаты проверяются SQL; затем созданная база удаляется. Нужен CREATEDB. Чистая компиляция выполняется в новом временном каталоге с -Xlint:all -Werror.

Фактические результаты: tests/test_cases.md, tests/results.json, tests/sql_results.txt. Повторный запуск перезапишет эти три файла результатами нового прогона. Для ручной проверки оставленной тестовой базы:

```powershell
$env:QC_KEEP_TEST_DB = '1'
python -X utf8 tests/run_tests.py
# Имя базы напечатано в TOTAL. Подставьте его вместо kt4_test_ИМЯ_ИЗ_TOTAL:
psql -h 127.0.0.1 -p 5432 -U qc_user -d kt4_test_ИМЯ_ИЗ_TOTAL -X -f db/queries.sql
Remove-Item Env:QC_KEEP_TEST_DB
# При необходимости удалите только это выведенное тестовое имя командой dropdb.
```

Сценарий искусственной ошибки создаёт функцию/триггер только внутри собственной тестовой базы. Проверяется откат строк и времени оценки; значения identity могут иметь пропуски после rollback — это нормальная семантика последовательностей PostgreSQL. SQL передаётся в UTF-8 stdin, что устраняет зависимость кириллицы от кодовой страницы Windows.

После работы:

```powershell
Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
Remove-Item Env:QC_DB_PASSWORD -ErrorAction SilentlyContinue
```

## Прежние этапы и ограничения

BPMN, алгоритмы, логическая ER и UML сохранены под прежними именами в models/. Актуальная процедурная версия — src/python/main.py. Изменения и регрессии описаны в tests/defects.md. Старые разделы накопительного отчёта сохранены с локальными уточнениями. История прежних этапов не переписывалась; новые коммиты имеют реальные текущие даты. Исторические неоднозначности дат прежних этапов остались видны в Git. vcs/git_log.txt экспортирован из реального Git до финального коммита самого журнала: хеш такого коммита не может содержаться в нём самом.

Ограничения: CLI без разграничения прав, нет промышленного аудита/миграций/автоматического повторения конфликтующих транзакций. Обязательный состав измерений и их полнота, кроме запрета положительного результата пустой партии, пока не заданы. Источники: [PostgreSQL constraints](https://www.postgresql.org/docs/18/ddl-constraints.html), [JDBC Connection](https://docs.oracle.com/en/java/javase/11/docs/api/java.sql/java/sql/Connection.html), [pgJDBC](https://jdbc.postgresql.org/download/).
