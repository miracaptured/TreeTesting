
from datetime import timedelta
from fastapi import FastAPI, HTTPException, Depends, Request, status
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from models.service import ResponseSchema, UserBase
from .study_input import StudyInput, StudyUpdate
from dataaccess.storages.survey_storage import SurveyEditConflict
from dataaccess.storages import survey_storage
from services import user_service, survey_service, analytics_service
from sqlalchemy.exc import SQLAlchemyError
from typing import Annotated
from .auth import ACCESS_TOKEN_EXPIRE_MINUTES, AdditionalUserDataForm, Token, authenticate, create_access_token, get_current_active_user, hash_password
from starlette.responses import Response

from .studio import router as studio_router, drafts as studio_router_drafts

app = FastAPI()
app.include_router(studio_router)

origins = [
    "http://localhost",
    "http://localhost:4200",
    "*"
]


app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def require_owner(survey_id: str, user: Annotated[UserBase, Depends(get_current_active_user)]):
    survey = survey_storage.get_survey(survey_id)
    if survey is None or survey.creator_id != user_service.get_user_db(user.email).user_id:
        raise HTTPException(404, "Исследование не найдено.")


@app.exception_handler(SQLAlchemyError)
def sql_exception_handler(request: Request, exc: SQLAlchemyError):
    return JSONResponse(
        status_code=500,
        content={"detail": "Не удалось выполнить операцию."}
    )

@app.post("/login")
async def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
):
    user = authenticate(form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.email}, expires_delta=access_token_expires
    )
    return {
        'creds': Token(access_token=access_token, token_type="bearer"),
        'user': user.dict(include={'user_id', 'username', 'email'})
    }

@app.post("/register")
async def register(
    form_data: OAuth2PasswordRequestForm = Depends(),
    additional_data: AdditionalUserDataForm = Depends(),
):
    if (user_service.get_user(form_data.username)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User already exists",
        )
    
    user = user_service.add_user(UserBase(
        username=additional_data.name,
        email=form_data.username,
    ), hash_password(form_data.password))

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": form_data.username}, expires_delta=access_token_expires
    )
    return {
        'creds': Token(access_token=access_token, token_type="bearer"),
        'user': user
    }

@app.get("/user/me/", response_model=UserBase)
async def read_users_me(
    current_user: Annotated[UserBase, Depends(get_current_active_user)],
):
    return current_user


def device_allowed(allowed, request: Request):
    # Sampling hint only. Clients can misclassify or spoof this header.
    return allowed is None or len(allowed) == 3 or request.headers.get("x-ia-device") in allowed


@app.get("/survey/{survey_id}")
async def get_survey(survey_id: str, request: Request):
    if survey_id.startswith("ia-"):
        raise HTTPException(404, "Используйте маршрут Studio.")
    returned_survey = survey_service.get_survey(survey_id)
    if returned_survey is None:
        return {}
    if not device_allowed(returned_survey.allowed_devices, request):
        return JSONResponse({"blocked": returned_survey.allowed_devices},
                            headers={"Cache-Control": "no-store"})
    # Only fields used to render and submit the participant form.
    fields = {'type', 'name', 'question', 'answer_variants', 'tree',
              'card_sort_categories', 'card_sort_values', 'card_sort_type'}
    fields.add('card_layout')
    return JSONResponse({"data": returned_survey.dict(exclude_none=True, include={
        'survey_id': True, 'task_groups': {'__all__': {
            'name': True, 'tasks': {'__all__': fields}
        }}
    })}, headers={"Cache-Control": "no-store"})


@app.get("/survey/{survey_id}/author", dependencies=[Depends(require_owner)])
async def get_author_survey(survey_id: str):
    if survey_id.startswith("ia-"):
        raise HTTPException(404, "Используйте маршрут Studio.")
    return {"data": survey_service.get_survey(survey_id)}

@app.post("/survey")
async def create_survey(survey: StudyInput, user: Annotated[UserBase, Depends(get_current_active_user)],):
    creator_id = user_service.get_user_db(user.email).user_id
    result = survey_service.add_survey(survey, creator_id)
    return {
        "data": result
    }

@app.post("/survey/{survey_id}")
async def update_survey(survey_id: str, survey: StudyUpdate, user: Annotated[UserBase, Depends(get_current_active_user)]):
    if survey_id.startswith("ia-"):
        raise HTTPException(404, "Используйте маршрут Studio.")
    if survey.survey_id != survey_id:
        raise HTTPException(400, "Идентификаторы исследования не совпадают.")
    try:
        result = survey_service.update_survey(survey, user_service.get_user_db(user.email).user_id)
    except SurveyEditConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    if result is None:
        raise HTTPException(404, "Исследование не найдено.")

    return {
        "data": result
    }

@app.delete("/survey/{survey_id}")
async def delete_survey(survey_id: str, _: Annotated[None, Depends(require_owner)],):
    result = survey_service.delete_survey(survey_id)

    return {
        "data": result
    }


@app.post("/survey/response/{survey_id}")
async def add_response(survey_id: str, response: ResponseSchema, request: Request):
    if survey_id.startswith("ia-"):
        raise HTTPException(404, "Используйте маршрут Studio.")
    if survey_id != response.survey_id:
        raise HTTPException(400, "Идентификаторы исследования не совпадают.")
    study = survey_storage.get_survey(survey_id)
    if study is None:
        raise HTTPException(404, "Исследование не найдено.")
    if not device_allowed(study.allowed_devices, request):
        raise HTTPException(403, "Это устройство не подходит для исследования.")
    result = survey_service.add_response(response)

    return {
        "data": result
    }

@app.get("/survey/{survey_id}/answers")
async def get_responses_by_survey(survey_id: str, _: Annotated[None, Depends(require_owner)],):
    if survey_id.startswith("ia-"):
        raise HTTPException(404, "Используйте маршрут Studio.")
    result = survey_service.get_survey_with_answers(survey_id)

    return {
        "data": result
    }

@app.get("/survey/response/{survey_id}/file", responses={
    200: {
        "content": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {}}
    },
}, response_class=Response)
async def get_responses_by_survey_file(survey_id: str, _: Annotated[None, Depends(require_owner)],):
    if survey_id.startswith("ia-"):
        raise HTTPException(404, "Используйте маршрут Studio.")
    result = analytics_service.get_all_responses_file(survey_id)

    return Response(content=result,
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

@app.get("/analytics/my/{survey_id}")
async def get_analytics(survey_id: str, _: Annotated[None, Depends(require_owner)],):
    if survey_id.startswith("ia-"):
        raise HTTPException(404, "Используйте маршрут Studio.")
    result = analytics_service.get_analytics_report(survey_id)
    return {
        "data": result.toJSON()
    }

@app.get("/analytics/my")
async def get_analytics_list(user: Annotated[UserBase, Depends(get_current_active_user)],):
    creator_id = user_service.get_user_db(user.email).user_id
    reports = [r.toJSON() for r in analytics_service.get_reports_list(creator_id)]
    drafts = studio_router_drafts(creator_id)
    for row in reports:
        if row['surveyId'] in drafts:
            row['studioDraft'] = True
    return {"data": reports}
