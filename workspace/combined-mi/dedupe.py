"""Duplicate-listing cleanup shared by build_combined.py, the app export and the Telegram bot.
Two rows are the same listing when brand + store + product type + normalised name + normalised size match
(a different size, strain or type is NEVER merged).  Best row wins: lowest price, then bigger deal tag
(pc, then w), then in stock, then first listed.
  dedupe_tables(d)  - drop same-table duplicates (in place); returns count dropped
  mark_global(d)    - flag cross-table copies with r['dg']=1 so global lists (search/top/nearest) skip them;
                      table views keep every row so brand views (e.g. 710 Labs 'Biggest discounts') stay whole
Both are idempotent."""
import re

def _nname(n):
    return re.sub(r'[^a-z0-9]+', ' ', (n or '').lower()).strip()

def _nsize(s):
    s = (s or '').lower().replace(' ', '')
    m = re.fullmatch(r'(\d+(?:\.\d+)?)(g|mg|oz|ml)', s)
    if m:
        v = float(m.group(1)); return ('%g' % v) + m.group(2)
    return s

def key(bi, r):
    return (bi, r.get('s'), r.get('t'), _nname(r.get('n')), _nsize(r.get('sz')))

def _rank(r, order):
    return (r.get('p') if r.get('p') is not None else 1e9, -(r.get('pc') or 0), -(r.get('w') or 0), 0 if r.get('st') == 1 else 1, order)

def dedupe_tables(d):
    dropped = 0
    for bi, b in enumerate(d['brands']):
        for t in b['tables']:
            best = {}
            for i, r in enumerate(t['rows']):
                k = key(bi, r); rk = _rank(r, i)
                if k not in best or rk < best[k][0]: best[k] = (rk, i)
            keep = {v[1] for v in best.values()}
            if len(keep) != len(t['rows']):
                dropped += len(t['rows']) - len(keep)
                t['rows'] = [r for i, r in enumerate(t['rows']) if i in keep]
    return dropped

def mark_global(d):
    hidden = 0
    for bi, b in enumerate(d['brands']):
        best = {}
        for ti, t in enumerate(b['tables']):
            for i, r in enumerate(t['rows']):
                r.pop('dg', None)
                k = key(bi, r); rk = _rank(r, (ti, i))
                if k not in best or rk < best[k][0]: best[k] = (rk, id(r))
        for t in b['tables']:
            for r in t['rows']:
                if best[key(bi, r)][1] != id(r): r['dg'] = 1; hidden += 1
    return hidden

def old_global_count(d):
    seen = set(); n = 0
    for bi, b in enumerate(d['brands']):
        for t in b['tables']:
            for r in t['rows']:
                k = (bi, r['n'], r['sz'], r['p'], r['s'], r['u'])
                if k not in seen: seen.add(k); n += 1
    return n
