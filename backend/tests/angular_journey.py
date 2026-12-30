"""Run only via run_disposable_pg.py --browser. Requires the built Angular client."""
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

DIST = Path(__file__).resolve().parents[2] / 'TreeTesting' / 'dist' / 'tree-testing'
WEB = 'http://localhost:4200'
API = 'http://localhost:8000'


def drag(page, source, target, immediate=False):
    source.scroll_into_view_if_needed()
    target.scroll_into_view_if_needed()
    source.hover()
    box = target.bounding_box()
    page.mouse.down()
    try:
        x = box['x'] + box['width'] / 2
        y = box['y'] + min(32, box['height'] / 2)
        page.mouse.move(x, y, steps=24)
        page.mouse.move(x + 3, y + 2, steps=4)
    finally:
        page.mouse.up()
    if immediate:
        return
    # CDK displays a placeholder before it commits the transfer.
    expect(page.locator('.cdk-drag-preview, .cdk-drag-placeholder')).to_have_count(0)
    page.evaluate("() => Promise.all(document.getAnimations().filter(a => a instanceof CSSTransition).map(a => a.finished.catch(() => {})))")


def button(page, name):
    return page.get_by_role('button', name=name, exact=True)


def touch_drag(page, source, target):
    source.scroll_into_view_if_needed()
    start, end = source.bounding_box(), target.bounding_box()
    x, y = start['x'] + start['width']/2, start['y'] + start['height']/2
    dx = end['x'] + end['width']/2 - x
    dy = end['y'] + 24 - y
    client = page.context.new_cdp_session(page)
    try:
        for i in range(13):
            point = {'x': x + dx*i/12, 'y': y + dy*i/12}
            assert 0 <= point['x'] < 390 and 0 <= point['y'] < 844, point
            client.send('Input.dispatchTouchEvent', {
                'type': 'touchMove' if i else 'touchStart', 'touchPoints': [point]})
        client.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    finally:
        client.detach()


def rapid(session, backend):
    import test_survey_edit as api

    api.BASE = backend
    email, password = uuid4().hex + '@example.invalid', uuid4().hex
    _, user = api.call('/register', dict(username=email, password=password, name='Автор'), form=True)
    token = user['creds']['access_token']
    task = dict(type=2, name='Сортировка', question='Разложите карточки', tree='{}',
                true_route=[], true_answer='', answer_variants=[], card_sort_type=2,
                card_sort_values=['Чек', 'Заказ', 'Чат'], card_sort_categories=['Покупки', 'Помощь'])
    groups = [dict(name=n, tasks=[dict(task, name=n)]) for n in ['Первый', 'Второй']]
    _, result = api.call('/survey', dict(name='Быстрая сортировка', description='Тест',
                                        date_created='2026-01-01', task_groups=groups), token)
    touch = os.getenv('IA_RAPID') == 'touch'
    guest = session(touch)
    guest.get_by_placeholder('Введите код исследования').fill(result['data'])
    button(guest, 'Найти исследование').click()
    guest.evaluate("""touch => {
      document.addEventListener(touch ? 'touchend' : 'mouseup', e => {
        if (!e.target.closest('button')) window.release = e.timeStamp
      }, true)
      window.delays = []
      document.addEventListener('click', e => {
        if (e.target.closest('button') && window.release)
          window.delays.push(Math.round(e.timeStamp - window.release))
      }, true)
    }""", touch)

    def move(source, target):
        if touch:
            touch_drag(guest, source, target)
        else:
            drag(guest, source, target, immediate=True)

    def finish(index, action):
        board = guest.locator('app-board').nth(index)
        expect(board).to_be_visible()
        col = board.locator('.item .lst-vals')
        for name in ['Чек', 'Заказ', 'Чат']:
            move(board.get_by_text(name, exact=True), col.nth(0))
        expect(board.locator('.values-column .val')).to_have_count(0)
        expect(col.nth(0).locator('.val')).to_have_count(3)
        btn = button(guest, action)
        btn.scroll_into_view_if_needed()
        box = btn.bounding_box()
        move(col.nth(0).get_by_text('Чат', exact=True), col.nth(1))
        click = guest.touchscreen.tap if touch else guest.mouse.click
        click(box['x'] + box['width']/2, box['y'] + box['height']/2)

    finish(0, 'Далее')
    with guest.expect_response(lambda r: '/survey/response/' in r.url and r.request.method == 'POST') as resp:
        finish(1, 'Завершить и сохранить')
    assert resp.value.ok
    sent = resp.value.request.post_data_json['answer_groups']
    boards = [{c['name']: sorted(c['values']) for c in json.loads(g['answers'][0]['board'])['columns']}
              for g in sent]
    delays = guest.evaluate('window.delays')
    print('Release to click (ms)', delays, 'Sent', boards, flush=True)
    assert len(delays) == 2 and all(0 <= d < 250 for d in delays), delays
    author = session()
    author.get_by_placeholder('Эл. почта').fill(email)
    author.get_by_placeholder('Пароль').fill(password)
    button(author, 'Подтвердить').click()
    study = author.locator('mat-row').filter(has_text='Быстрая сортировка')
    reads = []
    for i in range(2):
        if i:
            author.go_back(timeout=60000)
        expect(study.locator('mat-cell').nth(1)).to_have_text('1')
        with author.expect_response(lambda r: '/analytics/my/' in r.url and r.request.method == 'GET') as reply:
            study.locator('a[href*="/analytics/"]').click()
        report = reply.value.json()['data']
        assert report['totalResponses'] == 1
        reads.append({t['taskGroup']: t['distribution'] for t in report['tasksInfo']})
        print('Report', reads[-1], flush=True)
        expect(author.locator('app-cardsort-task-info')).to_have_count(2)
    assert boards == [{'values': [], 'Покупки': ['Заказ', 'Чек'], 'Помощь': ['Чат']}] * 2
    assert reads == [{g['name']: [[1, 1, 0], [0, 0, 1]] for g in groups}] * 2
    print('PASS rapid next, submit and two reads', flush=True)


