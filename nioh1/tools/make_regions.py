"""Write nioh1/data/mission_regions.csv: mission name -> in-game region.
Source: the community Locks sheet's region tabs (CSV exports in locksheet/), then missions that share an item map
file (mission +0x1B4) with a mission of known region."""
import csv
import glob
import os
import re

HERE = os.environ.get('LOCKSHEET_DIR', os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'community_locks_sheet'))  # holds locksheet/*.csv
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/'
TAB = {'1928092724': 'Dojo', '0': 'Kyushu Region', '1735536792': 'Chugoku Region', '1006835985': 'Kinki Region',
       '1784785020': 'Tokai Region', '1012997639': 'Sekigahara Region', '1802099259': 'Omi Region',
       '1155355680': 'Tohoku Region', '546112344': 'Siege of Osaka (Winter)', '57378586': 'Siege of Osaka (Summer)'}
FIX = {'memories of death-lillies': 'memories of death-lilies', 'the ogresss': 'the ogress',
       'the way of the onmyo: adept': 'the way of onmyo: adept'}


def norm(m):
    m = re.sub(r'\s+-\s+.*$', '', m.strip()).lower().replace('’', "'")
    return FIX.get(m, m)


region = {}
for f in glob.glob(os.path.join(HERE, 'locksheet', 'g*.csv')):
    reg = TAB[os.path.basename(f)[1:-4]]
    for r in csv.reader(open(f, encoding='utf-8')):
        b = (r + ['', ''])[1].strip()
        if b and b not in ('MISSION REWARD',) and not b.startswith('Way of the') and not re.match(r'^\d', b):
            region.setdefault(norm(b), reg)
# missions sharing an item map with a mission of known region
names = {}
for r in csv.DictReader(open(ROOT + 'data/placements.csv', encoding='utf-8')):
    ms = [m for m in r['missions'].split(' / ') if m and not m.startswith('(unnamed')]
    known = [region[norm(m)] for m in ms if norm(m) in region]
    for m in ms:
        names[norm(m)] = m
        if norm(m) not in region and known:
            region[norm(m)] = known[0]
all_names = {r['name'] for r in csv.DictReader(open(ROOT + 'data/mission_ids.csv', encoding='utf-8')) if r['name']}
with open(ROOT + 'data/mission_regions.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['mission', 'region'])
    for n in sorted(all_names):
        if norm(n) in region:
            w.writerow([n, region[norm(n)]])
print(sum(1 for n in all_names if norm(n) in region), 'of', len(all_names), 'missions placed')
print('not placed:', sorted(n for n in all_names if norm(n) not in region))
