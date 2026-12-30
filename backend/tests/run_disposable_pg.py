"""Run from a fresh Python process. Starts a disposable PostgreSQL cluster and API."""
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HOST = '127.0.0.1'
SRC = Path(__file__).resolve().parents[1] / 'src'


def check_report(call, author):
    token = author()
    tree = dict(type=3, name='Маршрут', question='Где заказ?', tree='{"A":{"B":{}}}',
                true_route=['A', 'B'], true_answer='', answer_variants=[],
                card_sort_categories=[], card_sort_values=[], card_sort_type=2)
    cards = dict(tree, type=2, name='Карточки', question='Разложите карточки',
                 tree='', true_route=[], card_sort_values=['Чек', 'Заказ', 'Чат'],
                 card_sort_categories=['Покупки', 'Помощь'])
    survey = dict(name='Пример', description='Только тестовые данные', date_created='2026-01-01',
                  task_groups=[dict(name='Меню', tasks=[tree, cards])])
    case = unittest.TestCase()

    def data(path, body=None, auth=None):
        status, result = call(path, body, auth)
        case.assertEqual(status, 200, path)
        return result['data']

    sid = data('/survey', survey, token)
    report = '/analytics/my/' + sid
    empty = data(report, auth=token)
    case.assertEqual(empty['totalResponses'], 0)
    empty_tasks = {t['taskType']: t for t in empty['tasksInfo']}
    case.assertEqual(empty_tasks[2]['dendrogramData']['icoord'], [])
    case.assertEqual(len(data('/survey/' + sid)['task_groups'][0]['tasks']), 2)
    board = json.dumps(dict(columns=[dict(name='Осталось', values=[]),
                                     dict(name='Покупки', values=['Чек', 'Заказ']),
                                     dict(name='Помощь', values=['Чат'])]))
    answers = [dict(task_id=0, answer_group='Меню', click_trace=['A', 'B'], text='', board=''),
               dict(task_id=1, answer_group='Меню', click_trace=[], text='', board=board)]
    data('/survey/response/' + sid, dict(survey_id=sid, date_created='2026-01-01',
         time_spent_seconds=12, answer_groups=[dict(name='Меню', answers=answers,
                                                    time_spent_seconds=12)]))
    for _ in range(2):
        result = data(report, auth=token)
        case.assertEqual(result['totalResponses'], 1)
        tasks = {t['taskType']: t for t in result['tasksInfo']}
        case.assertEqual(tasks[3]['totalRoutes'], 1)
        case.assertEqual(tasks[3]['directSuccessPercent'], 100)
        case.assertEqual(tasks[2]['distribution'], [[1, 1, 0], [0, 0, 1]])
        case.assertEqual(tasks[2]['matchTableData'][0], [1, 1, 0])
        case.assertEqual(len(tasks[2]['dendrogramData']['icoord']), 2)
    print('PASS: empty report, anonymous response, two reads, route and sort')


