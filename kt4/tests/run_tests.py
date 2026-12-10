"""Real PostgreSQL + JDBC tests. Python standard library only; creates its OWN database."""
from __future__ import annotations
import datetime, hashlib, importlib.util, json, os, pathlib, shutil, subprocess, sys, tempfile, uuid
from urllib.parse import urlparse

ROOT = pathlib.Path(__file__).resolve().parents[1]
JDK = pathlib.Path(os.environ['JAVA_HOME']) / 'bin' if os.environ.get('JAVA_HOME') else pathlib.Path(shutil.which('javac') or '').parent
SUFFIX = '.exe' if os.name == 'nt' else ''
JAVA, JAVAC = str(JDK / ('java'+SUFFIX)), str(JDK / ('javac'+SUFFIX))
PG = pathlib.Path(os.environ['PG_BIN']) if os.environ.get('PG_BIN') else pathlib.Path(shutil.which('psql') or '').parent
JAR = pathlib.Path(os.environ.get('QC_JDBC_JAR', str(ROOT/'src/java/lib/postgresql-42.7.15.jar'))).resolve()
URL = urlparse(os.environ['QC_DB_URL'].removeprefix('jdbc:'))
USER = os.environ['QC_DB_USER']
DB = 'kt4_test_' + uuid.uuid4().hex[:12]
ENV = dict(os.environ, PGCLIENTENCODING='UTF8', PGPASSWORD=os.environ.get('QC_DB_PASSWORD',''),
           QC_DB_URL=f'jdbc:postgresql://{URL.hostname}:{URL.port or 5432}/{DB}', PYTHONIOENCODING='utf-8')
RESULTS, TRACE = [], []
OUT = pathlib.Path(os.environ.get('QC_TEST_OUTPUT', str(ROOT/'tests'))).resolve()
OUT.mkdir(parents=True,exist_ok=True)

def command(args, *, check=True, input=None, env=ENV):
    p = subprocess.run([str(x) for x in args],input=input,capture_output=True,encoding='utf-8',env=env,timeout=60)
    if check and p.returncode:
        raise AssertionError(f'command failed ({p.returncode}): {p.stdout}\n{p.stderr}')
    return p

def pg(tool, database=None):
    args=[str(PG/(tool+SUFFIX)),'-h',URL.hostname,'-p',str(URL.port or 5432),'-U',USER]
    if database: args += ['-d',database]
    return args

def sql(query, *, expect_error=None):
    # UTF-8 stdin avoids Windows native -c argument conversion through the ANSI code page.
    p=command(pg('psql',DB)+['-X','-v','ON_ERROR_STOP=1','-v','VERBOSITY=verbose','-t','-A','-f','-'],check=False,input=query)
    TRACE.append({'sql':query,'exit':p.returncode,'stdout':p.stdout.strip(),'stderr':p.stderr.strip()})
    if expect_error:
        assert p.returncode != 0 and expect_error in p.stderr, (p.returncode,p.stderr)
        return expect_error
    assert p.returncode == 0,p.stderr
    return p.stdout.strip()

def query_json(query):
    return json.loads(sql('SELECT coalesce(json_agg(t),\'[]\'::json) FROM ('+query+') t'))

def cli(*args, error=None):
    p=command([JAVA,'-Dfile.encoding=UTF-8','-cp',CLASSPATH,'DbCli',*args],check=False)
    TRACE.append({'cli':list(args),'exit':p.returncode,'stdout':p.stdout.strip(),'stderr':p.stderr.strip()})
    if error is not None:
        assert p.returncode != 0 and error in p.stderr,(p.returncode,p.stdout,p.stderr)
        return p.stderr.strip()
    assert p.returncode == 0,(p.returncode,p.stderr)
    return json.loads(p.stdout)

def reset():
    sql('TRUNCATE specification_conflict,deviation,measurement,batch,specification_limit,specification,parameter,employee,raw_material_lot RESTART IDENTITY CASCADE')
    command(pg('psql',DB)+['-X','-v','ON_ERROR_STOP=1','-f',ROOT/'db/seed.sql'])

def case(id, kind, action, expected, test, *, fresh=True):
    TRACE.clear()
    if fresh: reset()
    TRACE.clear()
    try:
        actual=test()
        result='PASS'
    except Exception as error:
        actual=str(error)
        result='FAIL'
    RESULTS.append(dict(id=id,kind=kind,initial='seed.sql' if fresh else 'чистая сборка / файлы КТ3',
                        action=action,expected=expected,actual=actual,result=result,trace=list(TRACE)))
    print(id,result,flush=True)

def same(actual,expected):
    assert actual==expected,(actual,expected)
    return actual