def keyboard(session, backend):
    import test_survey_edit as api

    api.BASE = backend
    token = api.author()
    cards = dict(type=2, name='Карточки', question='Разложите карточки', tree='{}',
                 true_route=[], true_answer='', answer_variants=[], card_sort_type=2,
                 card_sort_values=['Чек', 'Чат'], card_sort_categories=['Покупки', 'Помощь'])
    tree = dict(cards, type=3, name='Меню', question='Где заказ?',
                tree=json.dumps({'Покупки': {'Заказы': {}}, 'Помощь': {}}),
                true_route=['Покупки', 'Заказы'], card_sort_values=[], card_sort_categories=[])
    study = dict(name='Клавиатура', description='Тест', date_created='2026-01-01',
                 task_groups=[dict(name='Меню', tasks=[tree, cards])])
    code = api.call('/survey', study, token)[1]['data']
    report = '/analytics/my/' + code
    assert api.call(report, token=token)[1]['data']['totalResponses'] == 0
    page = session()

    def tab_to(target):
        expect(target).to_be_visible(timeout=12000)
        for _ in range(20):
            if target.evaluate('(el) => el === document.activeElement'):
                return
            page.keyboard.press('Tab')
        raise AssertionError(page.locator('body').aria_snapshot())

    tab_to(page.get_by_placeholder('Введите код исследования'))
    page.keyboard.type(code)
    tab_to(button(page, 'Найти исследование'))
    page.keyboard.press('Enter')
    menu = page.locator('app-tree-edit')
    parent = menu.get_by_role('treeitem', name='Покупки', exact=True)
    leaf = menu.get_by_role('treeitem', name='Заказы', exact=True)
    tab_to(parent)
    page.keyboard.press('Enter')
    tab_to(leaf)
    page.keyboard.press('Space')
    tab_to(button(menu, 'Я бы нашел это здесь'))
    page.keyboard.press('Enter')
    expect(menu.get_by_role('status')).to_contain_text('Выбрано — Заказы')
    expect(leaf).to_be_focused()
    print('PASS keyboard tree, confirmation and focus', flush=True)
    board = page.locator('app-board')
    expect(board.locator('.values-column .val')).to_have_count(2)
    expect(board.locator('.item .val')).to_have_count(0)
    controls = board.locator('button, input, select, [tabindex="0"], a[href]').count()
    print('Card controls reachable by Tab:', controls, flush=True)
    # Exercise the skip path. Sending an empty board is not a completed sort.
    tab_to(button(page, 'Завершить и сохранить'))
    with page.expect_response(lambda r: '/survey/response/' in r.url and r.request.method == 'POST') as resp:
        page.keyboard.press('Enter')
    assert resp.value.ok
    answers = resp.value.request.post_data_json['answer_groups'][0]['answers']
    assert answers[0]['click_trace'] == ['Покупки', 'Заказы'], answers
    assert all(not c['values'] for c in json.loads(answers[1]['board'])['columns'][1:])
    expect(page.get_by_text('Спасибо за участие в исследовании!', exact=True)).to_be_visible()
    result = api.call(report, token=token)[1]['data']
    assert result['totalResponses'] == 1
    tasks = {t['taskType']: t for t in result['tasksInfo']}
    assert tasks[3]['directSuccessPercent'] == 100
    assert tasks[2]['distribution'] == [[0, 0], [0, 0]]
    assert not tasks[2]['dendrogramData']['icoord']
    print('PASS keyboard submit, route and empty sort', flush=True)


