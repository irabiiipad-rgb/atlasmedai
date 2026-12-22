"""Build an offline workspace from known research outputs. Does not combine unrelated cases."""
import argparse,base64,json
from pathlib import Path
from pathology_pano import sha
def build(pano,cbct,out):
    pano,cbct,out=Path(pano),Path(cbct),Path(out)
    cases=[]
    for p in sorted(pano.glob('A_L_*.json')):
        r=json.loads(p.read_text());im=p.with_suffix('.png')
        if r['clinical_use'] is not False or r['case_id']!=p.stem or r['source_sha256']!=sha(im) or r['modality']!='panoramic_2d':raise ValueError('Invalid research case')
        r['image']='data:image/png;base64,'+base64.b64encode(im.read_bytes()).decode();cases.append(r)
    r=json.loads(cbct.read_text())
    if r['clinical_use'] is not False or r['pathology_3d']['state']!='not_evaluated':raise ValueError('Unexpected CBCT status')
    data={'panoramics':cases,'cbct':r}
    out.write_text((Path(__file__).parent/'pathology_workspace.html').read_text().replace('__DATA__',json.dumps(data,separators=(',',':'))))
    return len(cases)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('panoramics');p.add_argument('cbct_report');p.add_argument('output');a=p.parse_args();print(build(a.panoramics,a.cbct_report,a.output))
