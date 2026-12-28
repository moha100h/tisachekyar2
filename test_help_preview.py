from playwright.sync_api import sync_playwright
with sync_playwright() as pl:
 b=pl.chromium.launch(args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(viewport={'width':390,'height':850});p.set_default_timeout(10000);errors=[];p.on('pageerror',lambda e:errors.append(str(e)));p.goto('http://localhost:8234/demo/open');p.click('#skip');p.wait_for_selector('#tour',state='hidden');p.click('.burger');p.click('#drawer a[href="/help"]');p.wait_for_selector('.manual')
 for width in [390,320,1280]:
  p.set_viewport_size({'width':width,'height':820});p.wait_for_timeout(200)
  for j in range(10):
   q=p.locator('details').nth(j)
   if not q.get_attribute('open') and q.get_attribute('open')==None:q.locator('summary').click()
   assert q.locator('.lessonArt').is_visible();assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
   if j==1:
    p.evaluate('scrollTo(0,0)');p.wait_for_timeout(350);p.screenshot(path=f'help{width}.png')
  p.click('#replay');p.wait_for_selector('#tour[open]')
  for j in range(5):
   assert p.locator('#stepArt .lessonArt:visible').count()==1
   assert p.eval_on_selector('#tour','d=>d.scrollWidth<=d.clientWidth')
   if j==4 and width==390:p.wait_for_timeout(350);p.screenshot(path='end25.png')
   p.click('#forward')
  print('PASS',width,'ten chapters, replay, five tour scenes',flush=True)
 assert not errors,errors
 b.close()