def same_label(author, tree, session):
    target = ['Покупки', 'Заказы']
    expect(tree).to_contain_text('Покупки -> Заказы')
    tree.get_by_role('treeitem', name='Помощь', exact=True).click(position={'x': 8, 'y': 18})
    marks = tree.locator('button:has([svgicon=check_icon])')
    expect(marks).to_have_count(2)
    print('Editor check colours', marks.evaluate_all(
        'nodes => nodes.map(n => getComputedStyle(n).color)'), flush=True)
    posts = []
    author.on('request', lambda req: posts.append(req.post_data_json) if req.method == 'POST' else None)
    button(author, 'Завершить и сохранить').press('Enter')
    print('state',author.locator('body').inner_text()[-440:],flush=True)
    expect(author.locator('mat-row')).to_have_count(1, timeout=15000)
    task = posts[0]['task_groups'][0]['tasks'][0]
    print('Author', task['true_route'], task['tree'], flush=True)
    assert task['true_route'] == target
    study = author.locator('mat-row').filter(has_text='Новое исследование')
    study.locator('button:has([svgicon=share])').click()
    code = author.evaluate('navigator.clipboard.readText()')
    traces = []
    for case in ('direct', 'other', 'return', 'skip'):
        guest = session()
        guest.get_by_placeholder('Введите код исследования').fill(code)
        button(guest, 'Найти исследование').click()
        menu = guest.locator('app-tree-edit')
        expect(menu).to_be_visible(timeout=15000)
        if case == 'return':
            # Click the open top level again to return to the root.
            for _ in range(2):
                menu.get_by_role('treeitem', name='Помощь', exact=True).click()
        if case != 'skip':
            branch = 'Помощь' if case == 'other' else 'Покупки'
            menu.get_by_role('treeitem', name=branch, exact=True).click()
            menu.get_by_role('treeitem', name='Заказы', exact=True).click()
            button(menu, 'Я бы нашел это здесь').click()
            expect(menu.get_by_role('status')).to_contain_text('Выбрано — Заказы')
        else:
            print('Skip screen', guest.locator('app-survey-response').count(),
                  guest.locator('body').inner_text()[:350], flush=True)
        with guest.expect_response(lambda r: '/survey/response/' in r.url and
                                   r.request.method == 'POST') as reply:
            button(guest, 'Завершить и сохранить').click()
        assert reply.value.ok
        sent = reply.value.request.post_data_json
        traces.append(sent['answer_groups'][0]['answers'][0]['click_trace'])
        print(case, traces[-1], flush=True)
        guest.context.close()

    reads = []
    for i in range(2):
        if i:
            author.go_back(timeout=60000)
        else:
            author.reload(timeout=60000)
        expect(study.locator('mat-cell').nth(1)).to_have_text('4')
        with author.expect_response(lambda r: '/analytics/my/' in r.url and
                                    r.request.method == 'GET') as reply:
            study.locator('a[href*="/analytics/"]').click()
        data = reply.value.json()['data']
        info = data['tasksInfo'][0]
        assert data['totalResponses'] == 4 and info['trueRoute'] == target
        reads.append([info[k] for k in ('totalRoutes', 'directSuccessPercent',
                      'indirectSuccessPercent', 'failPercent', 'directnessPercent')])
        print('Report', reads[-1], flush=True)
        expect(author.locator('#report')).to_contain_text('Поиск в дереве навигации')
        expect(author.locator('#report')).to_contain_text('Ожидаемый ответ: Покупки -> Заказы')
        charts = author.locator('app-tree-task-info app-semi-circle-chart')
        expect(charts.first.locator('svg').first).to_be_visible(timeout=12000)
        print('Charts', charts.all_inner_texts()[:2], flush=True)
    assert reads[0] == reads[1]
    Path(os.environ['IA_TRACE_FILE']).write_text(json.dumps([task['tree'], target, traces, reads]))


