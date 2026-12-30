from datetime import datetime
from uuid import uuid4, UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from models.db import Survey, Response
from dataaccess.dbsession import session_scope
from services import user_service
from .auth import get_current_active_user
from .studio_schema import compile_study, require
from .studio_flow import replay

router = APIRouter(prefix='/studio')


def creator(user=Depends(get_current_active_user)):
    return user_service.get_user_db(user.email).user_id


def drafts(owner):
    with session_scope() as db:
        return {row[0] for row in db.query(Survey.survey_id).filter(
            Survey.creator_id==owner, Survey.studio['doc']['published'].as_boolean()==False)}


def lookup(db, sid, owner=None, lock=False):
    q = db.query(Survey).filter_by(survey_id=sid)
    if owner is not None:
        q = q.filter_by(creator_id=owner)
    s = (q.with_for_update() if lock else q).first()
    if not s or not s.studio:
        raise HTTPException(404,'Исследование недоступно.')
    return s


def responses(db, sid):
    return db.query(Response).filter_by(survey_id=sid)


def write(db, owner, doc, s=None):
    plan = compile_study(doc)
    if s is None:
        s = Survey('ia-'+uuid4().hex,owner,doc['name'],doc['description'],datetime.now())
        db.add(s)
    s.name, s.description, s.allowed_devices = doc['name'], doc['description'], doc['devices']
    s.studio = dict(doc=doc,plan=plan,version=uuid4().hex)
    return dict(id=s.survey_id,version=s.studio['version'])


@router.post('/create')
def create(body: dict, owner=Depends(creator)):
    with session_scope() as db:
        return write(db,owner,body.get('doc'))


@router.post('/{sid}/copy')
def copy(sid: str, owner=Depends(creator)):
    with session_scope() as db:
        doc = lookup(db,sid,owner).studio['doc']
        return write(db,owner,dict(doc,published=False,name=('Копия · '+doc['name'])[:300]))


@router.post('/{sid}/save')
def save(sid: str, body: dict, owner=Depends(creator)):
    with session_scope() as db:
        s = lookup(db,sid,owner,True)
        if body.get('version') != s.studio['version'] or responses(db,sid).first():
            raise HTTPException(409,'Исследование изменилось или уже есть ответы. Откройте его заново.')
        return write(db,owner,body.get('doc'),s)


@router.get('/{sid}/author')
def author(sid: str, owner=Depends(creator)):
    with session_scope() as db:
        s = lookup(db,sid,owner).studio
        return dict(doc=s['doc'],version=s['version'],locked=responses(db,sid).first() is not None)


@router.get('/{sid}/report')
def report(sid: str, owner=Depends(creator)):
    with session_scope() as db:
        s = lookup(db,sid,owner).studio
        data = responses(db,sid).order_by(Response.date_created,Response.response_id)
        return dict(**s,submissions=[r.studio for r in data])


@router.post('/{sid}/step')
def step(sid: str, body: dict, request: Request):
    with session_scope() as db:
        study = lookup(db,sid,lock=True).studio
        doc = study['doc']
        if not doc['published']:
            raise HTTPException(404,'Исследование недоступно.')
        if len(doc['devices'])<3 and request.headers.get('x-ia-device') not in doc['devices']:
            return dict(blocked=doc['devices'])
        prefix = body.get('answers')
        require(isinstance(prefix,list) and len(prefix)<=2*len(study['plan']))
        if prefix and body.get('version')!=study['version']:
            raise HTTPException(409,'Исследование изменилось. Начните заново.')
        try:
            attempt = str(UUID(body['attempt']))
            task, answers, log = replay(study,prefix)
        except (KeyError, ValueError, TypeError, IndexError, AttributeError):
            raise HTTPException(422,'Проверьте ответ.')
        if task:
            public = {k:v for k,v in task.items() if k not in (
                'correct','expected','follow','carry','sectionName','version')}
            return dict(task=public,version=study['version'],description=doc['description'])
        old = responses(db,sid).filter_by(response_id=attempt).first()
        if old is None:
            row = Response(attempt,sid,datetime.now(),sum(x['seconds'] for x in answers))
            row.studio = dict(answers=answers,log=log)
            db.add(row)
        elif old.studio['answers'] != answers:
            raise HTTPException(409,'Ответ уже сохранён.')
        return dict(done=True)
