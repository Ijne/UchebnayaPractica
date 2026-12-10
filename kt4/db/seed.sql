-- Demonstration limits are educational examples, not regulatory production limits.
BEGIN;
INSERT INTO raw_material_lot VALUES ('P-42','Поставщик А','Леди Клэр','2026-10-28');
INSERT INTO employee VALUES ('U-1','Оператор смены','лаборант');
INSERT INTO parameter VALUES
 ('moisture','Массовая доля влаги','%'),
 ('temperature','Температура сушки','°C'),
 ('density','Насыпная плотность','г/см3');
INSERT INTO specification VALUES
 ('SP-2025.4','2025.4','2025-10-01'),('SP-2026.1','2026.1','2026-01-15');
INSERT INTO specification_limit VALUES
 ('L-OLD-1','SP-2025.4','moisture',4,7),('L-OLD-2','SP-2025.4','temperature',65,80),
 ('L-1','SP-2026.1','moisture',5,8),('L-2','SP-2026.1','temperature',70,85);
INSERT INTO batch(id,code,production_date,raw_material_lot_id,specification_id) VALUES
 ('B-2026-001','СХП-001','2026-10-28','P-42','SP-2026.1'),
 ('B-GOOD','СХП-002','2026-10-28','P-42','SP-2026.1'),
 ('B-EMPTY','СХП-003','2026-10-28','P-42','SP-2026.1'),
 ('B-MISSING','СХП-004','2026-10-28','P-42','SP-2026.1'),
 ('B-OLD','СХП-005','2026-10-28','P-42','SP-2025.4');
INSERT INTO measurement VALUES
 ('M-1','B-2026-001','moisture',7.8,'U-1','2026-10-28T10:15:00+03:00'),
 ('M-2','B-2026-001','temperature',91,'U-1','2026-10-28T10:20:00+03:00'),
 ('M-MIN','B-GOOD','moisture',5,'U-1','2026-10-28T10:15:00+03:00'),
 ('M-MAX','B-GOOD','temperature',85,'U-1','2026-10-28T10:20:00+03:00'),
 ('M-NONE','B-MISSING','density',0.5,'U-1','2026-10-28T10:15:00+03:00'),
 ('M-OLD','B-OLD','moisture',7.8,'U-1','2026-10-28T10:15:00+03:00');
COMMIT;
