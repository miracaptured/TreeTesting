"""Integration checks for a disposable local API with a fresh PostgreSQL DB."""
import json
import os
import unittest
from urllib import request, parse, error
from uuid import uuid4

BASE = 'http://127.0.0.1:8000'


def call(path, body=None, token=None, form=False):
    data = None
    headers = {}
    if body is not None:
        if form:
            data = parse.urlencode(body).encode()
        else:
            data = json.dumps(body).encode()
            headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = request.Request(BASE + path, data=data, headers=headers)
    try:
        response = request.build_opener(request.ProxyHandler({})).open(req, timeout=10)
    except error.HTTPError as exc:
        return exc.code, None
    with response:
        return response.status, json.load(response)


def author():
    _, result = call('/register', dict(username=f'{uuid4().hex}@example.invalid',
                                       password=uuid4().hex, name='Автор' + uuid4().hex[:8]), form=True)
    return result['creds']['access_token']


@unittest.skipUnless(os.getenv('IA_DISPOSABLE_DB') == '1', 'Requires an isolated test API')
class SurveyTests(unittest.TestCase):
    def test_edit_and_report(self):
        token = author()
        task = dict(type=3, name='Каталог', question='Где найти заказ?', tree='{"A":{"B":{}}}',
                    true_route=['A', 'B'], true_answer='', answer_variants=[],
                    card_sort_categories=[], card_sort_values=[], card_sort_type=2)
        survey = dict(name='Тест', description='Тест', date_created='2026-01-01',
                      task_groups=[dict(name='Раздел', tasks=[task])])
        status, result = call('/survey', survey, token)
        self.assertEqual(status, 200)
        sid = survey['survey_id'] = result['data']
        path = '/survey/' + sid
        report = '/analytics/my/' + sid
        self.assertEqual(call(report, token=token)[1]['data']['totalResponses'], 0)
        task['question'] = 'Как проверить статус заказа?'
        self.assertEqual(call(path, survey, author())[0], 404)
        self.assertEqual(call(path + 'x', survey, token)[0], 400)
        self.assertEqual(call(path, survey, token)[0], 200)

        def question():
            return call(path)[1]['data']['task_groups'][0]['tasks'][0]['question']

        self.assertEqual(question(), task['question'])
        survey['task_groups'][0]['name'] = 'Меню'
        self.assertEqual(call(path, survey, token)[0], 200)
        self.assertEqual(question(), task['question'])
        answer = dict(task_id=0, answer_group='Меню', click_trace=[], text='', board='{"columns":[]}')
        response = dict(survey_id=sid, date_created='2026-01-01', time_spent_seconds=5,
                        answer_groups=[dict(name='Меню', answers=[answer], time_spent_seconds=5)])
        self.assertEqual(call('/survey/response/' + sid, response, token)[0], 200)
        self.assertEqual(call(report, token=token)[1]['data']['tasksInfo'][0]['totalRoutes'], 0)
        before = question()
        task['question'] = 'Другой вопрос'
        self.assertEqual(call(path, survey, token)[0], 409)
        self.assertEqual(question(), before)


if __name__ == '__main__':
    unittest.main()
