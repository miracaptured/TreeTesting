"""Only invoked by the disposable local PostgreSQL runner."""
import json
import os
import re
from uuid import uuid4
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from urllib.parse import urlencode

CATS = ['Доставка','Оплата','Возврат','Заказы','Бонусы','Поддержка']
CARDS = [f'Услуга № {i+1} — изменить адрес получения' for i in range(48)]
OPT = ['Сайт','Телефон','Почта']
COUNTS = [[120,90,30,0],[90,60,30,30],[90,90,0,30],[60,30,30,60]]


def request(base,path,data=None,token='',device='desktop',status=200,form=False):
    headers = {'X-IA-Device':device}
    if token:
        headers['Authorization'] = 'Bearer '+token
    if data is not None:
        headers['Content-Type'] = 'application/x-www-form-urlencoded' if form else 'application/json'
        data = (urlencode(data) if form else json.dumps(data)).encode()
    try:
        with build_opener(ProxyHandler({})).open(Request(base+path,data,headers),timeout=20) as r:
            assert r.status==status
            return json.load(r)
    except HTTPError as e:
        assert e.code==status, (path,e.code,e.read()[:300])


def document():
    tree = [[0,'Покупки'],[1,'Заказы'],[0,'Помощь'],[1,'Заказы']]
    tree += [[i%5,f'Раздел {i}'] for i in range(171)]
    inputs = [dict(task='Найдите заказ',example='shop'),
              dict(q1='Разложите услуги',cards='\n'.join(CARDS),groups='\n'.join(CATS),kind='closed',layoutPick='2'),
              dict(q2='Как связаться?',options='\n'.join(OPT),pickMode='multi',minPick='1',maxPick='2',
                   otherOpt=False,noneOpt=False,optional=False,shuffle=False,carry='',follow='',answerStyle='list',correct=''),
              dict(q3='Что улучшить?')]
    tasks = [dict(uid=f'q{i}',q=x.get('task') or x.get(f'q{i}'),i=i,inputs=x,enabled=True,
                  rich=dict(sub='',body=''),pins=[]) for i,x in enumerate(inputs)]
    tasks[0].update(tree=tree,target=1,selected='shop')
    rules = dict(q0=dict(rules=[dict(src='q0',op='skip',to='end')],otherwise='next'),
                 q3=dict(rules=[],otherwise='next',gate=dict(src='q2',op='has',value='Сайт')))
    return dict(name='Контроль 120',description='',devices=['desktop','phone','tablet'],published=True,
                groups=[dict(sid='q10',name='Каталог',desc='',tasks=tasks)],rules=rules)


def raw(n):
    k = n%4
    def item(i, x, **extras):
        return dict(uid=f'q{i}',step=f'q{i}',seconds=n+1,skip=x is None,answer=x,**extras)
    if not k:
        return [item(0,None,events=[])]
    branch = 'Помощь' if k==2 else 'Покупки'
    path = [branch,'Заказы']
    events = [{'op':'open','from':[],'path':['Помощь']},{'op':'back','from':['Помощь'],'path':[]}] if k==3 else []
    events += [{'op':'open','from':[],'path':[branch]},{'op':'open','from':[branch],'path':path},
               {'op':'confirm','path':path}]
    cards = None if k==1 else [None if i==47 and k==2 else CATS[(i+k)%6] for i in range(48)]
    picks = [[],OPT[:2],OPT[1:],OPT[:1]][k]
    result = [item(0,path,events=events),item(1,cards,cats=CATS),item(2,picks,order=OPT)]
    if k!=2:
        result.append(item(3,None if k==1 else f'Ёлка № {n} & чек'))
    return result


