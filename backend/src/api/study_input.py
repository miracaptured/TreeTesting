"""Validate incoming forms before persistence. Historical read models stay unchanged."""
import json

from pydantic import StrictStr, root_validator
from models.service import SurveySchema, TaskGroupSchema, TaskSchema


def branch(pairs):
    result = {}
    for key, child in pairs:
        if not key.strip() or key in result:
            raise ValueError('Проверьте пустые и повторяющиеся названия внутри одной ветки.')
        if child is not None and not isinstance(child, dict):
            raise ValueError('У пункта дерева должен быть объект с дочерними пунктами или null.')
        result[key] = child
    return result


class TaskInput(TaskSchema):
    true_route: list[StrictStr]
    card_sort_values: list[StrictStr]
    card_sort_categories: list[StrictStr]

    @root_validator(skip_on_failure=True)
    def check_structure(cls, data):
        if data['type'] == 3:
            try:
                node = json.loads(data['tree'], object_pairs_hook=branch)
            except (json.JSONDecodeError, RecursionError) as exc:
                raise ValueError('Проверьте JSON дерева и глубину вложенности.') from exc
            if not isinstance(node, dict) or not node:
                raise ValueError('Добавьте в дерево хотя бы один пункт.')
            for part in data['true_route']:
                if not node or part not in node:
                    raise ValueError('Ожидаемый ответ отсутствует в дереве.')
                node = node[part]
            if not data['true_route'] or node:
                raise ValueError('Отметьте конечный пункт как ожидаемый ответ.')
        elif data['type'] == 2:
            cards = data['card_sort_values']
            categories = data['card_sort_categories']
            mode = data['card_sort_type']
            if mode not in (0, 1, 2):
                raise ValueError('Проверьте тип сортировки.')
            if not cards or (mode == 2 and not categories):
                raise ValueError('Добавьте карточки, а для закрытой сортировки также категории.')
            for labels in (cards, categories):
                if any(not label.strip() for label in labels) or len(set(labels)) != len(labels):
                    raise ValueError('Проверьте пустые и повторяющиеся названия карточек или категорий.')
        elif data['type'] not in (0, 1):
            raise ValueError('Неизвестный тип задания.')
        return data


class GroupInput(TaskGroupSchema):
    tasks: list[TaskInput]


class StudyInput(SurveySchema):
    task_groups: list[GroupInput]

    @root_validator(skip_on_failure=True)
    def check_groups(cls, data):
        names = [group.name for group in data['task_groups']]
        if len(set(names)) != len(names):
            raise ValueError('Названия разделов должны различаться.')
        return data


class StudyUpdate(StudyInput):
    survey_id: str
