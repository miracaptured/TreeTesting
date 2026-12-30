"""One bounded study. Run only with run_disposable_pg.py --large."""
from copy import deepcopy
import json
import os
from pathlib import Path
from uuid import uuid4


def fixture():
    departments = ['Одежда', 'Обувь', 'Электроника', 'Спорт', 'Для дома', 'Красота', 'Игрушки']
    tree = {}
    for dept in departments:
        tree[dept] = {}
        for section in ('Новинки', 'Популярное', 'Распродажа'):
            tree[dept][section] = {
                'В наличии': {f'{dept} · модель {n}': {} for n in range(3)},
                'Под заказ': {f'{dept} · серия {n}': {} for n in range(2)}}
    def size(node):
        return len(node) + sum(map(size, node.values()))
    assert size(tree) == 175
    target = ['Обувь', 'Новинки', 'В наличии', 'Обувь · модель 1']
    task = dict(type=3, name='Поиск', question='Где найти модель?', tree=json.dumps(tree, ensure_ascii=False),
                true_route=target, true_answer='', answer_variants=[], card_sort_categories=[],
                card_sort_values=[], card_sort_type=2)
    groups = ['Заказы', 'Доставка', 'Оплата', 'Возврат', 'Профиль', 'Бонусы']
    labels = ['Статус', 'История', 'Условия', 'Изменения', 'Уведомления', 'Вопросы']
    cards = [f'{g} · {label}' for g in groups for label in labels]
    sort = dict(task, type=2, name='Карточки', question='Сгруппируйте карточки', tree='{}',
                true_route=[], card_sort_values=cards, card_sort_categories=groups)
    return dict(name='Магазин 175', description='Тест', date_created='2026-01-01',
                task_groups=[dict(name='Меню', tasks=[task, sort])])


def invalid_cases(study):
    for idx, key, value in [
        (0, 'tree', '{'), (0, 'tree', '{}'), (0, 'tree', '[]'),
        (0, 'tree', '{"A":{},"A":{}}'), (0, 'tree', '{"A":[]}'),
        (0, 'tree', '{" ":null}'), (0, 'true_route', []), (0, 'true_route', ['Обувь']),
        (0, 'true_route', ['Нет']), (1, 'card_sort_type', 9), (1, 'card_sort_values', []),
        (1, 'card_sort_values', ['Чек', 'Чек']), (1, 'card_sort_values', [3]),
        (1, 'card_sort_categories', []), (1, 'card_sort_categories', ['А', 'А']),
        (1, 'card_sort_categories', [' '])]:
        bad = deepcopy(study)
        bad['task_groups'][0]['tasks'][idx][key] = value
        yield bad
    bad = deepcopy(study)
    bad['task_groups'] *= 2
    yield bad


