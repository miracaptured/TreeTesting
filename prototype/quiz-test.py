from pathlib import Path
from playwright.sync_api import sync_playwright
from openpyxl import load_workbook
import os
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROME','/tmp/chromium'))
 p=b.new_page(viewport={'width':1320,'height':920},device_scale_factor=.65)
 p.set_default_timeout(7000)
 errors=[]
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.on('dialog',lambda d:d.accept())
 p.goto(Path('IA-IA-Studio.html').resolve().as_uri())
 p.evaluate('document.fonts.ready')
 def click(q):p.locator(q).first.click()
 def tab(i):p.locator('nav button').nth(i).click()
 def opt(i):
  if not p.locator(f'.opened [data-open="{i}"]').count():p.locator(f'[data-open="{i}"]').first.click()
 def answer(i):p.locator('#choices label.choice').nth(i).click()
 tab(2);p.screenshot(path='init.png');opt(2)
 p.fill('#q2','Какие способы оплаты вы используете?')
 p.fill('#sub2','В интернет-магазинах')
 p.fill('#copy2','Вспомните последний месяц')
 p.keyboard.press('Control+a');click('#edit2 [title="Жирный"]')
 p.select_option('#edit2 .tools select','4')
 click('#pasteToggle');p.fill('#options','Карта\nСБП\nНаличные\nРассрочка');click('#pasteToggle')
 p.select_option('#pickMode','multi');p.fill('#maxPick','2')
 for id in ['otherOpt','noneOpt','optional','shuffle']:click('#'+id)
 click('#pinBox input')
 click('#edit2 details:has(#carry) summary');p.select_option('#carry','yes');p.fill('#follow','Что чаще всего?')
 p.screenshot(path='author.png',full_page=True)
 click('#edit2 .btn')
 assert p.is_hidden('#skip') and p.locator('#extraCopy b').count() and p.locator('#extraCopy font').count()
 assert 'Карта' in p.locator('#choices .choice').first.inner_text()
 answer(0);answer(1);answer(2);assert p.locator('#choices :checked').count()==2
 answer(5);assert p.locator('#choices :checked').count()==1
 answer(0);answer(4);click('#next');assert p.locator('#answerMsg').inner_text()
 p.fill('#otherValue','Баллы')
 for w in [320,390,820,1320]:
  p.set_viewport_size({'width':w,'height':850})
  assert p.evaluate('document.documentElement.scrollWidth')<=w,w
 p.screenshot(path='answer.png',full_page=True)
 click('#next');assert p.locator('#question').inner_text()=='Что чаще всего?'
 answer(0);click('#next');tab(4)
 p.select_option('#versions',index=1)
 assert 'Баллы' in p.locator('#charts').inner_text()
 p.select_option('#graph','1');assert p.locator('#charts table').count()
 p.select_option('#repFilter select','opt0')
 with p.expect_download() as d:click('[onclick="exportAll()"]')
 values=list(load_workbook(d.value.path().open('rb')).active.values)
 assert len(values)==3 and values[1][6]=='Баллы' and 'Карта' in values[1][5]
 p.screenshot(path='summary.png',full_page=True)
 print('PASS rich text, limits, mixed answers, follow-up, analytics, Excel')
 tab(2);opt(0)
 p.select_option('#example','museum');click('[onclick="sample()"]')
 for i in [1,2,3]:
  opt(i);p.uncheck('#with'+str(i))
 opt(0);p.locator('.opened .unitActions').get_by_role('button',name='Копировать',exact=True).click();p.fill('#task','Где посмотреть стоимость?')
 p.locator('.node button[aria-label^="Ожидаемый ответ"]').first.click()
 second=p.inner_text('#answer')
 click('[data-open="0"]');assert second!=p.inner_text('#answer')
 tab(3);assert '1 из 2' in p.inner_text('#progress')
 click('#skip');assert p.inner_text('#question')=='Где посмотреть стоимость?'
 click('#skip');tab(4)
 assert p.locator('#versions option').count()==2
 assert p.locator('.oneAnswer').count()==2
 p.select_option('#sourceData','demo')
 click('#sections button:nth-child(2)')
 assert p.locator('.cluster svg path').count()==5
 assert p.locator('#pickPerson option').count()==120
 p.select_option('#pickPerson','120')
 assert p.locator('.oneAnswer').count()==4
 p.screenshot(path='groups.png',full_page=True)
 assert not errors,errors
 print('PASS two museum questions, one session, distinct targets')
 b.close()


