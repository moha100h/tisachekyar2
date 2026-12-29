from playwright.sync_api import sync_playwright
with sync_playwright() as pl:
 b=pl.chromium.launch(args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(viewport={'width':390,'height':850});p.set_default_timeout(20000);errors=[];p.on('pageerror',lambda e:errors.append(str(e)));base='http://localhost:8234';p.goto(base+'/demo/open');p.click('#skip');p.wait_for_selector('#tour',state='hidden')
 for path in ['/','/?page=ledger','/?page=people','/?page=projects','/?page=reports','/settings','/alerts','/branding','/security','/batch','/bin','/help','/exchanges','/exchanges?tab=renew','/exchanges?tab=archive']:
    assert p.goto(base+path).ok;p.evaluate('document.fonts.ready')
    for width in [320,390,768,1024,1280]:
        p.set_viewport_size({'width':width,'height':850});p.wait_for_timeout(100)
        if not p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'):
            print('OVERFLOW',path,width,p.evaluate('document.documentElement.scrollWidth'),flush=True);errors.append((path,width))
    print('checked',path,flush=True)
 b.close();assert not errors,errors;print('PASS 75 layout checks')
