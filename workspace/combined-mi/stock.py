"""Stock status per listing, read from the raw source files the brand pipelines already download (no extra requests).

Findings (Dec 11, 2026): none of the sources publishes an exact quantity.
 - JointCommerce menu pages embed the menu JSON: each listing has "in_stock": true/false (no count).
 - live.710labs.com shop pages: schema.org offers with "availability" InStock / OutOfStock (no count).
 - Weedmaps menu JSON (Super Dope): no stock or inventory field; "quantity" there is the package size.
Returns 1 = in stock, 0 = out of stock, None = unknown. Never estimates.
"""
import glob, json, re

W = '/workspace'
_JC = re.compile(r'"in_stock":(true|false).*?"path":"([^"]+)"')
_LIVE = re.compile(r'"availability":"https?:\\/\\/schema\.org\\/(\w+)".{0,400}?"url":"([^"]+)"', re.S)


def index():
    idx = {}
    for f in glob.glob(f'{W}/*/jcs/*.html') + glob.glob(f'{W}/*/raw/menus/*.html'):
        try: h = open(f, errors='ignore').read().replace('\\"', '"')
        except OSError: continue
        for m in _JC.finditer(h):
            idx['https://www.jointcommerce.com' + m.group(2)] = 1 if m.group(1) == 'true' else 0
    for f in glob.glob(f'{W}/710labs-mi/stores/*.html'):
        try: h = open(f, errors='ignore').read()
        except OSError: continue
        for m in re.finditer(r'"availability":"https?:\\/\\/schema\.org\\/(\w+)"', h):
            seg = h[m.end():m.end() + 600]
            u = re.search(r'"url":"([^"]+)"', seg)
            if u: idx[u.group(1).replace('\\/', '/')] = 1 if m.group(1) == 'InStock' else 0
    return idx
