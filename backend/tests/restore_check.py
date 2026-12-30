"""Run only inside run_disposable_pg.py, never on a configured database."""
import json
import os
import subprocess
from pathlib import Path
from urllib import request, error
from io import BytesIO
from zipfile import ZipFile
import xml.etree.ElementTree as ET


def fixture(api):
    authors = [api.author(), api.author()]
    ids = []
    name = 'Раздел / Ёжик: длинное название задания и знак ?'
    for author, text in zip(authors, ['=Чек, ёлка & <заказ> № 1', 'Чужой ответ Б']):
        task = dict(type=0, name=name, question='Комментарий', tree='{}', true_route=[],
                    true_answer='', answer_variants=[], card_sort_categories=[],
                    card_sort_values=[], card_sort_type=2)
        tree = dict(task, type=3, tree='{"Заказ, чек":{"Ёж":{}}}', true_route=['Заказ, чек', 'Ёж'])
        study = dict(name='Новое исследование', description='Тест', date_created='2026-01-01',
                     task_groups=[dict(name='Раздел', tasks=[task, tree])])
        sid = api.call('/survey', study, author)[1]['data']
        ids.append(sid)
        answer = dict(task_id=0, answer_group='Раздел', click_trace=[], text=text, board='')
        route = dict(answer, task_id=1, text='', click_trace=tree['true_route'])
        response = dict(survey_id=sid, date_created='2026-01-01', time_spent_seconds=17,
                        answer_groups=[dict(name='Раздел', answers=[answer, route], time_spent_seconds=17)])
        assert api.call('/survey/response/' + sid, response)[0] == 200
    return authors, ids, name


def exports(api, fixture_data):
    authors, ids, name = fixture_data
    for i, sid in enumerate(ids):
        url = api.BASE + '/survey/response/' + sid + '/file'
        for j, token in enumerate(authors):
            req = request.Request(url, headers={'Authorization': 'Bearer ' + token})
            try:
                with request.build_opener(request.ProxyHandler({})).open(req, timeout=15) as reply:
                    assert i == j
                    content = reply.read()
            except error.HTTPError as exc:
                assert i != j and exc.code == 404
                continue
            with ZipFile(BytesIO(content)) as book:
                root = ET.fromstring(book.read('xl/sharedStrings.xml'))
                strings = [''.join(s.itertext()) for s in root]
                assert name in strings
                assert json.dumps(['Заказ, чек', 'Ёж'], ensure_ascii=False) in strings
                assert ('=Чек, ёлка & <заказ> № 1' in strings) == (i == 0)
                assert ('Чужой ответ Б' in strings) == (i == 1)
                for k in (1, 2):
                    sheet = ET.fromstring(book.read(f'xl/worksheets/sheet{k}.xml'))
                    assert not sheet.findall('.//{*}f')
                    assert sheet.find(".//{*}c[@r='C2']/{*}v").text == '17'
    print('PASS isolated XLSX, Cyrillic, literal text, duplicate sheet names, time, trace')


def restore(engine, pgdata, api, fixtures):
    if not __debug__ or os.getenv('IA_DISPOSABLE_DB') != '1':
        raise RuntimeError('Disposable database required')
    from dataaccess.dbsession import DBSession
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool
    from models.db import Base
    archive = Path.cwd() / 'synthetic.dump'
    if archive.exists() or Path(pgdata).resolve().parent != Path.cwd():
        raise RuntimeError('Fresh temporary directory required')
    def snapshot(db):
        with db.connect() as conn:
            assert Path(conn.exec_driver_sql('SHOW data_directory').scalar_one()).samefile(pgdata)
            data = {table.name: sorted(repr(tuple(row)) for row in conn.execute(table.select()))
                    for table in Base.metadata.sorted_tables}
            data['sequences'] = sorted(tuple(row) for row in conn.exec_driver_sql(
                "SELECT sequencename,last_value FROM pg_sequences WHERE schemaname='public'"))
            return data
    before = snapshot(engine)
    assert len(before['answer']) >= 4
    env = dict(os.environ, PGPASSWORD=os.environ['DBPASSWORD'])
    params = ['-h', '127.0.0.1', '-p', env['PORT'], '-U', 'ia_check', '-w']
    def run(tool, *args):
        subprocess.run([tool, *params, *args], env=env, check=True, timeout=60,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    run('pg_dump', '-Fc', '-f', str(archive), 'postgres')
    run('createdb', '-T', 'template0', 'ia_restored')
    run('pg_restore', '--exit-on-error', '--single-transaction', '-d', 'ia_restored', str(archive))
    # Restart only the cluster whose data directory the runner verified.
    engine.dispose()
    subprocess.run(['pg_ctl', '-D', pgdata, '-l', str(Path.cwd() / 'log'),
                    '-w', '-m', 'fast', 'restart'], check=True, timeout=60)
    if snapshot(engine) != before:
        raise AssertionError('Source changed after restart')
    restored = create_engine(engine.url.set(database='ia_restored'), poolclass=NullPool)
    try:
        with restored.connect() as conn:
            assert conn.exec_driver_sql('SELECT current_database()').scalar_one() == 'ia_restored'
        if snapshot(restored) != before:
            raise AssertionError('Restored rows or sequence values differ')
        DBSession.configure(bind=restored)
        try:
            exports(api, fixtures)
        finally:
            DBSession.configure(bind=engine)
        print('PASS restored', {key: len(values) for key, values in before.items()})
    finally:
        restored.dispose()