def sheet_bytes(rows):
    from io import BytesIO
    from openpyxl import Workbook
    output = BytesIO()
    book = Workbook()
    for row in rows:
        book.active.append(row)
    book.save(output)
    return output.getvalue()


def upload(form, name, data, invalid=False):
    form.locator('input[type=file]').set_input_files({
        'name': name, 'mimeType': 'application/octet-stream', 'buffer': data})
    if invalid:
        expect(form.get_by_role('alert')).to_contain_text(name)


def tree_files(tree):
    upload(tree, 'menu.xlsx', sheet_bytes([['Каталог'], [None, 'Техника'], [None, None, 'Ёлки']]))
    for name in ['Каталог', 'Техника']:
        tree.get_by_role('treeitem', name=name, exact=True).click(position={'x': 8, 'y': 18})
    leaf = tree.get_by_role('treeitem', name='Ёлки')
    expect(leaf).to_be_visible()
    for name, content in [('empty.json', b''), ('broken.json', b'{'), ('array.json', b'[]'),
                          ('wrong.txt', b'{}'), ('gap.xlsx', sheet_bytes([['A'], [None, None, 'B']])),
                          ('repeat.xlsx', sheet_bytes([['A'], ['A']]))]:
        upload(tree, name, content, True)
        expect(leaf).to_be_visible()
    print('PASS tree XLSX, malformed JSON, wrong type, level gap, siblings and retained tree', flush=True)


def card_files(cards):
    upload(cards, 'cards.csv', 'Карточки,Категории\nКнига,Чтение\n'.encode())
    expect(cards.get_by_text('Книга', exact=True)).to_be_visible()
    upload(cards, 'cards.xlsx', sheet_bytes([['Карточки', 'Категории'], ['Чек', 'Покупки'],
                                             ['Заказ', 'Помощь'], ['Чат']]))
    for name in ['Чек', 'Заказ', 'Чат', 'Покупки', 'Помощь']:
        expect(cards.get_by_text(name, exact=True)).to_be_visible()
    for name, data in [('empty.xlsx', b''), ('invalid.xlsx', b'not a workbook'),
                       ('wrong.json', b'{}'), ('empty.csv', b'cards,categories'),
                       ('columns.xlsx', sheet_bytes([['a', 'b'], ['x', 'y', 'z']]))]:
        upload(cards, name, data, True)
        expect(cards.locator('app-conditional-input')).to_have_count(5)
    print('PASS cards CSV and XLSX, 3 cards / 2 categories retained after errors', flush=True)


def downloads(author):
    import fitz
    from openpyxl import load_workbook
    with author.expect_download(timeout=60000) as event:
        button(author, 'Выгрузить ответы').click()
    with event.value.path().open('rb') as stream:
        book = load_workbook(stream)
    rows = [list(s.values)[1] for s in book.worksheets]
    assert len(rows) == 2 and rows[0][0] == rows[1][0]
    route = next(r for r in rows if r[5])
    assert json.loads(route[5]) == ['Покупки', 'Заказы']
    columns = json.loads(next(r for r in rows if not r[5])[1])['columns']
    assert sorted(columns[1]['values']) == ['Заказ', 'Чек'] and columns[2]['values'] == ['Чат']
    print('PASS Angular XLSX linked response and placements', flush=True)
    with author.expect_download(timeout=90000) as event:
        button(author, 'Сохранить отчет').click()
    with fitz.open(stream=event.value.path().read_bytes(), filetype='pdf') as pdf:
        assert len(pdf) == 1 and pdf[0].get_images()
        pix = pdf[0].get_pixmap(matrix=fitz.Matrix(0.2, 0.2))
        assert min(pix.samples) < 150
        if os.getenv('IA_PREVIEW_DIR'):
            # Create a new preview only on explicit request. Never replace a file.
            preview = Path(os.environ['IA_PREVIEW_DIR']) / 'synthetic-report.png'
            with preview.open('xb') as stream:
                stream.write(pix.tobytes('png'))
        print('PASS PDF page and raster', pix.width, pix.height, flush=True)


