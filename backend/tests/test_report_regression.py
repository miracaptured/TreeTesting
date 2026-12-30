"""Regression checks for the report service. No live database or network."""
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy.engine import Engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
# Application imports construct an engine. Do not read deployment settings.
config = dict(DBNAME='test', DBUSER='test', DBPASSWORD='test',
              HOST='127.0.0.1', PORT='5432')
with patch.dict(os.environ, config), patch('dotenv.load_dotenv'):
    from services import analytics_service as analytics
    from models.db import Answer, Task


def board(*columns):
    return json.dumps({'columns': [dict(name=k, values=v) for k, v in columns]})


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(Engine, 'connect', side_effect=AssertionError('unexpected DB call')))
        self.task = Task('demo', 0, 'Задание', 'Раздел', 'Где искать?', 3, [], '',
                         '', ['Меню', 'Заказы'], [], ['А', 'Б', 'В'], 0)
        self.answers = []
        self.times = []
        self.enterContext(patch.object(analytics.answer_storage, 'get_answers_by_group', return_value=self.answers))
        self.enterContext(patch.object(analytics.answer_storage, 'get_answer_groups_by_task_group', return_value=self.times))

    def add(self, trace=None, data=''):
        self.answers.append(Answer('demo', str(len(self.answers)), 'Раздел', 0, '', trace, data))

    def tree(self):
        return analytics.get_tree_testing_task_info('demo', self.task).toJSON()

    def cards(self):
        self.task.type = 2
        return analytics.get_card_sort_task_info('demo', self.task).toJSON()

    def test_empty_tree_and_skipped(self):
        for trace in [None, []]:
            with self.subTest(trace=trace):
                if trace is not None:
                    self.add(trace)
                result = self.tree()
                for key in ['totalRoutes', 'directnessPercent', 'directSuccessPercent',
                            'indirectSuccessPercent', 'failPercent', 'treeGrade']:
                    self.assertEqual(result[key], 0)

    def test_directness_and_success_are_distinct(self):
        for path in [['Меню', 'Заказы'], ['Меню', 'Чат', 'Меню', 'Заказы'],
                     ['Меню', 'Чат'], ['Меню', 'Чат', 'Меню', 'Чат'], []]:
            self.add(path)
        self.times.extend([SimpleNamespace(time_spent_seconds=15)] * 4)
        result = self.tree()
        self.assertEqual(result['totalRoutes'], 4)
        self.assertEqual(result['directSuccessPercent'], 25)
        self.assertEqual(result['indirectSuccessPercent'], 25)
        self.assertEqual(result['failPercent'], 50)
        self.assertEqual(result['directnessPercent'], 50)
        self.assertEqual(result['percentTimeInside1Std'], 100)

    def test_empty_open_sort_in_whole_report(self):
        self.task.type = 2
        survey = SimpleNamespace(name='Пример', date_created='2026-01-01')
        with patch.object(analytics.survey_storage, 'get_survey', return_value=survey), \
             patch.object(analytics.task_storage, 'get_tasks_by_survey', return_value=[self.task]), \
             patch.object(analytics.response_storage, 'get_responses_by_survey', return_value=[]):
            report = analytics.get_analytics_report('demo').toJSON()
        self.assertEqual(report['totalResponses'], 0)
        task = report['tasksInfo'][0]
        self.assertEqual(task['distribution'], [])
        self.assertEqual(task['dendrogramData']['icoord'], [])
        json.dumps(report, allow_nan=False)

    def test_empty_closed_sort_preserves_categories(self):
        self.task.card_sort_type = 2
        self.task.card_sort_categories = ['Заказы', 'Чат']
        result = self.cards()
        self.assertEqual(result['distribution'], [[0, 0, 0], [0, 0, 0]])
        self.assertEqual(result['dendrogramData']['dcoord'], [])

    def test_one_card_still_has_counts(self):
        self.task.card_sort_values = ['А']
        self.add(data=board(('Осталось', []), ('Дом', ['А'])))
        result = self.cards()
        self.assertEqual(result['distribution'], [[1]])
        self.assertEqual(result['dendrogramData']['leaves'], [0])
        self.assertEqual(result['dendrogramData']['icoord'], [])

    def test_empty_board_encodings(self):
        for data in [None, '', board()]:
            with self.subTest(data=data):
                self.answers.clear()
                self.add(data=data)
                result = self.cards()
                self.assertEqual(result['categories'], [])
                self.assertEqual(result['matchTableData'], [[0] * 3] * 3)

    def test_empty_and_valid_boards_together(self):
        self.add(data=board())
        self.add(data=board(('Осталось', ['А', 'Б', 'В'])))
        self.add(data=board(('Осталось', ['В']), ('Дом', ['А', 'Б'])))
        result = self.cards()
        self.assertEqual(result['distribution'], [[1, 1, 0]])
        self.assertEqual(result['matchTableData'][0][1], 1)

    def test_distribution_and_pairs_across_modes(self):
        self.add(data=board(('Осталось', ['В']), ('Дом', ['А', 'Б']), ('Офис', [])))
        self.add(data=board(('Осталось', []), ('Дом', ['А']), ('Офис', ['Б', 'В'])))
        for mode, categories in [(0, []), (1, ['Дом']), (2, ['Дом', 'Офис'])]:
            with self.subTest(mode=mode):
                self.task.card_sort_type = mode
                self.task.card_sort_categories = categories
                result = self.cards()
                self.assertEqual(result['categories'], ['Дом', 'Офис'])
                self.assertEqual(result['distribution'], [[2, 1, 0], [0, 1, 1]])
                self.assertEqual(result['matchTableData'], [[2, 1, 0], [1, 2, 1], [0, 1, 1]])
                self.assertCountEqual(result['dendrogramData']['ivl'], ['А', 'Б', 'В'])
                self.assertEqual(len(result['dendrogramData']['icoord']), 2)
                json.dumps(result, allow_nan=False)

    # Characterization tests, not a decision on which metric should ship.
    def test_current_same_label_in_another_branch(self):
        self.task.tree = json.dumps({'Меню': {'Заказы': {}}, 'Другое': {'Заказы': {}}})
        self.add(['Другое', 'Заказы'])
        result = self.tree()
        self.assertEqual(result['directSuccessPercent'], 0)
        self.assertEqual(result['indirectSuccessPercent'], 100)
        self.assertEqual(result['failPercent'], 0)

    def test_current_percent_truncation_in_report_payload(self):
        for count, trace in [(54, ['Меню', 'Заказы']),
                             (37, ['Меню', 'Чат', 'Меню', 'Заказы']),
                             (14, ['Меню', 'Чат']),
                             (7, ['Меню', 'Заказы', 'Меню', 'Чат']),
                             (8, [])]:
            for _ in range(count):
                self.add(trace)
        valid = [a for a in self.answers if a.tree_trace]
        raw = analytics.get_trace_completion_percents(self.task, valid)
        for actual, count in zip(raw, [54, 37, 21]):
            self.assertAlmostEqual(actual, 100 * count / 112)
        self.assertAlmostEqual(sum(raw), 100)
        result = self.tree()
        self.assertEqual(result['totalRoutes'], 112)
        percentages = [result[k] for k in ('directSuccessPercent',
                                           'indirectSuccessPercent', 'failPercent')]
        self.assertEqual(percentages, [48, 33, 18])
        self.assertEqual(sum(percentages), 99)
        self.assertEqual(result['directnessPercent'], 60)
