"""Generate the V1 research case viewer. Explicit non-clinical result states."""
import argparse,base64,json
from pathlib import Path
import numpy as np
import SimpleITK as sitk
from research_cbct import labels, compare
from toothseg_adapter import fdi
from mesh_viewer import generate
COLORS=['#f7c45f','#52c9d7','#cf94ff','#f68b9e','#78de9e','#81a9ff','#f1e171','#e5a172']

def build(run,out,manifests=(),demo_overlay=False):
    run,out=Path(run),Path(out)
    out.mkdir(parents=True,exist_ok=True)
    source=sitk.ReadImage(str(run/'source.nii.gz'))
    a=labels(sitk.ReadImage(str(run/'dental.nii.gz')),source,5)
    ref=labels(sitk.ReadImage(str(run/'reference.nii.gz')),source,255)
    sem=labels(sitk.ReadImage(str(run/'semantic/case.nii.gz')),source,32)
    final=labels(sitk.ReadImage(str(run/'final/case.nii.gz')),source,32) if (run/'final/case.nii.gz').exists() else None
    corrected=final is not None
    instances=None;regions=[]
    if corrected:
        with np.load(run/'final/case.npz',allow_pickle=False) as z:
            instances=np.asarray(z['seg']).transpose(2,1,0)
        if instances.shape!=final.shape or np.any(instances<0) or np.any(instances>65535):
            raise ValueError('Invalid upstream instance map')
        instances=instances.astype(np.uint16)
        for region in np.unique(instances):
            if not region:continue
            group=np.unique(final[instances==region])
            if len(group)!=1:raise ValueError('Nonuniform corrected class for instance')
            if group[0]:
                regions.append({'region':int(region),'class':int(group[0]),'fdi':fdi(int(group[0])),'voxels':int((instances==region).sum())})
            else:instances[instances==region]=0
        if not np.array_equal(instances>0,final>0):raise ValueError('Instance coverage mismatch')
    tooth=final if corrected else sem
    r={'case':'STS-3D-Tooth ROI_L_017','clinical_use':False,'scope':'ROI partiel, 40 × 40 × 60 mm','geometry':{'size_xyz':source.GetSize(),'spacing_mm':source.GetSpacing(),'origin':source.GetOrigin(),'direction':source.GetDirection()},'toothseg_mode':'Deux branches + autocorrection amont (CPU expérimental)' if corrected else 'Branche sémantique brute uniquement','reference_coverage':'Référence binaire, couverture partielle; numérotation non validée','scores':{'anatomy':compare(np.isin(a,[3,4]),ref>0),'semantic':compare(sem>0,ref>0),'corrected':compare(final>0,ref>0) if corrected else None},'candidate_fdi':[{'number':fdi(int(x)),'class':int(x),'voxels':int((tooth==x).sum())} for x in np.unique(tooth) if x],'instance_regions':regions,'duplicate_fdi':sorted({x['fdi'] for x in regions if sum(y['fdi']==x['fdi'] for y in regions)>1}),'pathology_3d':{'state':'not_evaluated','findings':None},'treatment_plan':{'state':'not_generated','items':None},'review_required':True}
    if corrected:
        from dental_measurements import region_measurements
        metrics=region_measurements(instances,source)
        for row in regions:row['geometry_metrics']=metrics[row['region']]
    from pathology_cbct import sha
    r['source_sha256']=sha(run/'source.nii.gz')
    overlays=[];fusion=None
    if manifests or demo_overlay:
        if not corrected:raise ValueError('Corrected ToothSeg instances required for fusion')
        from pathology_fusion import prepare
        overlays,fusion=prepare(run/'source.nii.gz',instances,regions,manifests,demo_overlay)
        r['overlay_research']=fusion
        # A synthetic marker never changes pathology status.
        if manifests:r['pathology_3d']={'state':'external_masks_unverified','findings':None}
    (out/'case_report.json').write_text(json.dumps(r,indent=2))
    np.savez_compressed(out/'model_layers.npz',anatomy=a,semantic_teeth=sem,**({'corrected_teeth':final,'tooth_instances':instances} if corrected else {}),spacing=source.GetSpacing(),origin=source.GetOrigin(),direction=source.GetDirection())
    raw=sitk.GetArrayFromImage(source)
    # preserve voxel intensity range, compact signed int16 transmitted to viewer
    raw=np.clip(raw,-32768,32767).astype('<i2')
    def enc(v):return base64.b64encode(np.ascontiguousarray(v).tobytes()).decode()
    d={'shape':a.shape,'raw':enc(raw),'anatomy':enc(a),'tooth':enc(tooth),'reference':enc((ref>0).astype(np.uint8)),'report':r,'colors':COLORS}
    d['instance_labels']=enc(instances.astype('<u2')) if corrected else None
    d['overlay_regions']=[{**{k:v for k,v in layer.items() if k!='mask'},'binary':enc(layer['mask'].astype(np.uint8))} for layer in overlays]
    template=(Path(__file__).parent/'mpr_template.html').read_text()
    template=template.replace('__V14_CONTROLS__',(Path(__file__).parent/'report_controls_v14.html').read_text()).replace('__V14_SCRIPT__',(Path(__file__).parent/'report_v14.js').read_text())
    (out/'mpr.html').write_text(template.replace('__DATA__',json.dumps(d,separators=(',',':')).replace('<',chr(92)+'u003c')))
    generate(out/'model_layers.npz',out/'mpr.html',out,overlays,fusion)
    return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run');p.add_argument('output');p.add_argument('--overlay-manifest',action='append',default=[]);p.add_argument('--demo-overlay',action='store_true');a=p.parse_args();print(json.dumps(build(a.run,a.output,a.overlay_manifest,a.demo_overlay),indent=2))