def run(browser, backend):
    def local(route):
        req = route.request
        url = urlsplit(req.url)
        if req.url.startswith(API + '/'):
            return route.continue_(url=backend + req.url[len(API):])
        if not req.url.startswith(WEB + '/'):
            return route.abort()
        path = (DIST / url.path.lstrip('/')).resolve()
        if not path.is_relative_to(DIST):
            return route.abort()
        if req.resource_type == 'document':
            path = DIST / 'index.html'
        if not path.is_file():
            return route.fulfill(status=404, body='Missing asset')
        return route.fulfill(path=path)

    errors = []

    def session(touch=False, ua=None, width=None):
        size = {'width': 390, 'height': 844} if touch else {'width': 1580, 'height': 1300}
        if width:
            size['width'] = width
        ctx = browser.new_context(user_agent=ua, locale='ru-RU', viewport=size,
                                  is_mobile=touch, has_touch=touch,
                                  permissions=[] if browser.browser_type.name=='webkit' else ['clipboard-read', 'clipboard-write'],
                                  service_workers='allow' if os.getenv('IA_STUDIO') else 'block')
        ctx.route('**/*', local)
        page = ctx.new_page()
        page.set_default_timeout(12000)
        page.on('pageerror', lambda error: errors.append(str(error)[:200]))
        page.goto(WEB + '/login', timeout=60000, wait_until='domcontentloaded')
        return page

    if os.getenv('IA_STUDIO') == 'print':
        from studio_print_check import check_ui
        check_ui(session, browser.browser_type.name)
        assert not errors, errors
        return
    if os.getenv('IA_STUDIO') == '120':
        from studio_120 import browser_check
        browser_check(session, Path.cwd() / 'synthetic.json')
        assert not errors, errors
        return
    if os.getenv('IA_STUDIO'):
        from studio_journey import check
        check(session, backend, button, errors)
        return
    if os.getenv('IA_LARGE'):
        from large_report import inspect_ui
        inspect_ui(session(), button, Path(os.environ['IA_LARGE']))
        assert not errors, errors
        return

    if os.getenv('IA_KEYBOARD') == '1':
        keyboard(session, backend)
        assert not errors, errors
        return

    if os.getenv('IA_RAPID') in ('1', 'touch'):
        rapid(session, backend)
        assert not errors, errors
        return

    author = session()
    author.get_by_text('Зарегистрироваться', exact=True).click()
    form = author.locator('app-register')
    form.get_by_placeholder('Эл. почта').fill(uuid4().hex + '@example.invalid')
    form.get_by_placeholder('Пароль').fill(uuid4().hex)
    form.get_by_placeholder('Имя пользователя').fill('Тестовый автор')
    button(form, 'Подтвердить').click()
    dashboard = author.locator('app-profile')
    expect(dashboard.locator('mat-table')).to_be_visible()
    expect(dashboard.locator('mat-row')).to_have_count(0)
    button(dashboard, 'Классический редактор').click()
    print('PASS registration and dashboard', flush=True)
    button(author, 'Добавить раздел').click()
    group = author.locator('#page-0')
    audit = bool(os.getenv('IA_TRACE_FILE'))
    labels = ['Поиск в дереве навигации']
    if not audit:
        labels.append('Карточная сортировка')
    for label in labels:
        drag(author, author.locator('#task-types-list').get_by_text(label, exact=True), group)
        expect(group.get_by_text(label, exact=True)).to_be_visible()

    forms = author.locator('app-new-task-form')
    tree = forms.filter(has=author.locator('app-new-tree-task'))
    tree.locator('[name=inputQuestion]').fill('Где найти заказ?')
    files = os.getenv('IA_FILES') == '1'
    if files:
        tree_files(tree)
    tree.locator('input[type=file]').set_input_files({
        'name': 'menu.json', 'mimeType': 'application/json',
        'buffer': json.dumps({'Покупки': {'Заказы': {}}, 'Помощь': {'Заказы': {}} if audit else {}}).encode()
    })
    tree.get_by_role('treeitem', name='Покупки', exact=True).click(position={'x': 8, 'y': 18})
    leaf = tree.locator('mat-tree-node').filter(has_text='Заказы')
    leaf.locator('button:has([svgicon=check_icon])').click()

    expect(tree.locator('app-new-tree-task')).to_contain_text('Ожидаемый ответ: Покупки -> Заказы')
    if audit:
        same_label(author, tree, session)
        assert not errors, errors
        return

    cards = forms.filter(has=author.locator('app-new-cardsort-task'))
    cards.locator('[name=inputQuestion]').fill('Разложите карточки')
    cards.locator('mat-select').first.click()
    author.get_by_role('option', name='закрытый', exact=True).click()
    if files:
        card_files(cards)
    else:
        for label, values in [('Карточки', ['Чек', 'Заказ', 'Чат']),
                              ('Категории', ['Покупки', 'Помощь'])]:
            tile = cards.locator('mat-grid-tile').filter(has_text=label)
            for name in values:
                tile.locator('mat-grid-tile-header button').click()
                field = tile.locator('app-conditional-input').last
                field.locator('button').click()
                field.locator('input').fill(name)
                field.locator('input').press('Enter')
                expect(field).to_contain_text(name)

    settings = os.getenv('IA_SETTINGS') == '1'
    if settings:
        author.locator('[data-testid=devices]').click()
        author.get_by_role('option', name='Телефон').click()
        author.keyboard.press('Escape')
        author.locator('[data-testid=card-layout]').click()
        author.get_by_role('option', name='По одной').click()

    button(author, 'Завершить и сохранить').click()
    study = author.locator('mat-row').filter(has_text='Новое исследование')
    expect(study.locator('mat-cell').nth(1)).to_have_text('0')
    study.locator('button:has([svgicon=share])').click()
    code = author.evaluate('navigator.clipboard.readText()')
    assert code.strip()
    if settings:
        def reopen(layout):
            study.locator('a[href*="/edit-survey/"]').click()
            expect(author.locator('[data-testid=devices]')).to_contain_text('Планшет')
            expect(author.locator('[data-testid=devices]')).not_to_contain_text('Телефон')
            expect(author.locator('[data-testid=card-layout]')).to_contain_text(layout)

        def enter(width, ua, blocked):
            p = session(width=width, ua=ua)
            p.get_by_placeholder('Введите код исследования').fill(code)
            with p.expect_response(lambda r: r.url.endswith('/survey/' + code)) as form:
                button(p, 'Найти исследование').click()
            if blocked:
                expect(p.get_by_text('Откройте исследование на другом устройстве')).to_be_visible()
                assert 'data' not in form.value.json()
                expect(p.locator('app-task-group')).to_have_count(0)
            else:
                expect(p.locator('app-sorting-panel')).to_be_visible()
                expect(p.locator('[data-testid=card-layout]')).to_have_count(0)
            return p

        reopen('По одной')
        enter(360, 'Mozilla/5.0 (iPhone) Mobile', True)
        enter(390, 'Mozilla/5.0 (Linux; Android 14) Mobile', True)
        tablet = enter(820, 'Mozilla/5.0 (iPad) Mobile', False)
        button(tablet.locator('.deck'), 'Помощь').click()
        expect(tablet.locator('.deck h2')).to_have_text('Заказ')
        author.locator('[data-testid=card-layout]').click()
        author.get_by_role('option', name='Список с выбором группы').click()
        button(author, 'Завершить и сохранить').click()
        reopen('Список с выбором группы')
        desktop = enter(1360, 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)', False)
        rows = desktop.locator('.card-row select')
        expect(rows).to_have_count(3)
        for i in range(3):
            rows.nth(i).select_option('1' if i < 2 else '2')
        with desktop.expect_response(lambda r: '/survey/response/' in r.url and r.request.method == 'POST') as sent:
            button(desktop, 'Завершить и сохранить').click()
        assert sent.value.ok, sent.value.status
        payload = sent.value.request.post_data_json
        columns = json.loads(payload['answer_groups'][0]['answers'][1]['board'])['columns']
        assert [col['values'] for col in columns] == [[], ['Чек', 'Заказ'], ['Чат']]
        assert desktop.request.post(backend + '/survey/response/' + code, data=payload,
                                    headers={'X-IA-Device': 'phone'}).status == 403
        assert not errors, errors
        print('PASS settings create, edit, two reads, 360/390/820/1360, board payload, rejected POST')
        return
    study.locator('a[href*="/analytics/"]').click()
    expect(author.get_by_text('Пока нет прохождений.', exact=False)).to_be_visible()
    expect(author.locator('#report app-task-info')).to_have_count(0)
    print('PASS create, copy invitation and empty report', flush=True)

    guest = session()
    guest.get_by_placeholder('Введите код исследования').fill(code)
    with guest.expect_response(lambda r: r.url.endswith('/survey/' + code)) as form_response:
        button(guest, 'Найти исследование').click()
    for group in form_response.value.json()['data']['task_groups']:
        for task in group['tasks']:
            assert 'true_route' not in task and 'true_answer' not in task
    menu = guest.locator('app-tree-edit')
    menu.get_by_text('Покупки', exact=True).click()
    menu.get_by_text('Заказы', exact=True).click()
    button(menu, 'Я бы нашел это здесь').click()
    expect(menu.get_by_role('status')).to_contain_text('Выбрано — Заказы')
    board = guest.locator('app-board')
    for name, category in [('Чек', 'Покупки'), ('Заказ', 'Покупки'), ('Чат', 'Помощь')]:
        col = board.locator('.item').filter(has_text=category).locator('app-column')
        drag(guest, board.get_by_text(name, exact=True), col.locator('.lst-vals'))
        expect(col.get_by_text(name, exact=True)).to_be_visible()
    expect(board.locator('.values-column .val')).to_have_count(0)
    with guest.expect_response(lambda r: '/survey/response/' in r.url and r.request.method == 'POST') as resp:
        button(guest, 'Завершить и сохранить').click()

    assert resp.value.ok
    expect(guest.get_by_text('Спасибо за участие в исследовании!', exact=True)).to_be_visible()
    print('PASS anonymous route and card submission', flush=True)

    for _ in range(2):
        author.go_back(timeout=60000)
        expect(study.locator('mat-cell').nth(1)).to_have_text('1')
        with author.expect_response(lambda r: '/analytics/my/' in r.url and r.request.method == 'GET') as reply:
            study.locator('a[href*="/analytics/"]').click()
        report = reply.value.json()['data']
        assert report['totalResponses'] == 1
        tasks = {t['taskType']: t for t in report['tasksInfo']}
        assert tasks[3]['directSuccessPercent'] == 100 and tasks[3]['totalRoutes'] == 1
        assert tasks[2]['distribution'] == [[1, 1, 0], [0, 0, 1]], tasks[2]
        expect(author.locator('#report')).to_contain_text('Поиск в дереве навигации')
        expect(author.locator('#report')).to_contain_text('Ожидаемый ответ: Покупки -> Заказы')
        expect(author.locator('app-heatmap svg').first).to_be_visible()
        expect(author.locator('app-dendrogram svg').first).to_be_visible()
    if files:
        downloads(author)
    author.go_back(timeout=60000)
    study.locator('a[href*="/edit-survey/"]').click()
    expect(author.locator('app-new-tree-task')).to_contain_text('Ожидаемый ответ: Покупки -> Заказы')
    author.go_back(timeout=60000)
    study.locator('button:has([svgicon=duplicate])').click()
    expect(author.locator('mat-row')).to_have_count(2, timeout=12000)
    print('PASS participant view, author editing view and copy', flush=True)
    assert not errors, errors
    print('PASS two report reads, one response, visible charts', flush=True)


if __name__ == '__main__':
    assert (DIST / 'index.html').is_file(), 'Build the Angular application first'
    if len(sys.argv) != 2 or not re.fullmatch(r'http://127\.0\.0\.1:[0-9]+', sys.argv[1]):
        raise SystemExit('Use run_disposable_pg.py --browser')
    with sync_playwright() as pw:
        if os.getenv('IA_STUDIO')=='print' and os.getenv('IA_WEBKIT'):
            with_context = pw.webkit.launch(executable_path=pw.webkit.executable_path)
            try:
                run(with_context,sys.argv[1])
            finally:
                with_context.close()
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROME'))
        try:
            run(browser, sys.argv[1])
        finally:
            browser.close()
