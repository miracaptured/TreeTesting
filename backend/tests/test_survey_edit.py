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
    def test_studio(self):
        token, outsider = author(), author()
        quiz = dict(uid='q2', i=2, enabled=True, q='Что покупали?', pins=['Чай'],
                    rich=dict(sub='За месяц',body='<b>Товары</b>'),
                    inputs=dict(q2='Что покупали?', options='Чай\nКофе\nСок', pickMode='multi',
                                minPick='2',maxPick='2',otherOpt=True,noneOpt=True,optional=False,
                                shuffle=True,carry='yes',follow='Что чаще?',answerStyle='list',correct=''))
        cards = dict(uid='q3',i=1,enabled=True,q='Группы',rich=dict(sub='',body=''),
                     inputs=dict(q1='Группы',cards='Чай\nСок',groups='Напитки',kind='hybrid',layoutPick='2'))
        doc = dict(name='Каталог',description='',devices=['phone'],published=True,rules={},
                   groups=[dict(sid='q1',name='Раздел',desc='',tasks=[quiz,cards])])
        status, saved = call('/studio/create',dict(doc=doc),token)
        self.assertEqual(status,200)
        root = '/studio/'+saved['id']
        for route in ('/report','/author'):
            self.assertEqual(call(root+route,token=outsider)[0],404)
            self.assertIn(call(root+route)[0],(401,403))
        def step():
            return call(root+'/step',data)
        data = dict(attempt=uuid4().hex,answers=[])
        self.assertEqual(step()[1],dict(blocked=['phone']))
        doc['devices'] = ['desktop','phone','tablet']
        update = dict(doc=doc,version=saved['version'])
        self.assertEqual(call(root+'/save',update,outsider)[0],404)
        self.assertEqual(call(root+'/save',update,token)[0],200)
        self.assertEqual(call(root+'/save',update,token)[0],409)
        first = step()[1]
        self.assertTrue({'correct','follow','carry','rules'}.isdisjoint(first['task']))
        data['version'] = first['version']
        main = dict(uid='q2',step='q2',seconds=3,skip=False,order=first['task']['opts'],answer=['Чай'])
        data['answers'].append(main)
        self.assertEqual(step()[0],422)
        main['answer'] = ['Чай','Кофе']
        self.assertEqual(step()[1]['task']['opts'],['Чай','Кофе'])
        data['answers'].append(dict(main,step='follow',order=['Чай','Кофе'],answer='Чай'))
        self.assertEqual(step()[1]['task']['layout'],'2')
        self.assertEqual(call(root+'/report',token=token)[1]['submissions'],[])
        data['answers'].append(dict(uid='q3',step='q3',seconds=4,skip=False,
                                    cats=['Напитки','Моё'],answer=['Напитки','Моё']))
        for _ in range(2):
            self.assertEqual(step()[1],dict(done=True))
        report = call(root+'/report',token=token)[1]
        self.assertEqual(len(report['submissions']),1)
        self.assertEqual(len(report['submissions'][0]['answers']),3)
        self.assertEqual(call(root+'/save',dict(doc=doc,version=first['version']),token)[0],409)
        copy = call(root+'/copy',{},token)[1]['id']
        self.assertEqual(call('/studio/'+copy+'/step',data)[0],404)
        self.assertEqual(call('/studio/'+copy+'/report',token=token)[1]['submissions'],[])

    def test_device_and_layout_compatibility(self):
        token = author()
        task = dict(type=2, name='Покупки', question='Разложите карточки', tree='{}',
                    true_route=[], true_answer='', answer_variants=[], card_sort_type=2,
                    card_sort_values=['Чек', 'Заказ'], card_sort_categories=['Заказы', 'Сервис'])
        study = dict(name='Тест', description='Пример', date_created='2026-01-01',
                     task_groups=[dict(name='Раздел', tasks=[task])])
        for devices in [[], ['phone', 'phone'], ['watch']]:
            self.assertEqual(call('/survey', dict(study, allowed_devices=devices), token)[0], 422)
        task['card_layout'] = 'unknown'
        self.assertEqual(call('/survey', study, token)[0], 422)
        del task['card_layout']
        sid = call('/survey', study, token)[1]['data']
        path = '/survey/' + sid
        public = call(path)[1]['data']
        self.assertNotIn('card_layout', public['task_groups'][0]['tasks'][0])
        study.update(survey_id=sid, allowed_devices=['phone'])
        task['card_layout'] = 'list'
        self.assertEqual(call(path, study, token)[0], 200)
        del study['allowed_devices'], task['card_layout']
        self.assertEqual(call(path, study, token)[0], 200)
        self.assertEqual(call(path)[1], {'blocked': ['phone']})
        stored = call(path + '/author', token=token)[1]['data']
        self.assertEqual(stored['allowed_devices'], ['phone'])
        self.assertEqual(stored['task_groups'][0]['tasks'][0]['card_layout'], 'list')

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
