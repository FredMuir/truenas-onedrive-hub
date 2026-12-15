from pathlib import Path
import subprocess,tempfile,os,time,signal,sys,base64,ssl,urllib.request,json
from keys import keys
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory() as t:
 d=Path(t);s=d/'private';user,dav=keys(s,'127.0.0.1');(s/'rclone.conf').touch()
 (d/'live').mkdir();(s/'.hub-ready').touch()
 c=d/'cloud';c.mkdir();(c/'项目').mkdir();(c/'项目/a.txt').write_text('test');(c/'hello.txt').write_text('hello')
 import access
 access.policy=s/'login.json'
 access.save_policy(user.encode())
 env=dict(os.environ,ROOT=t,RC=os.getenv('RC','rclone'),REMOTE=str(c),POLICY_DIR=str(s))
 p=subprocess.Popen([sys.executable,'hub/hub.py'],env=env)
 try:
  time.sleep(2)
  req=urllib.request.Request('https://127.0.0.1:8443/hello.txt',headers={'Authorization':'Basic '+base64.b64encode(('odread:'+dav).encode()).decode()})
  assert urllib.request.urlopen(req,context=ssl._create_unverified_context()).read()==b'hello'
  with sync_playwright() as pw:
   b=pw.chromium.launch(channel='chrome',headless=True)
   page=b.new_page(ignore_https_errors=True,http_credentials={'username':'admin','password':user})
   errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.goto('https://127.0.0.1:8444/')
   page.wait_for_selector('.row',timeout=6000)
   print(page.locator('#usage').inner_text())
   print(page.evaluate("async()=> (await (await fetch('/',{method:'POST',headers:{'X-Hub':'1'},body:JSON.stringify({op:'status'})})).json()).cache"))
   print('cache files',[(x.name,x.stat().st_size) for x in (d/'cache').rglob('*') if x.is_file()])
   page.locator('.row').first.click(button='right')
   page.get_by_text('始终保留在 NAS').click()
   page.wait_for_timeout(2500);page.reload()
   page.wait_for_selector('.row',timeout=6000)
   assert (d/'live/项目/a.txt').read_text()=='test',page.locator('body').inner_text()
   page.get_by_role('button',name='常驻管理',exact=True).click()
   print(page.locator('#items').inner_text())
   page.on('dialog',lambda dialog:dialog.accept())
   page.locator('#limit').fill('7');page.locator('#change').click();page.wait_for_timeout(1500)
   assert json.loads((s/'status.json').read_text())['limit']==7
   page.locator('#flush').click();page.wait_for_timeout(1500)
   assert urllib.request.urlopen(req,context=ssl._create_unverified_context()).read()==b'hello'
   page.locator('details summary').click()
   assert page.locator('details ol').is_visible() and not errors,errors
   b.close()
 finally:
  subprocess.run(['taskkill','/T','/F','/PID',str(p.pid)],capture_output=True);p.wait()
