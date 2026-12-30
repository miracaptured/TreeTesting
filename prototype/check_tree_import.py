from playwright.sync_api import sync_playwright
from pathlib import Path
import json
from openpyxl import Workbook
fixtures=json.loads(Path('IA-IA-tree.html').read_text().split('const examples=')[1].splitlines()[0])
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=__import__('os').getenv('CHROME'))
 p=b.new_page(viewport=dict(width=1360,height=900))
 p.set_default_timeout(3000)
 errs=[]
 p.on('pageerror',lambda e: (print(e),errs.append(str(e))))
 p.on('dialog',lambda d:d.accept())
 p.goto(Path('IA-IA-tree.html').resolve().as_uri())
 p.evaluate('document.fonts.ready')
 def click(s):p.locator(s).first.click()
 def tab(i):p.locator('nav button').nth(i).click()
 def mode(i):p.locator('#modes button').nth(i).click()
 def shot(n):p.screenshot(path=n+'.png',full_page=True)
 print(p.locator('section').count())
 shot('login2')
 tab(3)
 shot('museum-ui')
 for k in ['pharmacy','museum','shop']:
  p.select_option('#example',k)
  click('button[onclick="sample()"]')
  if k=='pharmacy':shot('big-ui')
  expected=fixtures[k]
  assert p.evaluate('JSON.stringify(rows)')==json.dumps(expected['rows'],ensure_ascii=False,separators=(',',':'))
  click('#try')
  assert not p.locator('.active img').count()
  for name in expected['path']:
   p.get_by_role('button',name=name,exact=True).click()
  assert p.locator('#finish').is_enabled()
  click('#back')
  assert not p.locator('#finish').is_enabled()
  p.get_by_role('button',name=expected['path'][-1],exact=True).click()
  click('#finish');tab(3)
  for j,ext in enumerate(['xlsx','json','txt']):
   mode(2)
   with p.expect_download() as e: p.locator('#pane button').nth(j).click()
   f=e.value
   name='dl-'+f.suggested_filename
   f.save_as(name)
   p.set_input_files('#file',name)
   p.wait_for_function('tab===0||!!el("msg").textContent')
   assert p.evaluate('tab')==0,p.inner_text('#msg')
   assert p.evaluate('rows')==expected['rows'],k+ext
  print(k,len(expected['rows']),'OK')
  mode(1);click('#pane .btn')
  assert p.evaluate('rows')==expected['rows']
 mode(2)
 for data in ['', 'Пункт\n    Слишком глубоко','А\nА']:
  p.set_input_files('#file',dict(name='broken.txt',mimeType='text/plain',buffer=data.encode()))
  p.wait_for_function('el("msg").textContent.length>0')
  assert p.evaluate('rows')==expected['rows']
  mode(2)
 mode(1);p.fill('#bulk','А\n\tБ\nВ\n\tБ');click('#pane .btn')
 p.fill('#filter','Б')
 p.locator('.label').last.click()
 assert p.inner_text('#answer')=='В → Б'
 click('#undo')
 p.get_by_role('button',name='＋ Новый раздел').click()
 p.fill('#item','Доставка');click('#change .btn')
 p.get_by_role('button',name='Добавить в Доставка').click()
 p.fill('#item','Самовывоз');click('#change .btn')
 assert p.evaluate('rows.at(-1)')==[1,'Самовывоз']
 p.select_option('#example','prices');click('button[onclick="sample()"]')
 click('#try')
 for name in p.evaluate('examples.prices.path'):p.get_by_role('button',name=name,exact=True).click()
 assert p.locator('#finish').is_enabled()
 tab(3);mode(2)
 wb=Workbook();ws=wb.active;ws.append(['Корень']);ws.append([None,None,'Пропуск']);wb.save('gap.xlsx')
 p.set_input_files('#file','gap.xlsx')
 p.wait_for_function('el("msg").textContent.includes("Строка 2")')
 assert p.evaluate('rows')==fixtures['museum']['rows']
 print('PASS prices, invalid XLSX')
 for w in [390,320,900]:
  p.set_viewport_size(dict(width=w,height=850))
  for i in range(6):
   tab(i)
   assert p.evaluate('document.documentElement.scrollWidth')<=w,(i,w)
   if i==3:mode(2)
 assert not errs,errs
 print('PASS edit, errors, widths')
 b.close()
