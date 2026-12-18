#!/usr/bin/env python3
"""Shared JointCommerce fetcher (v1.14, Dec 13 2026). JointCommerce store menus now sit behind an AWS WAF JS challenge (plain curl gets no menu),
so this drives headless Chrome (playwright + /usr/bin/google-chrome): warm-up on a JointCommerce state page (gets the WAF token), then
same-origin fetch() of the given URLs in small batches. Used only as a fallback by the Michigan brand pipelines.
fetch_many([(url, out_path), ...], budget_s) -> {url: status}; files written only for HTTP 200. Hard time budget; never raises."""
import time, os
FETCH = "async (us)=>Promise.all(us.map(async u=>{try{const r=await fetch(u,{credentials:'include'});return [u,r.status,await r.text()]}catch(e){return [u,0,'']}}))"
def fetch_many(pairs, budget_s=240, warm='https://www.jointcommerce.com/dispensaries/state/michigan', batch=7):
    t0 = time.time(); st = {}
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b = pw.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox', '--disable-blink-features=AutomationControlled'], headless=True)
            p = b.new_page(user_agent='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36')
            p.set_default_timeout(60000)
            for a in range(3):
                try:
                    p.goto(warm, wait_until='domcontentloaded', timeout=60000); time.sleep(6 + 4 * a); break
                except Exception: pass
            out = dict(pairs)
            us = list(out)
            for i in range(0, len(us), batch):
                if time.time() - t0 > budget_s: print('jc_chrome: time budget hit', i, '/', len(us)); break
                try: res = p.evaluate(FETCH, us[i:i + batch])
                except Exception as e: print('jc_chrome batch error', e); continue
                for u, s, h in res:
                    st[u] = s
                    if s == 200 and h:
                        open(out[u] + '.tmp', 'w').write(h); os.replace(out[u] + '.tmp', out[u])
            b.close()
    except Exception as e:
        print('jc_chrome failed:', e)
    return st
if __name__ == '__main__':
    import sys
    print(fetch_many([(sys.argv[1], sys.argv[2])], 120))