def seed(base,case):
    credentials = dict(username=uuid4().hex+'@example.invalid',password=uuid4().hex,name='Автор')
    token = request(base,'/register',credentials,form=True)['creds']['access_token']
    def create(doc,status=200):
        return request(base,'/studio/create',dict(doc=doc),token,status=status)
    for to in ['q0','q999','section-q999']:
        doc = document()
        doc['rules']['q0']['rules'][0]['to']=to
        create(doc,422)
    doc = document()
    doc['devices']=['desktop']
    restricted = create(doc)['id']
    for d in ['phone','tablet','unknown']:
        assert request(base,f'/studio/{restricted}/step',{},device=d)=={'blocked':['desktop']}
    study = create(document())
    url = '/studio/'+study['id']+'/step'
    def submit(n,answers,status=200):
        return request(base,url,dict(version=study['version'],answers=answers,attempt=f'{n+1:032x}'),
                       device=['phone','tablet','desktop'][n%3],status=status)
    submit(1,[raw(1)[1]],422)
    submit(0,raw(0)+[raw(1)[1]],422)
    assert submit(120,raw(2)[:1])['task']['uid']=='q1'
    for n in range(120):
        assert submit(n,raw(n))=={'done':True}
    assert submit(3,raw(3))=={'done':True}
    submit(3,raw(2),409)
    case.write_text(json.dumps(dict(credentials=credentials,sid=study['id'],restricted=restricted)))
    print('PASS 120 synthetic submissions, devices, invalid transitions, retry',flush=True)


def verify(base,case,engine):
    c=json.loads(case.read_text())
    token=request(base,'/login',c['credentials'],form=True)
    token=token.get('creds',token)['access_token']
    report=request(base,'/studio/'+c['sid']+'/report',token=token)
    with engine.connect() as db:
        rows=db.exec_driver_sql('SELECT studio FROM response ORDER BY date_created,response_id').scalars().all()
    assert len(rows)==120 and rows==report['submissions']
    for n,row in enumerate(rows):
        expected=raw(n)
        assert len(row['answers'])==len(expected)
        assert [x['status'] for x in row['log']]==[
            'Не показано' if i>=len(expected) else 'Пропустили' if expected[i]['skip'] else 'Ответили'
            for i in range(4)]
        for a,b in zip(row['answers'],expected):
            for key in ['answer','order','uid','events','seconds','skip']:
                assert a.get(key,[] if key=='events' else None)==b.get(key,[] if key=='events' else None)
        assert row['answers'][0]['matched']==(n%4 in [1,3])
    print('PASS restarted API + DB, login and stored answers',flush=True)

