"""Permission contracts. Only called by the fresh cluster runner."""
import json
import os
from io import BytesIO
from urllib import request, error
from uuid import uuid4
from zipfile import ZipFile


def check(api):
    if os.getenv('IA_DISPOSABLE_DB') != '1' or not api.BASE.startswith('http://127.0.0.1:'):
        raise RuntimeError('Use run_disposable_pg.py --privacy')
    if not __debug__:
        raise RuntimeError('Assertions required')

    def account():
        form = dict(username=uuid4().hex + '@example.invalid', password=uuid4().hex, name='Автор')
        for path in ['/register', '/login']:
            status, result = api.call(path, form, form=True)
            assert status == 200
            assert set(result['user']) <= {'username', 'user_id', 'email'}
        return result['creds']['access_token']

    a, b = account(), account()
    assert api.call('/config')[0] == 404
    task = dict(type=3, name='Поиск', question='Где заказ?', tree='{"A":{"B":{}}}',
                true_route=['A', 'B'], true_answer='private-marker', answer_variants=[],
                card_sort_categories=[], card_sort_values=[], card_sort_type=2)
    study = dict(name='Тест A', description='Служебная заметка', date_created='2026-01-01',
                 task_groups=[dict(name='Меню', tasks=[task])])
    status, created = api.call('/survey', study, a)
    assert status == 200
    sid = created['data']
    public = '/survey/' + sid
    private = public + '/author'
    report = '/analytics/my/' + sid
    answers = public + '/answers'
    submit = '/survey/response/' + sid

    def raw(path, token, method='GET'):
        headers = {'Authorization': 'Bearer ' + token} if token else {}
        req = request.Request(api.BASE + path, headers=headers, method=method)
        try:
            with request.build_opener(request.ProxyHandler({})).open(req, timeout=15) as resp:
                return resp.status, resp.read()
        except error.HTTPError as exc:
            return exc.code, exc.read()

    def owned():
        status, value = api.call(private, token=a)
        assert status == 200
        return value['data']

    original = owned()
    assert original['task_groups'][0]['tasks'][0]['true_route'] == ['A', 'B']
    for role in [None, b, a]:
        status, view = api.call(public, token=role)
        assert status == 200
        view = view['data']
        assert set(view) == {'survey_id', 'task_groups'}
        group = view['task_groups'][0]
        assert set(group) == {'name', 'tasks'}
        assert set(group['tasks'][0]) == {
            'type', 'name', 'question', 'answer_variants', 'tree',
            'card_sort_values', 'card_sort_categories', 'card_sort_type'}
        assert group['tasks'][0]['tree'] == task['tree']
    for role, expected in [(None, 401), (b, 404)]:
        assert api.call(public, dict(original, name='Изменено'), role)[0] == expected
        assert owned() == original
    assert api.call(public, original, a)[0] == 200
    print('PASS user fields, participant data, owner editing and denied edits')

    answer = dict(task_id=0, answer_group='Меню', click_trace=['A', 'B'], text='', board='')
    response = dict(survey_id=sid, date_created='2026-01-01', time_spent_seconds=12,
                    answer_groups=[dict(name='Меню', answers=[answer], time_spent_seconds=12)])
    assert api.call(submit, dict(response, survey_id='different'))[0] == 400
    assert api.call(submit, response)[0] == 200
    for role, expected in [(None, 401), (b, 404)]:
        for path in [private, report, answers, submit + '/file']:
            status, body = raw(path, role)
            assert status == expected and set(json.loads(body)) == {'detail'}, path
        assert raw(public, role, 'DELETE')[0] == expected
        assert owned() == original
    assert api.call('/analytics/my', token=b)[1]['data'] == []
    assert api.call('/analytics/my')[0] == 401
    assert api.call(report, token=a)[1]['data']['totalResponses'] == 1
    assert api.call(answers, token=a)[0] == 200
    status, content = raw(submit + '/file', a)
    assert status == 200
    with ZipFile(BytesIO(content)) as workbook:
        assert b'A,B' in workbook.read('xl/sharedStrings.xml')
    print('PASS anonymous submission, isolated list, report, answers and workbook')
    assert raw(public, a, 'DELETE')[0] == 200
    assert api.call(private, token=a)[0] == 404
    print('PASS owner-only deletion of the synthetic study')