def prepare(api, output):
    assert os.getenv('IA_DISPOSABLE_DB') == '1'
    email, password = uuid4().hex + '@example.invalid', uuid4().hex
    user = api.call('/register', dict(name='Автор', username=email, password=password), form=True)[1]
    token = user['creds']['access_token']
    study = fixture()
    sid = api.call('/survey', study, token)[1]['data']
    path = '/survey/' + sid
    def current():
        return api.call(path + '/author', token=token)[1]['data']
    original = current()
    cases = list(invalid_cases(study))
    for bad in cases:
        assert api.call('/survey', bad, token)[0] == 422
        assert api.call(path, dict(bad, survey_id=sid, name='Не сохранять'), token)[0] == 422
        assert current() == original
    assert len(api.call('/analytics/my', token=token)[1]['data']) == 1
    print('PASS rejected creates and edits', len(cases), 'each, original unchanged', flush=True)
    task, sort = study['task_groups'][0]['tasks']
    goal = task['true_route']
    labels, groups = sort['card_sort_values'], sort['card_sort_categories']
    routes = ([goal] * 60 + [['Спорт', 'Новинки', 'Спорт'] + goal] * 30 +
              [['Одежда', 'Популярное', 'Под заказ', 'Одежда · серия 0']] * 20 + [[]] * 10)
    expected = {}
    assignments = []
    for n, route in enumerate(routes):
        mapping = [(i // 6 + (1 if (n+i) % 7 == 0 else 0)) % 6 for i in range(36)]
        assignments.append(mapping)
        columns = [dict(name='values', values=[])] + [
            dict(name=g, values=[v for v, dest in zip(labels, mapping) if dest == k])
            for k, g in enumerate(groups)]
        answer = dict(task_id=0, answer_group='Меню', click_trace=route, text='', board='')
        board = json.dumps(dict(columns=columns), ensure_ascii=False)
        seconds = 30 + n % 31
        row = dict(survey_id=sid, date_created='2026-01-01', time_spent_seconds=seconds,
                   answer_groups=[dict(name='Меню', time_spent_seconds=seconds,
                                      answers=[answer, dict(answer, task_id=1, click_trace=[], board=board)])])
        status, reply = api.call('/survey/response/' + sid, row)
        assert status == 200
        expected[reply['data']] = [route, board, seconds]
    assert len(expected) == 120
    matrix = [[sum(m[i] == k for m in assignments) for i in range(36)] for k in range(6)]
    pairs = [[sum(m[i] == m[j] for m in assignments) for i in range(36)] for j in range(36)]
    report = api.call('/analytics/my/' + sid, token=token)[1]['data']
    tasks = {t['taskType']: t for t in report['tasksInfo']}
    assert report['totalResponses'] == 120
    assert [report[k] for k in ('minTime','maxTime','averageTime')] == [30,60,44]
    metrics = [tasks[3][k] for k in ('totalRoutes','directSuccessPercent','indirectSuccessPercent',
                                     'failPercent','directnessPercent')]
    assert metrics == [110,54,27,18,72], metrics
    assert tasks[2]['values'] == labels and tasks[2]['categories'] == groups
    assert tasks[2]['distribution'] == matrix and tasks[2]['matchTableData'] == pairs
    assert len(tasks[2]['dendrogramData']['icoord']) == 35
    print('PASS 120 responses, 175 nodes, metrics', metrics, '216 cells, 1296 pairs', flush=True)
    output.write_text(json.dumps([email, password, expected, report]))


def check_large_page(pix):
    # Fixed 1580 × 1300 Chromium fixture. Check separate bands, not a pixel snapshot.
    assert pix.height > pix.width * 2.5, 'PDF ends before the expanded charts'
    def bands(left, right, top, bottom):
        count = 0
        active = False
        for y in range(round(top * pix.height), round(bottom * pix.height)):
            ink = any(max(pix.pixel(x, y)[:3]) < 192 for x in
                      range(round(left * pix.width), round(right * pix.width)))
            count += int(ink and not active)
            active = ink
        return count
    assert bands(.04, .073, .285, .331) == 6, 'Missing distribution rows'
    assert bands(.045, .12, .374, .595) == 36, 'Missing or overlapping match rows'
    assert bands(.075, .18, .747, .971) == 36, 'Missing or overlapping leaf labels'


def inspect_ui(page, button, source):
    import fitz
    from openpyxl import load_workbook
    from playwright.sync_api import expect
    email, password, expected, report = json.loads(source.read_text())
    page.set_default_timeout(60000)
    page.get_by_placeholder('Эл. почта').fill(email)
    page.get_by_placeholder('Пароль').fill(password)
    button(page, 'Подтвердить').click()
    study = page.locator('mat-row').filter(has_text='Магазин 175')
    for i in range(2):
        if i:
            page.go_back()
        expect(study.locator('mat-cell').nth(1)).to_have_text('120', timeout=30000)
        with page.expect_response(lambda r: '/analytics/my/' in r.url and r.request.method == 'GET') as reply:
            study.locator('a[href*="/analytics/"]').click()
        assert reply.value.json()['data'] == report
        expect(page.locator('#report')).to_contain_text('120')
        expect(page.locator('app-heatmap svg').first).to_be_visible(timeout=30000)
        expect(page.locator('app-dendrogram svg').first).to_be_visible(timeout=30000)
        with page.expect_download() as event:
            button(page, 'Выгрузить ответы').click()
        with event.value.path().open('rb') as f:
            book = load_workbook(f)
        for name in ['Поиск','Карточки']:
            rows = list(book[name].values)[1:]
            assert len(rows) == 120 and {r[0] for r in rows} == set(expected)
            for row in rows:
                trace, board, seconds = expected[row[0]]
                assert row[2:5] == (seconds, 'Меню', name)
                if name == 'Поиск':
                    assert json.loads(row[5]) == trace
                else:
                    assert json.loads(row[1]) == json.loads(board)
        print('PASS Angular read and XLSX', i+1, '240 rows', flush=True)
    with page.expect_download(timeout=120000) as event:
        button(page, 'Сохранить отчет').click()
    with fitz.open(stream=event.value.path().read_bytes(), filetype='pdf') as pdf:
        assert len(pdf) == 1 and pdf[0].get_images()
        pix = pdf[0].get_pixmap(matrix=fitz.Matrix(0.22, 0.22))
        assert min(pix.samples) < 150
        check_large_page(pix)
        if os.getenv('IA_PREVIEW_DIR'):
            with (Path(os.environ['IA_PREVIEW_DIR']) / 'large.png').open('xb') as f:
                f.write(pix.tobytes('png'))
        print('PASS PDF', pix.width, pix.height)