def browser_check(session,case):
    from playwright.sync_api import expect
    from openpyxl import load_workbook
    from pathlib import Path
    import fitz
    c=json.loads(case.read_text())
    p=session()
    p.set_default_timeout(30000)
    p.on('pageerror',lambda e:print('JS',e,flush=True))
    form=p.locator('app-login form')
    for key,label in [('username','Эл. почта'),('password','Пароль')]:
        form.get_by_placeholder(label).fill(c['credentials'][key])
    form.locator('[type=submit]').click()
    row=p.locator('mat-row').filter(has=p.locator('mat-cell',has_text='Контроль')).filter(has=p.locator('mat-cell').filter(has_text=re.compile(r'^\s*120\s*$')))
    row.locator('a:has([svgicon=analytics])').click()
    f=p.frame_locator('app-studio iframe')
    expect(f.locator('#charts')).to_contain_text('60 из 90',timeout=20000)
    rows=f.locator('#routePanel tbody tr').evaluate_all('rs=>rs.map(r=>Array.from(r.cells).slice(1).map(x=>+x.textContent))')
    assert rows==COUNTS,rows
    print('PASS report counts',rows,flush=True)
    def excel(label):
        with p.expect_download() as event:
            f.get_by_role('button',name=label,exact=True).click()
        with event.value.path().open('rb') as stream:
            return list(load_workbook(stream).active.values)[1:]
    paths=excel('Переходы в Excel')
    answers=excel('Все задания выборки в Excel')
    assert len(paths)==480 and len(answers)==360
    for j,r in enumerate(paths):
        n,i=divmod(j,4)
        src=raw(n)
        assert int(r[0])==n+1 and int(r[2])==i+1
        assert r[4]==('Не показано' if i>=len(src) else 'Пропустили' if src[i]['skip'] else 'Ответили')
    for row,(n,a) in zip(answers,((n,a) for n in range(120) for a in raw(n))):
        assert int(row[0])==n+1 and int(row[3])==n+1 and row[4]==('Пропуск' if a['skip'] else 'Ответ')
        x=a['answer']
        value=''
        if not a['skip']:
            if a['uid']=='q0': value=' → '.join(x)
            if a['uid']=='q1': value='\n'.join(k+' → '+(v or 'Без группы') for k,v in zip(CARDS,x))
            if a['uid']=='q2': value=' · '.join(x)
            if a['uid']=='q3': value=x
        assert (row[5] or '')==value,(row[:5],value[:40])
    cards=excel('Карточки по строкам · Excel')
    assert len(cards)==2910
    for n,_,card,status,category in cards:
        k=(int(n)-1)%4
        assert k
        if k==1:
            assert status=='Задание пропущено' and not card and not category
        else:
            actual=raw(int(n)-1)[1]['answer'][CARDS.index(card)]
            assert (category or None)==actual and status==('В группе' if actual else 'Без группы')
    print('PASS Excel 480 + 360 + 2910',flush=True)
    f.locator('#sections button').nth(1).click()
    matrices=f.locator('#charts table').evaluate_all('tables=>tables.map(t=>Array.from(t.tBodies[0].rows,r=>Array.from(r.cells).slice(1).map(x=>+x.textContent)))')
    boards=[raw(n)[1]['answer'] for n in range(120) if n%4 in (2,3)]
    assert matrices[0]==[[sum(b[i]==g for b in boards) for g in CATS+[None]] for i in range(48)]
    for i in range(48):
        for j in range(48):
            if i!=j:
                assert matrices[1][i][j]==sum(b[i] is not None and b[i]==b[j] for b in boards)
    f.locator('#sections button').nth(2).click()
    f.locator('#graph').select_option('1')
    values=f.locator('#charts table tbody tr').evaluate_all('rs=>rs.map(r=>+r.cells[1].textContent)')
    assert values==[60,60,30],values
    print('PASS card matrix, pairs, multiselect',flush=True)
    f.locator('#printSummary').evaluate('b=>b.ownerDocument.defaultView.print=()=>{}')
    f.locator('#printSummary').click()
    html=f.locator('#printStudy').evaluate("""b=>'<html><head>'+Array.from(b.ownerDocument.querySelectorAll('style'),s=>s.outerHTML).join('')+'</head><body>'+b.outerHTML+'</body></html>'""")
    preview=p.context.new_page()
    preview.set_content(html)
    pdf=preview.pdf(prefer_css_page_size=True)
    doc=fitz.open(stream=pdf,filetype='pdf')
    if os.getenv('IA_OUTPUT'):
        (Path(os.environ['IA_OUTPUT'])/'studio120.pdf').write_bytes(pdf)
    text=' '.join(page.get_text() for page in doc)
    assert '60 из 90' in text and 'Дендрограмма' in text and text.count('Услуга')==96, text[:200]
    for i,page in enumerate(doc):
        assert len(page.get_text())>30
        pix=page.get_pixmap(matrix=fitz.Matrix(.65,.65))
        if os.getenv('IA_OUTPUT'):
            pix.save(str(Path(os.environ['IA_OUTPUT'])/f'studio120-{i}.png'))
    print('PASS PDF print layout',len(doc),flush=True)
    preview.close()
    f.locator('#routeChoose').select_option('path0')
    assert len(excel('Переходы в Excel'))==120
    for mobile,ua,width,blocked in [(True,'Mozilla/5.0 (iPhone)',390,True),(True,'Mozilla/5.0 (iPad)',820,True),(False,'Mozilla/5.0 (X11; Linux x86_64)',1360,False)]:
        g=session(mobile,ua,width)
        g.get_by_placeholder('Введите код исследования').fill(c['restricted'])
        g.get_by_role('button',name='Найти исследование').click()
        h=g.frame_locator('app-studio iframe')
        expect(h.locator('#pages')).to_contain_text('Для прохождения' if blocked else 'Найдите заказ',timeout=20000)
        if blocked: expect(h.locator('#choices')).to_have_count(0)
        else: expect(h.locator('#choices .choice').first).to_be_visible()
        g.context.close()
    print('PASS devices and route filter',flush=True)