def issues(batch='B-2026-001'):
    return query_json("SELECT b.id,b.status,(SELECT count(*) FROM deviation d JOIN measurement m ON m.id=d.measurement_id WHERE m.batch_id=b.id) AS deviations,(SELECT count(*) FROM specification_conflict c JOIN measurement m ON m.id=c.measurement_id WHERE m.batch_id=b.id) AS conflicts FROM batch b WHERE b.id='"+batch+"'")

def algorithm(batch,expected_d,expected_c):
    d=cli('validate',batch); c=cli('conflicts',batch)
    same([len(d),len(c)],[expected_d,expected_c])
    return {'deviations':d,'conflicts':c}

def evaluate(batch,status,d,c):
    output=cli('evaluate',batch)
    same([output['status'],len(output['deviations']),len(output['conflicts'])],[status,d,c])
    expected=[dict(id=batch,status=status,deviations=d,conflicts=c)]
    return same(issues(batch),expected)

def mutation(operation,args,expected_value):
    cli('evaluate','B-2026-001')
    cli(operation,'B-2026-001',*args)
    values=query_json("SELECT id,value FROM measurement WHERE id='M-NEW'")
    same(values,expected_value)
    same(issues(),[dict(id='B-2026-001',status='контроль',deviations=0,conflicts=0)])
    return {'measurement':values,'batch':issues()}

def rollback_test():
    cli('evaluate','B-2026-001')
    before=query_json("SELECT status,evaluated_at FROM batch WHERE id='B-2026-001'")
    sql("CREATE FUNCTION test_fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'injected test failure'; END $$; CREATE TRIGGER test_fail BEFORE INSERT ON specification_conflict FOR EACH ROW EXECUTE FUNCTION test_fail()")
    try:
        cli('evaluate','B-2026-001',error='P0001')
        same(query_json("SELECT status,evaluated_at FROM batch WHERE id='B-2026-001'"),before)
        return same(issues(),[dict(id='B-2026-001',status='требует решения технолога',deviations=1,conflicts=1)])
    finally: sql('DROP TRIGGER test_fail ON specification_conflict; DROP FUNCTION test_fail()')

def persistence():
    before=cli('evaluate','B-2026-001')
    same(cli('protocol','B-2026-001'),before) # new JVM, new connection, saved findings read without evaluation
    return {'new_JVM_protocol':before,'SQL':issues()}

def sql_oracle():
    for batch in ['B-2026-001','B-GOOD','B-EMPTY','B-MISSING','B-OLD']: cli('evaluate',batch)
    expected=query_json("SELECT m.id,CASE WHEN l.id IS NULL THEN 'норматив не задан' ELSE 'значение вне допуска' END AS reason,l.id AS limit_id,CASE WHEN l.id IS NULL THEN NULL ELSE least(abs(m.value-l.minimum),abs(m.value-l.maximum)) END AS distance FROM measurement m JOIN batch b ON b.id=m.batch_id LEFT JOIN specification_limit l ON l.specification_id=b.specification_id AND l.parameter_id=m.parameter_id WHERE l.id IS NULL OR m.value<l.minimum OR m.value>l.maximum ORDER BY m.id")
    actual=query_json('SELECT c.measurement_id AS id,d.reason,c.limit_id,c.distance FROM specification_conflict c JOIN deviation d ON d.measurement_id=c.measurement_id ORDER BY c.measurement_id')
    same(actual,expected)
    return actual

def invalidation(query):
    cli('evaluate','B-2026-001'); sql(query)
    return same(issues(),[dict(id='B-2026-001',status='контроль',deviations=0,conflicts=0)])

def failed_mutation(args,error):
    cli('evaluate','B-2026-001'); before=issues()
    message=cli(*args,error=error)
    same(issues(),before)
    return {'error':message,'unchanged':issues()}

def java_test(name,*args):
    p=command([JAVA,'-Dfile.encoding=UTF-8','-cp',CLASSPATH,name,*args])
    return p.stdout.strip()

def python_tests():
    a=command([sys.executable,'-X','utf8','-m','unittest','discover','-s',ROOT/'src/python','-v'])
    b=command([sys.executable,'-X','utf8',ROOT/'src/python/test_main.py'])
    return a.stdout+a.stderr+b.stdout

def parity():
    fixture=ROOT/'src/python/example_input.json'
    py=json.loads(command([sys.executable,'-X','utf8',ROOT/'src/python/main.py',fixture]).stdout)
    ja=json.loads(java_test('App',str(fixture)))
    same(ja,py)
    db=cli('evaluate','B-2026-001')
    same(db['deviations'],ja['deviations']);same(db['conflicts'],ja['conflicts'])
    return {'JSON_Java_Python':'equal','JDBC_findings':'equal','conflicts':db['conflicts']}

