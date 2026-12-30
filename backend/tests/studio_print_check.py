"""Browser checks for run_disposable_pg.py --print-check."""
import re
import json
import os
from pathlib import Path
from studio_120 import document, raw, request, seed

CASE=Path('synthetic.json')


def prepare(base):
    if CASE.exists():
        return 'after'
    seed(base,CASE)
    c=json.loads(CASE.read_text())
    token=request(base,'/login',c['credentials'],form=True)['creds']['access_token']
    for n in (0,1):
        doc=dict(document(),name=f'Печать {n}')
        study=request(base,'/studio/create',dict(doc=doc),token=token)
        if n:
            assert request(base,'/studio/'+study['id']+'/step',
                           dict(version=study['version'],answers=raw(3),attempt='a'*32))=={'done':True}
    return 'before'


def check_ui(session,engine):
    import fitz
    from openpyxl import load_workbook
    from playwright.sync_api import expect
    c=json.loads(CASE.read_text())
    phase=os.environ['IA_PHASE']
    out=Path(os.environ.get('IA_OUTPUT','.'))
    p=session()
    p.set_default_timeout(40000)
    p.on('pageerror',lambda e:print('JS',str(e)[:150],flush=True))
    form=p.locator('app-login form')
    for key,label in [('username','Эл. почта'),('password','Пароль')]:
        form.get_by_placeholder(label).fill(c['credentials'][key])
    form.locator('[type=submit]').click()
    for n in (0,1,120):
        tag=f'{engine}-{phase}-{n}'
        row=p.locator('mat-row').filter(has_text='Печать '+str(n) if n!=120 else 'Контроль 120')
        if n==120:
            row=row.filter(has=p.locator('mat-cell').filter(has_text=re.compile(r'^\s*120\s*$')))
        expect(row.locator('mat-cell').nth(1)).to_have_text(str(n),timeout=30000)
        row.locator('a:has([svgicon=analytics])').click()
        f=p.frame_locator('app-studio iframe')
        btn=f.locator('#printSummary')
        expect(btn).to_be_visible(timeout=30000)
        with p.expect_download() as event:
            f.get_by_role('button',name='Все задания выборки в Excel',exact=True).click()
        xlsx=out/(tag+'.xlsx')
        event.value.save_as(xlsx)
        book=load_workbook(xlsx)
        cells=list(book.active.values)
        assert len(cells)=={0:1,1:5,120:361}[n] and cells[0][2]=='Вопрос'
        assert len(set(r[0] for r in cells[1:]))==n
        if n==1: assert cells[-1][5]=='Ёлка № 3 & чек'
        # Use the exact print DOM prepared by the click. Suppress only the OS dialog.
        btn.evaluate("b=>b.ownerDocument.defaultView.print=()=>{b.dataset.called='yes'}")
        btn.click()
        expect(btn).to_have_attribute('data-called','yes')
        sheet=f.locator('#printStudy')
        text=sheet.text_content()
        assert sheet.locator('.stat').count()=={0:0,1:4,120:5}[n]
        assert sheet.locator('.dendro path').count()==(47 if n else 0)
        if n==0: assert 'Пока нет' in text
        if n==1: assert '1 из 1' in text
        if n==120: assert '60 из 90' in text
        html=sheet.evaluate("""b=>'<html><head>'+Array.from(b.ownerDocument.querySelectorAll('style'),s=>s.outerHTML).join('')+'</head><body>'+b.outerHTML+'</body></html>'""")
        preview=p.context.new_page()
        preview.set_viewport_size({'width':675,'height':930})
        preview.emulate_media(media='print')
        preview.set_content(html)
        preview.screenshot(path=out/(tag+'.png'),full_page=True)
        payload=[cells,text]
        if engine=='chromium':
            binary=preview.pdf(prefer_css_page_size=True,path=out/(tag+'.pdf'))
            assert binary.startswith(b'%PDF')
            pdf=fitz.open(stream=binary,filetype='pdf')
            pages=[page.get_text() for page in pdf]
            assert all(s.strip() for s in pages)
            assert ''.join(pages).count('Услуга')==(96 if n else 0)
            payload.append(pages)
            for j,page in enumerate(pdf):
                page.get_pixmap(matrix=fitz.Matrix(.6,.6)).save(out/f'{tag}-p{j}.png')
        baseline=Path(f'{engine}-{n}.json')
        if phase=='before':
            baseline.write_text(json.dumps(payload))
        else:
            assert json.loads(baseline.read_text())==json.loads(json.dumps(payload))
        print('PASS',tag,len(cells),flush=True)
        preview.close()
        f.locator('#dashboard').click()
    p.context.close()
