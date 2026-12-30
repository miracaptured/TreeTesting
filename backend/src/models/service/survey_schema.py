from typing import Literal
from pydantic import BaseModel, Field
from models.service.task_group_schema import TaskGroupSchema, TaskGroupSchemaWithAnswers

class SurveyBaseSchema(BaseModel):
    name: str
    date_created: str
    description: str

class SurveyBaseDbSchema(SurveyBaseSchema):
    survey_id: str

class SurveySchema(SurveyBaseSchema):
    allowed_devices: list[Literal["desktop", "phone", "tablet"]] | None = Field(
        None, min_items=1, max_items=3, unique_items=True
    )
    task_groups: list[TaskGroupSchema]

class SurveyDbSchema(SurveySchema):
    survey_id: str

class SurveySchemaWithAnswers(SurveyBaseDbSchema):
    task_groups: list[TaskGroupSchemaWithAnswers]

