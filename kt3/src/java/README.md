# Объектно ориентированная версия на Java

Требуется JDK 11 или новее. Внешние библиотеки и база данных не нужны.

После взаимного ревью добавлены проверки принадлежности измерений партии и уникальности parameter_id в назначенной спецификации. Статус протокола учитывает отклонения и конфликты. ReviewTest проверяет эти сценарии и независимые вызовы операций.

```powershell
cd src/java
New-Item -ItemType Directory -Force out | Out-Null
$files = (Get-ChildItem src -Filter '*.java').FullName
javac -encoding UTF-8 -d out $files
java -cp out App ../python/example_input.json
java -cp out AppTest
java -cp out ReviewTest
```

`Batch`, `Specification`, `SpecificationLimit`, `Measurement`, `Parameter`, `RawMaterialLot`, `Employee` и `Deviation` соответствуют исправленной логической модели КТ2. Поля закрыты, доступ предоставляется методами. Интерфейс `ValidationRule` имеет две реализации: `SpecificationPresenceRule` и `RangeValidationRule`. Абстрактный `QualityIssue` объединяет общие данные, а `Deviation` и `SpecificationConflict` уточняют формат двух видов проблемы.

Коллекции применены по назначению: `List` хранит упорядоченные измерения и результаты, `Map` обеспечивает поиск норматива за O(1) в `validateMeasurements()`, `Set` контролирует уникальность идентификаторов измерений. `assessBatchConflicts()` сохраняет полный вложенный перебор O(n·m), как в процедурной версии.
