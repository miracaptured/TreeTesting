from playwright.sync_api import sync_playwright
from pathlib import Path
from openpyxl import load_workbook
import os
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROME','/tmp/chromium'))
 p=b.new_page(viewport=dict(width=1360,height=910),device_scale_factor=.73)
 p.set_default_timeout(8500)
 errors=[]
 p.on('pageerror',lambda e:(errors.append(str(e)),print('ERR',e)))
 p.on('dialog',lambda d:(print(d.message[:60]),d.accept()))
 p.goto(Path('IA-IA-Studio.html').resolve().as_uri())
 p.evaluate('document.fonts.ready')
 def click(s):p.locator(s).first.click()
 def tab(i):p.locator('nav button').nth(i).click()
 def opt(i):
  if not p.locator(f'.opened [data-open="{i}"]').count():p.locator(f'[data-open="{i}"]').first.click()
 def snap(n):p.screenshot(path=n+'.png',full_page=True)
 def node(s):p.locator('.choice').filter(has_text=s).first.click()
 def download(selector,file):
  with p.expect_download() as e:click(selector)
  e.value.save_as(file)
  return list(load_workbook(file).active.values)
 assert not errors
 snap('brand')
 tab(2);opt(0)
 snap('editor')
 assert p.inner_text('#answer')=='Покупки → Заказы → Получить чек'
 click('#try');node('Покупки');node('Заказы')
 assert not p.locator('#next').is_visible()
 snap('confirm')
 click('#finish');tab(4)
 assert p.evaluate('mine[0].answer')==['Покупки','Заказы'] and not p.evaluate('mine[0].matched')
 assert '0 из 1' in p.inner_text('#charts')
 out=download('#charts button','test-results.xlsx')
 assert out[1][4]=='Покупки → Заказы'
 tab(2);p.get_by_role('button',name='Ожидаемый ответ Заказы',exact=True).first.click()
 assert p.inner_text('#answer')=='Покупки → Заказы'
 click('#try');node('Помощь');node('Заказы');click('#finish')
 assert not p.evaluate('mine.at(-1).matched')
 tab(2);click('#try');node('Помощь');click('#choices .link');node('Покупки');node('Заказы');click('#finish')
 assert p.evaluate('mine.at(-1).matched') and p.evaluate('mine.at(-1).events[1].op')=='back'
 print('PASS parent, duplicate, return')
 tab(2)
 for sample in ['pharmacy','museum','prices','shop']:
  p.select_option('#example',sample);click('button[onclick="sample()"]')
  orig=p.evaluate('rows')
  download('#saveTree button','menu-test.xlsx')
  p.locator('#modes button').nth(2).click()
  p.set_input_files('#file','menu-test.xlsx')
  p.wait_for_function('tab===0')
  assert orig==p.evaluate('rows')
  click('button[onclick="sample()"]')
  click('#try')
  for name in p.evaluate('path(target)'):node(name)
  click('#finish')
  assert p.evaluate('mine.at(-1).matched')
  tab(2)
 print('PASS Excel and four paths')
 tab(2);opt(1);p.select_option('#layoutPick','2')
 tab(3);node('Покупки');click('#skip')
 p.locator('.sortrow select').first.select_option('0')
 click('#next');click('#choices input[type=radio]');click('#next');p.fill('#free','Отдельный раздел');click('#next')
 assert p.evaluate('mine.at(-4).skip && mine.at(-4).events.length===1')
 assert p.evaluate('mine.slice(-4).map(x=>x.i)')==[0,1,2,3]
 tab(4);p.select_option('#sourceData','demo');click('#sections button')
 snap('insights')
 assert '91 из 112' in p.inner_text('#charts')
 for i in [1,2,3]:
  p.locator('#sections button').nth(i).click()
  assert '120' in p.inner_text('#charts')
 tab(2);opt(1)
 for kind in ['open','hybrid']:
  p.select_option('#kind',kind);click('#edit1 .btn')
  p.fill('#newCat','Своя');click('#choices .btn')
  p.locator('.sortrow select').first.select_option(label='Своя');click('#next')
  assert p.evaluate("mine.at(-1).answer[0]")=='Своя'
  tab(2)
 tab(2);opt(1);p.select_option('#kind','closed')
 download('button[onclick="cardExcel()"]','cards-test.xlsx')
 p.set_input_files('#cardfile','cards-test.xlsx')
 p.wait_for_function('el("cards").value.includes("Чек")')
 opt(0)
 with p.expect_download() as e:click('button[onclick="exportMenu(1)"]')
 assert e.value.path().read_text().startswith('Покупки\n  Заказы')
 click('button[onclick="exportMenu(2)"]')
 assert p.input_value('#copyArea')==e.value.path().read_text()
 print('PASS all tasks, report, open+hybrid')
 for w in [390,320,360,900]:
  p.set_viewport_size(dict(width=w,height=850))
  for i in [0,1,2,3,4]:
   tab(i)
   if i==2:
    opt(0)
   if w==390 and i==2:snap('editorMobile')
   if i==3:node('Покупки');node('Заказы')
   if w==390 and i==3:snap('mobileconfirm')
   if i==3:assert not p.locator('nav').is_visible();click('#exitPreview')
   assert p.evaluate('document.documentElement.scrollWidth')<=w,(w,i)
 assert not errors,errors
 print('PASS widths')
 b.close()

