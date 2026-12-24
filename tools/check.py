"""Nominal layout checks only. All lengths in mm. Run from any directory."""
from pathlib import Path
import csv
import sys
root = Path(__file__).resolve().parents[1]
with (root/'data/parameters.csv').open(encoding='utf-8-sig') as f:
    d = {r['name']:float(r['value']) for r in csv.DictReader(f) if r['value']}
def review(p):
    x,y = p['BaseL']/2,p['BaseW']/2
    s,l = x-p['Spacing']/2,x+p['Spacing']/2
    a,b = p['KeyX']-p['KeyW']/2,p['KeyX']+p['KeyW']/2
    checks = {
        'key vs small window':a-s-p['WindowS']/2,
        'key vs large window':l-b-p['WindowL']/2,
        'key vs grid column':min(a-x,x-b)+(p['PitchX']-p['ThreadD'])/2,
        'washer edge':min(x-1.5*p['PitchX'],y-p['PitchY'])-p['WasherD']/2,
        'key end':y-p['KeyL']/2,
        'bolt engagement':p['BoltL']-p['BaseT']-p['WasherT'],
        'ring bottom above plate':p['KeyH']-p['LowerStep'],
        'radial spring clearance':(p['SpringID']-p['GuideD'])/2,
        'open spring length':p['SpringClosed']-p['Travel'],
        'spring preload travel':p['SpringFree']-p['SpringClosed'],
        'small ring radial gap':(p['WindowS']-p['SmallOD'])/2,
        'large ring radial gap':(p['WindowL']-p['LargeOD'])/2,
    }
    checks['bolt tip clearance']=p['PlateT']-checks['bolt engagement']
    if 'SpringSolid' in p:
        checks['solid margin']=checks['open spring length']-p['SpringSolid']
    return checks

if __name__=='__main__':
    results=review(d)
    for k,v in results.items():
        print(f'{k:30} {v:6.2f} mm')
    print('Original centered key, large window gap:',review(dict(d,KeyX=d['BaseL']/2))['key vs large window'])
    print('Ring vs uncut base:',results['ring bottom above plate']-d['BaseT'],'mm; CUT WINDOWS')
    print('Coaxial spring vs key:',(d['WebH']-d['SpringOD'])/2,'mm; CHECK YZ SECTION')
    print('Nominal working / open force N:',*[round(d['SpringK']*(d['SpringFree']-d['SpringClosed']+i),3) for i in (0,d['Travel'])])
    print('Unverified:',[k for k in ('SpringSolid','ProbeBall','ProbeEWL') if k not in d])
    print('No 3D collision, tolerance or metrology certification.')
    sys.exit(int(any(v<=0 for v in results.values())))