def update_delete():
    cli('update','B-2026-001','M-2','85')
    a=evaluate('B-2026-001','соответствует',0,0)
    cli('delete','B-2026-001','M-2')
    same(sql("SELECT count(*) FROM measurement WHERE id='M-2'"),'0')
    return {'updated':a,'after_delete':issues()}

def concurrency():
    args=[JAVA,'-Dfile.encoding=UTF-8','-cp',CLASSPATH,'DbCli','evaluate','B-2026-001']
    processes=[subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=ENV) for _ in range(2)]
    codes=[]
    for p in processes:
        out,err=p.communicate(timeout=40);codes.append(p.returncode)
        assert p.returncode==0 or (p.returncode==1 and b'40001' in err),err
    assert 0 in codes
    same(issues(),[dict(id='B-2026-001',status='требует решения технолога',deviations=1,conflicts=1)])
    return {'exit_codes':codes,'consistent_SQL':issues()}

def small_distance(value='8.0001'):
    cli('add','B-EMPTY','M-SMALL','moisture',value,'U-1','2026-10-28T11:00:00+03:00')
    same([len(cli('validate','B-EMPTY')),len(cli('conflicts','B-EMPTY'))],[1,1])
    cli('evaluate','B-EMPTY')
    return same(query_json("SELECT distance FROM specification_conflict WHERE measurement_id='M-SMALL'"),[{'distance':0.0001}])

def lower_and_storage_boundary():
    near=small_distance('4.9999')
    sql("UPDATE specification_limit SET minimum=-9999999999.9999,maximum=-9999999999.9999 WHERE id='L-1'")
    cli('update','B-EMPTY','M-SMALL','9999999999.9999')
    cli('evaluate','B-EMPTY')
    extreme=same(query_json("SELECT distance FROM specification_conflict WHERE measurement_id='M-SMALL'"),[{'distance':19999999999.9998}])
    return {'lower_boundary':near,'extreme_distance':extreme}

