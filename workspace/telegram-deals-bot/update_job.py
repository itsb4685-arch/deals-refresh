#!/usr/bin/env python3
"""On-demand menu refresh for the Telegram bot (/update). Also usable by hand: python3 update_job.py

Runs the 8 brand pipelines and the Weedmaps step (weedmaps-mi/run_all.sh) in parallel, then combined-mi build_combined.py, update_distances.py, build_combined.py again
(which rewrites bot_data.json), then alerts.py. Never touches the Pages and never runs --mark-published or writes *.published.* files.

Lock: exclusive flock on /workspace/combined-mi/.refresh.lock for the whole run. The scheduled routine should take the same lock
(e.g. `flock /workspace/combined-mi/.refresh.lock -c '...'`) or at least wait while it is held.
A brand whose pipeline fails (non-zero exit, or its output files missing/unreadable/empty) gets its previous data files restored.
Writes a JSON result to the path given by --result.
"""
import argparse, concurrent.futures as cf, fcntl, json, os, shutil, subprocess, sys, time, datetime, zoneinfo

W = '/workspace'
LOCK = f'{W}/combined-mi/.refresh.lock'
ET = zoneinfo.ZoneInfo('America/New_York')
BRANDS = {   # brand -> (folder, output files that feed the combined build / its Page)
    '710 Labs': ('710labs-mi', ['final.json', 'norm.json', 'rows.json', 'jcrows.json', 'jcstores.json', 'data.ts', 'conc_block.ts']),
    'Fear of Boof': ('fearofboof-mi', ['final.json', 'data.ts']),
    'Super Dope': ('superdope-mi', ['final.json', 'data.ts', 'wm_listings.json']),
    'STIIIZY': ('stiiizy-mi', ['final.json', 'norm.json', 'data.ts']),
    'Bodega Boyz': ('bodegaboyz-mi', ['final.json', 'data.ts']),
    'Muha Meds': ('muhameds-mi', ['rows.json', 'summary.json', 'data.ts']),
    'Clout King': ('cloutking-mi', ['rows.json', 'summary.json', 'data.ts']),
    'Monopoly Melts': ('monopolymelts-mi', ['rows.json', 'summary.json', 'data.ts']),
    'Flight': ('flight-mi', ['rows.json']),
    'Backpack Boyz': ('backpackboyz-mi', ['rows.json']),
    'v1.9 brands (Cookies, Peak Extracts, Covert, Kiva, Wyld, Lost Farm)': ('brands19-mi', ['rows.json']),
    'v1.10 heady brands (19, Weedmaps)': ('heady-mi', ['rows.json']),
    'Weedmaps': ('weedmaps-mi', ['rows.json', 'listings.json', 'qty.json', 'osrm_cache.json']),   # Weedmaps menus (5 brands) + Joyology Dutchie counts, ~4-5 min
    'Dutchie (Michigan stores)': ('dutchie-mi', ['rows.json', 'listings.json']),   # Dec 18 2026: Dutchie menus, main replacement for JointCommerce (25 min cap in run_all.sh)
}
SNAP = f'{W}/telegram-deals-bot/state/update_snapshot'


def log(*a):
    print(datetime.datetime.now(ET).strftime('%H:%M:%S'), *a, flush=True)


def snapshot():
    shutil.rmtree(SNAP, ignore_errors=True)
    for brand, (folder, files) in BRANDS.items():
        os.makedirs(f'{SNAP}/{folder}', exist_ok=True)
        for f in files:
            src = f'{W}/{folder}/{f}'
            if os.path.exists(src): shutil.copy2(src, f'{SNAP}/{folder}/{f}')


def n_items(d):
    if isinstance(d, list): return len(d)
    if isinstance(d, dict):
        ls = [len(d[k]) for k in ('rows', 'deals', 'items', 'products', 'stores') if isinstance(d.get(k), list)]
        return sum(ls) if ls else len(d)
    return 0


def outputs_ok(folder, files):
    # v1.14 (Dec 13, 2026): also fails a run whose output shrank to under 40% of the last good one (e.g. a JointCommerce fetch that
    # silently returned 0 menus and wrote an empty final.json); then the previous data is restored.
    main = [f for f in files if f.endswith('.json') and f not in ('jcstores.json', 'wm_listings.json')]
    for f in main:
        p = f'{W}/{folder}/{f}'
        try:
            d = json.load(open(p))
            if not d: return False
            sp = f'{SNAP}/{folder}/{f}'
            if os.path.exists(sp):
                n0 = n_items(json.load(open(sp)))
                if n0 >= 20 and n_items(d) < 0.4 * n0:
                    log(f'{folder}/{f}: {n_items(d)} entries vs {n0} last good -> treated as failed'); return False
        except Exception:
            return False
    return True


def restore(folder, files):
    for f in files:
        src = f'{SNAP}/{folder}/{f}'
        if os.path.exists(src): shutil.copy2(src, f'{W}/{folder}/{f}')


def run_brand(brand):
    folder, files = BRANDS[brand]
    t = time.time()
    try:
        r = subprocess.run(['bash', f'{W}/{folder}/run_all.sh'], cwd=f'{W}/{folder}', capture_output=True, text=True, timeout=1500 if folder in ('brands19-mi', 'heady-mi') else 900)
        ok = r.returncode == 0 and outputs_ok(folder, files)
        err = (r.stderr or r.stdout or '')[-400:]
    except subprocess.TimeoutExpired:
        ok, err = False, 'timeout'
    if not ok: restore(folder, files)
    log(f'{brand}: {"ok" if ok else "FAILED (previous data kept)"} in {time.time() - t:.0f}s' + ('' if ok else f' :: {err.strip()[-200:]}'))
    return brand, ok


def step(cmd, cwd, timeout=900):
    t = time.time()
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    log(' '.join(cmd), 'exit', r.returncode, f'{time.time() - t:.0f}s')
    if r.returncode != 0: log((r.stderr or r.stdout)[-600:])
    return r.returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--result', default=f'{W}/telegram-deals-bot/state/update_result.json')
    ap.add_argument('--no-alerts', action='store_true')
    a = ap.parse_args()
    os.makedirs(os.path.dirname(LOCK), exist_ok=True)
    lf = open(LOCK, 'a+')
    try:
        fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        json.dump(dict(ok=False, busy=True), open(a.result, 'w')); log('another refresh holds the lock'); sys.exit(3)
    lf.seek(0); lf.truncate(); lf.write(json.dumps(dict(pid=os.getpid(), started=time.time(), by='bot /update'))); lf.flush()
    t0 = time.time()
    res = dict(ok=False, failed=[], started=t0)
    try:
        snapshot()
        with cf.ThreadPoolExecutor(len(BRANDS)) as ex:
            for brand, ok in ex.map(run_brand, list(BRANDS)):
                if not ok: res['failed'].append(brand)
        c = f'{W}/combined-mi'
        ok = step(['python3', 'build_combined.py'], c)
        if ok: step(['python3', 'update_distances.py'], c)
        if ok: ok = step(['python3', 'build_combined.py'], c)
        if ok and not a.no_alerts: step(['python3', 'alerts.py'], f'{W}/telegram-deals-bot')
        res['ok'] = ok
    except Exception as e:
        res['error'] = f'{type(e).__name__}: {e}'; log(res['error'])
    res['seconds'] = round(time.time() - t0, 1)
    res['finished'] = time.time()
    tmp = a.result + '.tmp'; json.dump(res, open(tmp, 'w')); os.replace(tmp, a.result)
    log('done', res)
    fcntl.flock(lf, fcntl.LOCK_UN)


if __name__ == '__main__':
    main()
