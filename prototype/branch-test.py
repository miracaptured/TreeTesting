from playwright.sync_api import sync_playwright
from pathlib import Path
from openpyxl import load_workbook
import os
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROME','/tmp/chromium'))
 p=b.new_page(viewport={'width':1360,'height':930},device_scale_factor=.6)
 p.set_default_timeout(8000)
 errors=[]
 p.on('pageerror',lambda e:(errors.append(str(e)),print('ERROR',e)))
 p.on('dialog',lambda d:d.accept())
 p.goto(Path('IA-IA-Studio.html').resolve().as_uri())
 p.evaluate('document.fonts.ready')
 def click(s):p.locator(s).first.click()
 def tab(i):p.locator('nav button').nth(i).click()
 def snap(s):p.screenshot(path=s+'.png',full_page=True)
 def node(s):p.locator('.choice').filter(has_text=s).first.click()
 def act(j,s):p.locator('.unit').nth(j).get_by_role('button',name=s,exact=True).click()
 def widths():
  for w in [320,390,820,1360]:
   p.set_viewport_size(dict(width=w,height=880))
   assert p.evaluate("document.documentElement.scrollWidth")<=w,(w,p.evaluate("Array.from(document.querySelectorAll('body *')).filter(x=>x.getBoundingClientRect().right>innerWidth+2).slice(0,5).map(x=>x.tagName+x.className)"))
 assert not errors
 tab(2);snap('build');widths()
 assert p.locator('.unit').count()==4
 click('#logicMode');click('#ruleExample');snap('rules');widths()
 assert p.locator('.ruleLine').count()==3
 tab(3);node('Покупки');node('Заказы');node('Получить чек');click('#finish')
 assert p.locator('#choices [name=ans]').count()==4
 click('.answers label');click('#next');tab(4);snap('mine')
 assert p.locator('.routeCard tbody tr').nth(1).locator('td').last.inner_text()=='1'
 tab(3);click('#skip');tab(4)
 assert p.locator('#routeChoose option').count()>=3
 p.select_option('#sourceData','routes');snap('funnel');widths()
 def row(i):return p.locator('.routeCard tbody tr').nth(i).locator('td').all_inner_texts()[1:]
 assert row(0)==['120','112','8','0'],row(0)
 assert row(1)==['21','21','0','99'],row(1)
 assert row(2)==['112','112','0','8'],row(2)
 with p.expect_download() as e:click('[onclick="downloadPaths()"]')
 data=list(load_workbook(e.value.path().open('rb')).active.values)
 assert len(data)==481
 p.select_option('#routeChoose',index=1)
 assert int(row(0)[0])<120
 print('PASS paths, rules, visibility, segmented counts, 480 Excel records')
 tab(2);click('#buildMode');act(0,'Копировать')
 assert p.locator('.unit').count()==5
 p.fill('#task','Новый вопрос')
 click('.opened .unitTop .link')
 click('[data-open="0"]')
 assert p.input_value('#task')!='Новый вопрос'
 click('#newSection');assert p.locator('.group').count()==3
 p.select_option('#newType2','3');click('#group2 .addRow button')
 p.fill('#q3','Дополнительный вопрос');click('#logicMode')
 assert p.locator('.flowBlock').count()==6
 assert not errors,errors
 print('PASS copy, section and independent text')
 tab(1);click('button[onclick="blank()"]');assert p.locator('.unit').count()==0
 p.fill('#studyName','Тест выбора')
 p.select_option('#newType0','2');click('#group0 .addRow button')
 p.fill('#q2','Чем вы пользуетесь?');click('#pasteToggle');p.fill('#options','Карта\nНаличные\nСБП');click('#pasteToggle')
 p.select_option('#pickMode','multi')
 click('#newSection');p.select_option('#newType1','3');click('#group1 .addRow button');p.fill('#q3','Почему?')
 click('#logicMode')
 def add_rule():
  p.locator('.flowBlock').first.get_by_text('＋ Переход',exact=True).click()
 add_rule()
 rule=p.locator('.ruleLine')
 rule.nth(0).locator('select[aria-label="Куда перейти"]').select_option(index=1)
 add_rule()
 rule.nth(1).locator('select[aria-label="Значение"]').select_option(label='Наличные')
 tab(3);node('Карта');node('Наличные');click('#next')
 assert p.inner_text('#question')=='Почему?'
 click('#skip');tab(2);rule.nth(1).get_by_text('Выше').click()
 tab(3);node('Карта');node('Наличные');click('#next')
 assert p.locator('.done').is_visible()
 tab(2);click('#buildMode');click('[data-open="2"]')
 p.locator('#answerRows input').nth(1).fill('Переименовано')
 tab(3);assert p.locator('#planWarn').is_visible() and p.inner_text('#planWarn')
 assert not errors,errors
 print('PASS blank, two sections, duplicate matches, priority, invalidated rule')
 tab(2);click('#buildMode')
 p.set_viewport_size(dict(width=1360,height=1850))
 grip=p.locator('.unitTop [draggable=true]').first
 grip.hover()
 p.mouse.down()
 target=p.locator('#group1 .addRow').bounding_box()
 p.mouse.move(target['x']+target['width']-50,target['y']+20,steps=16)
 p.mouse.move(target['x']+target['width']-60,target['y']+20,steps=3)
 p.mouse.up()
 assert p.locator('#group1 .unit').count()==2
 assert not errors,errors
 print('PASS drag between sections')
 b.close()

