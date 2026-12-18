"""710 Labs concentrate quality classifier (shared by combined-mi/build_combined.py, 710labs-mi/gen_ts.py and the Telegram bot export).

Only labels that 710 Labs itself documents are used (sources in TIER_NOTES / README):
  * Persy line = black-box "best of the best" (710labs.com/why-batch-pricing, /collection). Persy Water Hash, Rosin, Sauce, Badder, Pod, Doink.
  * Live Rosin line (white box) = good, consistent, but "doesn't reach our Persy distinction" (710labs.com/collection, /live-rosin). First Press = Live Rosin; Second Press = the cheaper re-press (710labs.com/live-rosin).
  * Close Friends (Persy Thumbprint / Neapolitan / 2g jars) = batches that exceed the Tier 1 Persy classification (710labs.com/colorado, retailer copy of 710's text).
  * Numbered Tier 1-4 (Tier 1 best ... Tier 4) printed on 710 labels (710labs.com/archive/terps-tiers-how-to-shop; hashwriter.org buyer's guide).
Anything that does not state one of these in its name/format is "Unspecified" -- never guessed.

classify(name, fmt='') -> dict(line, tier, ty)   (all ints; see LINE/TYPE below)
  line: 0 Unspecified, 1 Live Rosin / 1st press, 2 2nd press, 3 Persy, 4 Close Friends
  tier: 0 none stated, 1..4 numbered tier stated in the name ("Tier 2", "T2")
  ty  : index into TYPES
grade(line, tier) -> primary grade index into GRADES (0 = best)
"""
import re

LINES = ['Unspecified', 'Live Rosin (1st press)', '2nd Press', 'Persy', 'Close Friends']
TYPES = ['Unspecified', 'Rosin', 'Badder', 'Sauce', 'Water Hash', 'Thumbprint / Close Friends jar', 'Disposable vape', 'Doink (infused pre-roll)']
# primary grade, best first (used for the filter, the badge and the default sort)
GRADES = ['Close Friends', 'Persy', 'Tier 1', 'Tier 2', 'Tier 3', 'Tier 4', 'Live Rosin (1st press)', '2nd Press', 'Unspecified']
GRADE_SHORT = ['CF', 'Persy', 'T1', 'T2', 'T3', 'T4', 'Live', '2nd', '?']

def classify(name, fmt=''):
    s = f'{fmt} {name}'.lower()
    line = 0
    if re.search(r'close friends|thumb ?print|neapolitan', s): line = 4
    elif re.search(r'\bper?s[yi]\b|\bpersy', s): line = 3
    elif re.search(r'2nd press|second press', s): line = 2
    elif re.search(r'1st press|first press|live rosin', s): line = 1
    tier = 0
    m = re.search(r'\btier\s*([1-4])\b|\bt([1-4])\b', s)
    if m: tier = int(m.group(1) or m.group(2))
    if re.search(r'disposable', s): ty = 6
    elif 'doink' in s: ty = 7
    elif 'badder' in s: ty = 2
    elif 'sauce' in s: ty = 3
    elif re.search(r'water hash|persy water|water persy|close friends water', s): ty = 4
    elif line == 4: ty = 5
    elif re.search(r'rosin|\b(1st|2nd|first|second) press', s): ty = 1
    else: ty = 0
    return dict(line=line, tier=tier, ty=ty)

def grade(line, tier):
    if line == 4: return 0
    if line == 3: return 1
    if tier: return 1 + tier
    if line == 1: return 6
    if line == 2: return 7
    return 8

def code(c):
    """compact int: line*100 + tier*10 + type"""
    return c['line'] * 100 + c['tier'] * 10 + c['ty']

def decode(n):
    return dict(line=n // 100, tier=(n // 10) % 10, ty=n % 10)

def badge(n):
    c = decode(n); g = grade(c['line'], c['tier'])
    b = GRADE_SHORT[g]
    if g == 1 and c['tier']: b += f" T{c['tier']}"
    if g in (2, 3, 4, 5) and c['line'] == 2: b += ' (2nd)'
    return b
