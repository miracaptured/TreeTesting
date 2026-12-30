from playwright.sync_api import sync_playwright
from pathlib import Path
import os
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROME','/tmp/chromium'))
 errors=[]
 for w,ua,k in [(1320,'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',0),(360,'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) Mobile',1),(820,'Mozilla/5.0 (iPad; CPU OS 17_0)',2),(320,'Unknown',-1)]:
  p=b.new_page(viewport=dict(width=w,height=880),user_agent=ua,device_scale_factor=.67)
  p.set_default_timeout(3700)
  p.on('dialog',lambda d:d.accept())
  p.on('pageerror',lambda e:errors.append(str(e)))
  p.goto(Path('IA-IA-Studio.html').resolve().as_uri())
  def click(x):p.locator(x).first.click()
  def tab(i):p.locator('nav button').nth(i).click()
  def opt(i):
   if p.locator('#typesSelect').is_visible():p.select_option('#typesSelect',str(i))
   else:p.locator('#types button').nth(i).click()
  def check(n):
   assert p.evaluate("document.documentElement.scrollWidth")<=w,(w,n)
   p.screenshot(path=n+str(w)+'.png',full_page=True)
  tab(2)
  assert p.evaluate('deviceKind()')==k
  click('#device'+str(max(k,0)));tab(3)
  assert p.is_hidden('#next') and p.is_hidden('#skip') and p.evaluate('!mine.length')
  click('#choices .btn');click('#device'+str(max(k,0)))
  if k>=0:click('#device'+str((k+1)%3))
  tab(3);assert p.is_visible('#skip');click('#exitPreview')
  opt(1);click('[onclick="largeSet()"]');check('config')
  for j,kind in enumerate(['closed','open','hybrid']):
   p.select_option('#kind',kind);p.select_option('#layoutPick',str(j))
   click('#edit1 .btn');assert p.locator('#choices .seg').count()==0
   if j: p.fill('#newCat','Своя');click('#choices .btn')
   check('sort'+str(j))
   if j==0:
    if w==1320:
     p.locator('#tile0').drag_to(p.locator('.shelves .bucket').first)
     assert p.evaluate('board[0]===0')
    click('#tile1');click('.shelves .place');assert p.evaluate('board[1]===0')
    click('[onclick="revertMove()"]');assert p.evaluate('board[1]===-1')
    click('#tile1');click('.shelves .place')
   if j==1:
    click('.destinations button');click('.reviewDeck summary');click('.reviewDeck button');assert p.evaluate('board[0]===-1')
    click('.destinations button')
   if j==2:
    p.fill('#choices input[type=search]','Статус заказа')
    p.select_option('#sel0',label='Своя')
   click('#next');assert p.evaluate('mine.at(-1).answer.length===48')
   tab(2)
  opt(2);check('editQ')
  p.locator('#edit2 details summary').click();p.select_option('#correct',index=1);click('[onclick="moreOpt()"]')
  p.locator('#answerRows input').last.fill('Не знаю');assert p.input_value('#correct')=='Очень легко'
  for style in ['list','scale']:
   p.select_option('#answerStyle',style);click('#edit2 .btn');click('#choices label');check(style)
   click('#next');assert p.evaluate('mine.at(-1).answer')=='Очень легко';tab(2)
  print('PASS',w,k,errors)
  assert not errors,errors
  p.close()
 b.close()

