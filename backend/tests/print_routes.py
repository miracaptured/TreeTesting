"""Standalone Studio regression. Use a new temporary local PostgreSQL instance."""
import socket, secrets
import os, json, tempfile, subprocess, shutil
from pathlib import Path
import fitz
import psycopg2
from playwright.sync_api import sync_playwright, expect
from studio_120 import document, raw
from api.studio_schema import compile_study
from api.studio_flow import replay

ROOT=Path(__file__).resolve().parents[2]
HTML=(ROOT/'prototype/IA-IA-Studio.html').read_text()
ADAPTER=(ROOT/'TreeTesting/src/assets/studio/service.js').read_text()
DOC=document()
STUDY=dict(doc=DOC,plan=compile_study(DOC))


def persisted():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'db'
        env={k:v for k,v in os.environ.items() if not k.startswith('PG')}
        def run(*argv):
            subprocess.run(argv,env=env,check=True,stdout=subprocess.DEVNULL)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        password=secrets.token_hex(22)
        (Path(tmp)/'pw').write_text(password)
        run('initdb','-D',path,'--locale=C','-E','UTF8','--auth=scram-sha-256','--pwfile='+tmp+'/pw')
        run('pg_ctl','-D',path,'-l',tmp+'/pg.log','-o',f"-h 127.0.0.1 -p {port} -k ''",'-w','start')
        try:
            db=psycopg2.connect(host='127.0.0.1',port=port,password=password,dbname='postgres')
            with db, db.cursor() as cur:
                cur.execute('CREATE TABLE synthetic(id int primary key, submission jsonb)')
                for i in range(120):
                    task,answers,log=replay(STUDY,raw(i))
                    assert task is None
                    cur.execute('INSERT INTO synthetic VALUES (%s,%s)',(i,json.dumps(dict(answers=answers,log=log))))
            db.close()
            db=psycopg2.connect(host='127.0.0.1',port=port,password=password,dbname='postgres')
            with db.cursor() as cur:
                cur.execute('SELECT submission FROM synthetic ORDER BY id')
                records=[r[0] for r in cur.fetchall()]
            db.close()
            for i,r in enumerate(records):
                assert [a.get('answer') for a in r['answers']]==[a['answer'] for a in raw(i)]
            return records
        finally:
            run('pg_ctl','-D',path,'-m','fast','-w','stop')


def frame(browser,width,touch,records=None):
    p=browser.new_page(viewport=dict(width=width,height=820),is_mobile=touch,has_touch=touch)
    p.set_default_timeout(5000)
    p.on('pageerror',lambda e:print('ERROR',e,flush=True))
    p.route('**/*',lambda r:r.abort())
    p.on('dialog',lambda d:d.accept())
    def step(body):
        task,answers,log=replay(STUDY,body['answers'])
        if not task:
            return dict(done=True)
        return dict(version='test',description='',task={k:v for k,v in task.items()
                    if k not in ['expected','correct','carry','follow','sectionName']})
    p.expose_function('step',step)
    p.set_content('<meta name="viewport" content="width=device-width"><body style="margin:0"><iframe style="border:0;width:100%;height:740px" sandbox="allow-scripts allow-modals allow-downloads allow-forms"></iframe>')
    init=dict(mode='participant') if records is None else dict(mode='report',initial=dict(**STUDY,submissions=records))
    p.evaluate("""([init,src])=>{
      const f=document.querySelector('iframe')
      window.onmessage=async e=>{
        if(e.source!==f.contentWindow)return
        const msg=e.data.action==='ready'?init:{result:await step(e.data.body)}
        e.source.postMessage({channel:'ia-host',...msg},'*')
      }
      f.srcdoc=src
    }""",[init,HTML.replace('</body>','<script>'+ADAPTER+'</script></body>')])
    return p,p.frame_locator('iframe')


def pdf(browser,records):
    p,f=frame(browser,1370,False,records)
    expect(f.locator('#charts')).to_contain_text('60 из 90')
    f.locator('#sections button').nth(1).click()
    original=f.locator('.cluster svg path').evaluate_all("ps=>ps.map(x=>x.getAttribute('d'))")
    assert len(original)==47
    f.locator('#printSummary').evaluate('b=>b.ownerDocument.defaultView.print=()=>{}')
    f.locator('#printSummary').click()
    assert f.locator('.dendro path').evaluate_all("ps=>ps.map(x=>x.getAttribute('d'))")==original
    assert f.locator('.stat strong').all_text_contents()==[str(n)+' из 90' for n in [60,30,60,60,30]]
    assert f.locator('.dendro>div>div').count()==48
    html=f.locator('#printStudy').evaluate("""b=>'<html><head>'+Array.from(b.ownerDocument.querySelectorAll('style'),s=>s.outerHTML).join('')+'</head><body>'+b.outerHTML+'</body></html>'""")
    preview=p
    preview.set_content(html)
    out=Path(os.environ.get('IA_OUTPUT','.'))
    binary=preview.pdf(prefer_css_page_size=True,path=out/'IA-IA-Studio-120.pdf')
    doc=fitz.open(stream=binary,filetype='pdf')
    text=' '.join(page.get_text() for page in doc)
    for i,page in enumerate(doc):
        page.get_pixmap(matrix=fitz.Matrix(.83,.83)).save(out/f'print-{i}.png')
    print('PDF',len(doc),text.count('Услуга'),flush=True)
    assert 'Дендрограмма' in text and text.count('Услуга')==96
    p.context.close()


def route(browser,width,touch,kind):
    p,f=frame(browser,width,touch)
    def action(loc,key='Enter'):
        expect(loc).to_be_visible()
        assert loc.evaluate('x=>x.ownerDocument.documentElement.scrollWidth<=x.ownerDocument.documentElement.clientWidth+1'),width
        if touch:
            loc.tap()
        else:
            for _ in range(150):
                if loc.evaluate('e=>e===e.ownerDocument.activeElement'):break
                p.keyboard.press('Tab')
            else: raise AssertionError(str(loc))
            p.keyboard.press(key)
    choices=f.locator('#choices .choice')
    expect(choices.first).to_be_visible()
    if kind=='skip':
        action(f.locator('#skip'))
    else:
        action(choices.first)
        if kind=='full':
            action(choices.first)
        action(f.locator('#finish'))
        expect(f.locator('#sel0')).to_be_visible()
        if kind=='full':
            if touch:
                f.locator('#sel0').tap()
                f.locator('#sel0').select_option(index=1)
            else:
                action(f.locator('#sel0'),'ArrowDown')
            action(f.locator('#next'))
        else:
            action(f.locator('#skip'))
        opt=f.locator('#choices input[name=ans]').nth(0 if kind=='full' else 1)
        action(opt.locator('..') if touch else opt,'Space')
        action(f.locator('#next'))
        if kind=='full':
            action(f.locator('#free'),'A')
            if touch:f.locator('#free').fill('Пример')
            action(f.locator('#next'))
    expect(f.locator('#pages')).to_contain_text('Спасибо!')
    print('PASS',width,touch,kind,flush=True)
    p.context.close()


if __name__=='__main__':
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.getenv('CHROME'))
        pdf(b,persisted())
        for width,touch in [(320,True),(360,True),(390,True),(1280,False)]:
            for kind in ['skip','middle','full']:
                route(b,width,touch,kind)
        b.close()
