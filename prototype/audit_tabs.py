from pathlib import Path
from playwright.sync_api import sync_playwright
import os
with sync_playwright() as pw:
 b=pw.chromium.launch(**({'executable_path':os.environ['CHROME']} if 'CHROME' in os.environ else {}))
 p=b.new_page(locale='ru-RU')
 p.set_default_timeout(16000)
 errors=[]
 p.on('pageerror',lambda e: errors.append(str(e)))
 for w in [1440,390,320]:
  p.set_viewport_size(dict(width=w,height=880))
  p.goto(Path('index.html' if Path('index.html').exists() else 'IA-IA-v8.html').resolve().as_uri())
  p.get_by_role('button',name='Отчёт',exact=True).first.click()
  for name in ['Пути','Ответы','Обзор']:
   tab=p.get_by_role('button',name=name,exact=True).first
   tab.focus()
   p.keyboard.press('Enter')
   print(w,name,p.evaluate("""()=>[document.documentElement.scrollWidth,document.activeElement.tagName,document.activeElement.textContent.slice(0,20)]"""))
   assert p.evaluate("document.activeElement.textContent.trim()")==name
   assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
  assert not errors,errors
 b.close()