created=False
try:
    assert JAR.is_file(),f'JDBC JAR missing: {JAR}; run src/java/build.ps1'
    command(pg('createdb')+[DB]);created=True
    for file in ['schema.sql','seed.sql']:
        command(pg('psql',DB)+['-X','-v','ON_ERROR_STOP=1','-f',ROOT/'db'/file])
    with tempfile.TemporaryDirectory(prefix='kt4_java_') as output:
        CLASSPATH=output+os.pathsep+str(JAR)
        sources=sorted((ROOT/'src/java/src').glob('*.java'))
        command([JAVAC,'-encoding','UTF-8','--release','11','-Xlint:all','-Werror','-d',output,*sources])
        case('T01','модульный','AppTest и ReviewTest','Оба прежних набора PASS',lambda: [java_test('AppTest'),java_test('ReviewTest')],fresh=False)
        for i,name in enumerate(['empty','nan-measurement','nan-limit','duplicate-conflicts'],2):
            case(f'T{i:02}','регрессионный',f'AlgorithmEdgeTest {name}','PASS',lambda name=name:java_test('AlgorithmEdgeTest',name),fresh=False)
        case('T06','регрессионный','Python unittest discover и test_main.py','Все тесты проходят',python_tests,fresh=False)
        case('T07','интеграционный','Сравнить пример КТ3 в Python, Java, JDBC','Равные JSON; отклонение M-2 и distance=6',parity)
        case('T08','позитивный','validate и conflicts B-2026-001','1 отклонение и 1 конфликт M-2',lambda:algorithm('B-2026-001',1,1))
        case('T09','граничный','validate и conflicts B-GOOD: 5 и 85 точно на границах','0 отклонений, 0 конфликтов',lambda:algorithm('B-GOOD',0,0))
        case('T10','негативный','validate и conflicts B-MISSING: density без норматива','critical; limit_id и distance NULL',lambda:algorithm('B-MISSING',1,1))
        case('T11','граничный','validate и conflicts B-EMPTY','Пустые списки',lambda:algorithm('B-EMPTY',0,0))
        case('T12','позитивный','validate и conflicts B-OLD: 7.8, старая версия с max=7','1 отклонение, 1 конфликт distance≈0.8',lambda:algorithm('B-OLD',1,1))
        case('T13','позитивный','evaluate B-2026-001','SQL: требует решения технолога, 1/1',lambda:evaluate('B-2026-001','требует решения технолога',1,1))
        case('T14','граничный','evaluate B-GOOD','SQL: соответствует, 0/0',lambda:evaluate('B-GOOD','соответствует',0,0))
        case('T15','граничный','evaluate B-EMPTY','SQL: недостаточно данных, 0/0',lambda:evaluate('B-EMPTY','недостаточно данных',0,0))
        case('T16','негативный','evaluate B-MISSING','SQL: требует решения технолога, 1/1',lambda:evaluate('B-MISSING','требует решения технолога',1,1))
        case('T17','интеграционный','evaluate, новая JVM: protocol','JSON и SQL сохраняются после перезапуска',persistence)
        case('T18','интеграционный','evaluate два раза','Результаты не дублируются',lambda:[cli('evaluate','B-2026-001'),evaluate('B-2026-001','требует решения технолога',1,1)])
        case('T19','интеграционный','Сравнить результаты всех партий независимым SQL','3 совпадающие пары отклонений и конфликтов',sql_oracle)
        case('T20','позитивный','add B-2026-001 M-NEW moisture 6 U-1 2026-10-28T11:00:00+03:00','Измерение сохранено; прежние результаты сброшены',lambda:mutation('add',['M-NEW','moisture','6','U-1','2026-10-28T11:00:00+03:00'],[dict(id='M-NEW',value=6)]))
        case('T21','позитивный','update M-2=85, evaluate, delete M-2','Положительная переоценка, затем удаление без висячих ссылок',update_delete)
        bads=[
          ('T22',['add','B-2026-001','M-1','moisture','6','U-1','2026-10-28T11:00:00+03:00'],'23505','Повторный PK'),
          ('T23',['add','B-2026-001','M-X','unknown','6','U-1','2026-10-28T11:00:00+03:00'],'23503','Несуществующий параметр'),
          ('T24',['add','B-2026-001','M-X','moisture','6','unknown','2026-10-28T11:00:00+03:00'],'23503','Несуществующий сотрудник'),
          ('T25',['add','B-2026-001','M-X','moisture','6','U-1','2026-10-28T10:15:00+03:00'],'23505','Повторный естественный ключ'),
          ('T26',['update','B-GOOD','M-2','85'],'не найдено','Чужая партия для измерения'),
          ('T27',['delete','B-2026-001','M-NOT-EXIST'],'не найдено','Удаление отсутствующего измерения'),
          ('T28',['evaluate','NOT-EXIST'],'не найдена','Отсутствующая партия'),
          ('T29',['add','B-2026-001','M-X','moisture','6.12345','U-1','2026-10-28T11:00:00+03:00'],'Ошибка входных данных','Лишняя точность без округления'),
          ('T30',['add','B-2026-001','M-X','moisture','NaN','U-1','2026-10-28T11:00:00+03:00'],'Ошибка входных данных','Неконечное число'),
          ('T31',['add','B-2026-001','M-X','moisture','6','U-1','bad-time'],'Ошибка входных данных','Неверное время'),
        ]
        for id,args,error,label in bads:
            case(id,'негативный',label+': '+' '.join(args),'Отказ; SQL-состояние прежнее',lambda args=args,error=error:failed_mutation(args,error))
        case('T32','негативный',"protocol ID с SQL-инъекцией","Отказ, batch существует",lambda:failed_mutation(['protocol',"B-2026-001'; DROP TABLE batch; --"],'не найдена'))
        constraints=[
          ('T33',"INSERT INTO specification_limit VALUES ('L-DUP','SP-2026.1','moisture',1,2)",'23505','UNIQUE норматива'),
          ('T34',"INSERT INTO specification_limit VALUES ('L-BAD','SP-2026.1','density',8,5)",'23514','CHECK minimum <= maximum'),
          ('T35',"UPDATE measurement SET value=NULL WHERE id='M-1'",'23502','NOT NULL'),
          ('T36',"UPDATE measurement SET value='NaN' WHERE id='M-1'",'23514','CHECK NaN'),
          ('T37',"DELETE FROM specification WHERE id='SP-2026.1'",'23001','RESTRICT спецификации'),
          ('T38',"DELETE FROM batch WHERE id='B-2026-001'",'23001','RESTRICT партии'),
          ('T39',"UPDATE batch SET status='unknown' WHERE id='B-2026-001'",'23514','CHECK статуса'),
        ]
        for id,query,error,label in constraints:
            case(id,'негативный',label+': '+query,'SQLSTATE '+error,lambda query=query,error=error:sql(query,expect_error=error))
        case('T40','интеграционный','Искусственная ошибка INSERT конфликта после удаления прежних результатов','ROLLBACK восстанавливает прежние 1/1 и evaluated_at',rollback_test)
        case('T41','интеграционный',"SQL UPDATE measurement SET value=85 WHERE id='M-2'",'Статус контроль, результаты удалены',lambda:invalidation("UPDATE measurement SET value=85 WHERE id='M-2'"))
        case('T42','интеграционный',"SQL UPDATE specification_limit SET maximum=95 WHERE id='L-2'",'Статус контроль, результаты удалены',lambda:invalidation("UPDATE specification_limit SET maximum=95 WHERE id='L-2'"))
        case('T43','интеграционный',"SQL UPDATE batch SET specification_id='SP-2025.4'",'Статус контроль, результаты удалены',lambda:invalidation("UPDATE batch SET specification_id='SP-2025.4' WHERE id='B-2026-001'"))
        case('T44','интеграционный','Два одновременных evaluate одной партии','Согласованный SQL; допустим повтор операции после 40001',concurrency)
        case('T45','негативный','validate отсутствующей партии','Отказ; состояние БД прежнее',lambda:failed_mutation(['validate','NO-BATCH'],'не найдена'))
        case('T46','негативный','conflicts отсутствующей партии','Отказ; состояние БД прежнее',lambda:failed_mutation(['conflicts','NO-BATCH'],'не найдена'))
        case('T47','негативный','protocol отсутствующей партии','Отказ; состояние БД прежнее',lambda:failed_mutation(['protocol','NO-BATCH'],'не найдена'))
        case('T48','граничный','protocol B-EMPTY до проверки','контроль, пустые измерения и результаты',lambda:same(cli('protocol','B-EMPTY')['status'],'контроль'))
        case('T49','граничный','add B-EMPTY: 8.0001 на 0.0001 выше максимума','Один конфликт, distance в SQL 0.0001',lambda:small_distance())
        case('T50','граничный','4.9999 ниже минимума; затем противоположные пределы numeric(14,4)','distance=0.0001; затем 19999999999.9998 без переполнения',lower_and_storage_boundary)
        reset(); sql_oracle()
        checks=command(pg('psql',DB)+['-X','-v','ON_ERROR_STOP=1','-f',ROOT/'db/queries.sql'])
        (OUT/'sql_results.txt').write_text(checks.stdout,encoding='utf-8')
        metadata={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).isoformat(),
                  'database':DB,'jdk':command([JAVA,'-version']).stderr.strip(),
                  'postgresql':sql('SELECT version()'),
                  'jdbc_sha256':hashlib.sha256(JAR.read_bytes()).hexdigest(),
                  'source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
                  'passed':sum(x['result']=='PASS' for x in RESULTS),'total':len(RESULTS)}
        (OUT/'results.json').write_text(json.dumps({'metadata':metadata,'cases':RESULTS},ensure_ascii=False,indent=2),encoding='utf-8')
        lines=['# Протокол тестирования КТ4','',f"Реальный прогон: {metadata['time']}. Результат: {metadata['passed']}/{metadata['total']} PASS.",'',
               'Команда из корня архива: `python tests/run_tests.py`. Настройка JDK, PostgreSQL и JDBC — в `src/java/README.md`.',
               'Каждый сценарий T07–T44 начинается с TRUNCATE и seed.sql в новой базе kt4_test_<uuid>, созданной только этим запуском.',
               'После прогона база удаляется; QC_KEEP_TEST_DB=1 оставляет её для ручных SQL-проверок. Пользовательские базы не очищаются.',
               'Каждый вызов CLI — отдельный процесс JVM. Полные команды, stdout, stderr, SQL и фактические ответы: results.json; итоговые запросы: sql_results.txt.',
               'D1–D5 и исходные неудачные прогоны — defects.md, baseline_regressions.json. Тесты не проверяют внешние системы или промышленную пригодность нормативов.','',
               '| ID | Вид | Исходное состояние и действие | Ожидается | Факт | Итог |','|---|---|---|---|---|---|']
        for r in RESULTS:
            actual=json.dumps(r['actual'],ensure_ascii=False)
            if len(actual)>700: actual=actual[:700]+'... (полностью в results.json)'
            clean=lambda s:str(s).replace('|','/').replace('\n',' ')
            lines.append('| '+' | '.join(clean(x) for x in [r['id'],r['kind'],r['initial']+'; '+r['action'],r['expected'],actual,r['result']])+' |')
        (OUT/'test_cases.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
        print(f"TOTAL {metadata['passed']}/{metadata['total']}; database={DB}")
finally:
    if created and os.environ.get('QC_KEEP_TEST_DB')!='1': command(pg('dropdb')+[DB])
if any(r['result']!='PASS' for r in RESULTS): sys.exit(1)