def run_api(pgdata):
    import uvicorn
    sys.path.insert(0, str(SRC))
    from dataaccess.dbsession import main_engine
    from models.db import Base
    from api.app import app
    import test_survey_edit as edit

    with main_engine.connect() as connection:
        actual = connection.exec_driver_sql('SHOW data_directory').scalar_one()
        if not Path(actual).samefile(pgdata):
            raise RuntimeError('Refusing to use a different cluster')
        print('PostgreSQL', connection.exec_driver_sql('SHOW server_version').scalar_one())
    if sys.argv[1:] == ['--studio-migration']:
        sql = (SRC.parent / 'migrations' / 'studio.sql').read_text(encoding='utf-8')
        with main_engine.connect().execution_options(isolation_level='AUTOCOMMIT') as conn:
            for table in ('survey', 'response'):
                conn.exec_driver_sql(f'CREATE TEMP TABLE {table} (survey_id varchar)')
                conn.exec_driver_sql(f"INSERT INTO {table} VALUES ('пример')")
            for _ in range(2):
                conn.exec_driver_sql(sql)
                for table in ('survey', 'response'):
                    rows = conn.exec_driver_sql(f'SELECT survey_id,studio FROM {table}').all()
                    if rows != [('пример', None)]:
                        raise RuntimeError('The migration did not preserve the synthetic row')
        print('PASS studio migration twice on synthetic legacy rows')
        return
    Base.metadata.create_all(main_engine)
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        edit.BASE = f'http://{HOST}:{sock.getsockname()[1]}'
        server = uvicorn.Server(uvicorn.Config(app, log_level='warning', access_log=False))
        thread = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(.05)
            else:
                raise RuntimeError('Local API did not start')
            if sys.argv[1:]==['--print-check']:
                if not __debug__:
                    raise RuntimeError('Assertions required')
                from studio_print_check import prepare
                phase=prepare(edit.BASE)
                subprocess.run([os.environ.get('PLAYWRIGHT_PYTHON',sys.executable),
                                str(SRC.parent/'tests'/'angular_journey.py'),edit.BASE],
                               timeout=480,check=True,env=dict(os.environ,IA_STUDIO='print',IA_PHASE=phase))
                return
            if sys.argv[1:] == ['--studio-120']:
                if not __debug__:
                    raise RuntimeError('Assertions required')
                from studio_120 import seed, verify
                case = Path.cwd() / 'synthetic.json'
                if not case.exists():
                    seed(edit.BASE, case)
                else:
                    verify(edit.BASE, case, main_engine)
                    subprocess.run([os.environ.get('PLAYWRIGHT_PYTHON',sys.executable),
                                    str(SRC.parent / 'tests' / 'angular_journey.py'), edit.BASE],
                                   check=True, timeout=420, env=dict(os.environ,IA_STUDIO='120'))
                return
            if sys.argv[1:] == ['--large']:
                if not __debug__:
                    raise RuntimeError('Assertions required')
                from large_report import prepare
                input_file = Path.cwd() / 'case.json'
                prepare(edit, input_file)
                try:
                    subprocess.run([os.environ.get('PLAYWRIGHT_PYTHON', sys.executable),
                                    str(SRC.parent / 'tests' / 'angular_journey.py'), edit.BASE],
                                   check=True, timeout=360, env=dict(os.environ, IA_LARGE=str(input_file)))
                finally:
                    input_file.unlink(missing_ok=True)
                return
            if sys.argv[1:] in (['--files'], ['--restore']):
                import restore_check
                if not __debug__:
                    raise RuntimeError('Assertions required')
                fixtures = restore_check.fixture(edit)
                restore_check.exports(edit, fixtures)
                if sys.argv[1:] == ['--files']:
                    env = dict(os.environ, IA_FILES='1', IA_RAPID='', IA_KEYBOARD='', IA_TRACE_FILE='')
                    subprocess.run([env.get('PLAYWRIGHT_PYTHON', sys.executable),
                                    str(SRC.parent / 'tests' / 'angular_journey.py'), edit.BASE],
                                   check=True, timeout=360, env=env)
                restore_check.restore(main_engine, pgdata, edit, fixtures)
                return
            if sys.argv[1:] == ['--privacy']:
                import test_owner_access as privacy
                privacy.check(edit)
                return
            if sys.argv[1:] in (['--browser'], ['--same-label']):
                audit = sys.argv[1] == '--same-label'
                trace_file = Path.cwd() / 'traces.json'
                env = dict(os.environ, IA_TRACE_FILE=str(trace_file) if audit else '')
                # No application data is seeded. The author must register through Angular.
                subprocess.run([os.environ.get('PLAYWRIGHT_PYTHON', sys.executable),
                                str(SRC.parent / 'tests' / 'angular_journey.py'), edit.BASE],
                               check=True, timeout=420 if audit or os.getenv('IA_STUDIO') else 180, env=env)
                if audit:
                    tree, target, sent, reads = json.loads(trace_file.read_text())
                    with main_engine.connect() as conn:
                        row = conn.exec_driver_sql('SELECT tree, true_route FROM task').one()
                        saved = conn.exec_driver_sql('SELECT response_id, tree_trace FROM answer').all()
                    print('DB', row.true_route, [r.tree_trace for r in saved])
                    assert json.loads(row.tree) == json.loads(tree) and row.true_route == target
                    assert len({r.response_id for r in saved}) == 4
                    assert sorted(r.tree_trace for r in saved) == sorted(sent)
                    assert sent == [target, ['Помощь', 'Заказы'], ['Помощь', *target], []]
                    # Characterization only. Revisit after a methodology decision.
                    assert reads == [[3, 33, 66, 0, 100]] * 2, reads
                    print('PASS same-label characterization')
                return
            check_report(edit.call, edit.author)
            result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromModule(edit))
            if not result.wasSuccessful() or result.skipped:
                raise RuntimeError('Survey edit test did not pass')
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            main_engine.dispose()


def main():
    if os.geteuid() == 0:
        raise RuntimeError('Run as an unprivileged user')
    initdb = shutil.which('initdb')
    if not initdb:
        raise RuntimeError('Add the PostgreSQL bin directory to PATH')
    pg_ctl = str(Path(initdb).with_name('pg_ctl'))
    with tempfile.TemporaryDirectory(prefix='ia-pg-') as tmp:
        root = Path(tmp)
        pgdata = str(root / 'data')
        password = secrets.token_hex(24)
        (root / 'pw').write_text(password + '\n')
        clean = {k: v for k, v in os.environ.items() if not k.startswith('PG')}
        subprocess.run([initdb, '-D', pgdata, '--username=ia_check', '--auth=scram-sha-256',
                        '--pwfile=' + str(root / 'pw'), '--locale=C', '-E', 'UTF8'],
                       env=clean, check=True, stdout=subprocess.DEVNULL)
        with socket.socket() as port:
            port.bind((HOST, 0))
            number = str(port.getsockname()[1])
        args = [pg_ctl, '-D', pgdata, '-w', '-t', '20']
        subprocess.run(args + ['-l', str(root / 'log'), '-o',
                               f"-h {HOST} -p {number} -k ''", 'start'], env=clean, check=True)
        try:
            os.environ.clear()
            os.environ.update(clean, HOST=HOST, PORT=number, DBNAME='postgres', DBUSER='ia_check',
                              DBPASSWORD=password, SSL_KEY=secrets.token_hex(32),
                              IA_DISPOSABLE_DB='1', MPLBACKEND='Agg', MPLCONFIGDIR=tmp)
            os.chdir(tmp)
            run_api(pgdata)
            if sys.argv[1:] in (['--studio-120'],['--print-check']):
                subprocess.run(args + ['-m', 'fast', 'restart', '-l', str(root/'log')], env=clean, check=True)
                run_api(pgdata)
        finally:
            os.chdir(SRC)
            subprocess.run(args + ['-m', 'fast', 'stop'], env=clean, check=True)


if __name__ == '__main__':
    main()
