"""Run with PYTHONPATH=backend/src python -m unittest discover -s backend/tests -p test_studio_flow.py."""
from unittest import TestCase
from fastapi import HTTPException
from api.studio_flow import replay
from api.studio_schema import check_rules


def answer(k, value):
    return dict(uid=k,step=k,skip=False,seconds=1,answer=value)


class Flow(TestCase):
    def setUp(self):
        self.plan = [dict(uid=f'q{i}', step=f'q{i}', i=3, group=i//2, sectionId=f'q{10+i//2}') for i in range(4)]
        self.rules = {'q0':dict(rules=[
            dict(src='q0',op='contains',value='ЧЕК',to='section-q11'),
            dict(src='q0',op='answered',to='end')],otherwise='next'),
            'q2':dict(rules=[],otherwise='next',gate=dict(src='q1',op='absent',value='чек'))}
        self.study = dict(plan=self.plan,doc=dict(rules=self.rules))

    def test_priority_and_unseen_source(self):
        check_rules(self.plan,self.rules)
        first = answer('q0','Нужен чек')
        task, _, log = replay(self.study,[first])
        self.assertEqual(task['uid'],'q3')
        self.assertEqual([x['status'] for x in log],['Ответили','Не показано','Не показано'])
        self.assertEqual(log[0]['to'],'q3')
        with self.assertRaises(HTTPException):
            replay(self.study,[first,answer('q1','А')])
        self.assertIsNone(replay(self.study,[answer('q0','А')])[0])
        self.rules['q0']['otherwise']='q0'
        with self.assertRaises(HTTPException):
            check_rules(self.plan,self.rules)

    def test_tree_path_and_returns(self):
        tree = [[0,'Покупки'],[1,'Заказы'],[0,'Помощь'],[1,'Заказы']]
        t = dict(uid='q1',step='q1',i=0,tree=tree,expected=['Покупки','Заказы'])
        study = dict(plan=[t],doc=dict(rules={}))
        events = []
        prev = []
        for path in [['Помощь'],['Помощь','Заказы'],['Помощь'],[],['Покупки'],t['expected']]:
            events.append({'op':'back' if len(path)<len(prev) else 'open','from':prev,'path':path})
            prev = path
            a = dict(answer('q1',path),matched=True,events=events+[dict(op='confirm',path=path)])
            if path:
                self.assertEqual(replay(study,[a])[1][0]['matched'],path==t['expected'])
        with self.assertRaises(HTTPException):
            replay(study,[dict(a,answer=['Помощь','Заказы'])])
