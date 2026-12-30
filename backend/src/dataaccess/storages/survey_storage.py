from dataaccess.dbsession import session_scope
from dataaccess.utils import Constants
from models.db import Survey, TaskGroup, Task, Answer, AnswerGroup, Response
from models.service import SurveyDbSchema, TaskSchemaWithAnswers, TaskGroupSchemaWithAnswers, SurveySchemaWithAnswers
from models.mapping.answer_mapper import convertToAnswerSchemaExtended
from models.mapping.task_mapper import convertToTaskSchemaWithAnswers, convertToTaskGroupSchemaWithAnswers
from models.mapping.survey_mapper import convertToSurveySchemaWithAnswers

def get_survey(survey_id: str) -> Survey:
    result = None
    with session_scope() as session:
        result = session.query(Survey).where(Survey.survey_id == survey_id).first()
    
    return result
    
def get_surveys_by_creator(creator_id: int) -> list[Survey]:
    result = []
    with session_scope() as session:
        result = session.query(Survey).where(Survey.creator_id == creator_id).all()

    return result

def add_survey(survey: Survey) -> Survey:
    with session_scope() as session:
        session.add(survey)

    return survey

def delete_survey(survey_id: str) -> str:
    with session_scope() as session:
        # delete answers
        session.query(Answer).where(Answer.survey_id == survey_id).delete()
        # delete answer groups
        responses_filter = session.query(Response).filter(Response.survey_id == survey_id)
        responses_subquery = responses_filter.with_entities(Response.response_id)
        session.query(AnswerGroup)\
            .filter(AnswerGroup.response_id.in_(responses_subquery)).delete()
        # delete responses
        responses_filter.delete()
        # delete tasks
        session.query(Task).where(Task.survey_id == survey_id).delete()
        # delete task groups
        session.query(TaskGroup).where(TaskGroup.survey_id == survey_id).delete()
        # delete survey
        session.query(Survey).where(Survey.survey_id == survey_id).delete()
    
    return survey_id

class SurveyEditConflict(Exception):
    pass


def update_survey(survey: SurveyDbSchema, creator_id: int):
    with session_scope() as session:
        stored = session.query(Survey).filter_by(
            survey_id=survey.survey_id, creator_id=creator_id
        ).with_for_update().one_or_none()
        if stored is None:
            return None
        if session.query(Response).filter_by(survey_id=survey.survey_id).first():
            raise SurveyEditConflict("У исследования уже есть ответы. Создайте новое исследование для изменений.")

        groups = session.query(TaskGroup).filter_by(
            survey_id=survey.survey_id
        ).order_by(TaskGroup.task_group_id).all()
        names = [group.name for group in survey.task_groups]
        if len(groups) != len(names) or len(set(names)) != len(names):
            raise SurveyEditConflict("Проверьте число разделов и уникальность их названий.")

        stored.name = survey.name
        stored.description = survey.description
        if 'allowed_devices' in survey.__fields_set__:
            stored.allowed_devices = survey.allowed_devices
        original_names = {group.task_group_name for group in groups}
        for group, incoming in zip(groups, survey.task_groups):
            old_name = group.task_group_name
            if incoming.name != old_name and incoming.name in original_names:
                raise SurveyEditConflict("Выберите свободное название раздела.")
            tasks = session.query(Task).filter_by(
                survey_id=survey.survey_id, task_group_name=old_name
            ).order_by(Task.task_id).all()
            if len(tasks) != len(incoming.tasks):
                raise SurveyEditConflict("Состав заданий изменился. Откройте исследование заново.")
            group.task_group_name = incoming.name
            for task, edited in zip(tasks, incoming.tasks):
                task.task_group_name = incoming.name
                task.question = edited.question
                task.name = edited.name
                if task.type == 2 and 'card_layout' in edited.__fields_set__:
                    task.card_layout = edited.card_layout

    return survey.survey_id


def get_survey_with_answers(survey_id: str) -> SurveySchemaWithAnswers:
    with session_scope() as session:
        survey_from_db = session.query(Survey).where(Survey.survey_id == survey_id).first()
        task_groups_query = session.query(TaskGroup)\
            .where(TaskGroup.survey_id == survey_id)\
            .order_by(TaskGroup.task_group_id)

        task_groups = []
        for task_group in task_groups_query:
            tasks_query = session.query(Task)\
                .where((Task.survey_id == survey_id) & (Task.task_group_name == task_group.task_group_name))\
                .order_by(Task.task_id)
            tasks = []
            for task in tasks_query:
                answers_query = session.query(Answer)\
                    .where((Answer.survey_id == survey_id) &\
                           (Answer.answer_group == task.task_group_name) &\
                           (Answer.task_id == task.task_id))
                answers = list(map(lambda answer: convertToAnswerSchemaExtended(answer), answers_query.all()))
                tasks.append(convertToTaskSchemaWithAnswers(task, answers))
            task_groups.append(convertToTaskGroupSchemaWithAnswers(task_group, tasks))
        
        result = convertToSurveySchemaWithAnswers(survey_from_db, task_groups)
    
    return result

