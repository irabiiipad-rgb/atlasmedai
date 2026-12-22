"""Independent overlays on a research CBCT. No detector and no diagnostic attribution."""
from pathlib import Path
import json,re
import numpy as np
import SimpleITK as sitk
from scipy import ndimage
from pathology_cbct import sha, ALLOWED
from research_cbct import same_grid
COLORS=('#ff4da6','#ffb54a','#ae8cff','#44cee4')
SOURCE_SHA='78268044049b45519f3216f1e14c026ead12ecacc4646c7249d88e27743da3a9'

def _binary(im,source):
    if im.GetDimension()!=3 or im.GetNumberOfComponentsPerPixel()!=1 or not same_grid(source,im):
        raise ValueError('Overlay is not aligned with the source CBCT')
    a=sitk.GetArrayFromImage(im)
    if not np.isin(a,[0,1]).all():raise ValueError('Only binary overlays accepted')
    return a.astype(bool)

def _regions(mask,instances,source,kind,cls,layer,number_map):
    lab,n=ndimage.label(mask)
    if n>12:raise ValueError('More than 12 components: reduce or review offline')
    if n==0:return []
    rows=[]
    for i in range(1,n+1):
        m=lab==i
        pts=np.argwhere(m); center=pts.mean(0)
        # A representative foreground voxel, not the possibly exterior centroid.
        target=pts[np.argmin(((pts-center)**2).sum(1))]
        overlaps=[]
        keys,counts=np.unique(instances[m],return_counts=True)
        for k,count in zip(keys,counts):
            if k:
                overlaps.append({'region':int(k),'candidate_fdi':number_map.get(int(k)), 'voxels':int(count)})
        count=len(pts)
        rows.append({'id':f'path-{layer}-{i}','layer':layer,'component':i,'class':cls,'data_kind':kind,
                     'label':('Repère artificiel' if kind=='synthetic_test' else 'Candidat externe')+f' {layer+1}.{i}',
                     'color':COLORS[layer%len(COLORS)],'voxels':count,
                     'mask_volume_mm3':round(float(count*np.prod(source.GetSpacing())),3),
                     'centroid_lps_mm':list(source.TransformContinuousIndexToPhysicalPoint(tuple(float(v) for v in center[::-1]))),
                     'target_zyx':[int(x) for x in target], 'tooth_region_overlap':overlaps,
                     'assigned_fdi':None,'review':'not_applicable_synthetic' if kind=='synthetic_test' else 'unverified',
                     'mask':m})
    return rows

def prepare(source_path, instances, regions, manifests=(), demo=False):
    source_path=Path(source_path)
    if sha(source_path)!=SOURCE_SHA:raise ValueError('Only the pinned public research ROI is supported by this viewer')
    source=sitk.ReadImage(str(source_path));shape=source.GetSize()[::-1]
    if instances.shape!=shape or not np.issubdtype(instances.dtype,np.integer) or np.any(instances<0):
        raise ValueError('Incorrect instance map')
    number_map={x['region']:x['fdi'] for x in regions}
    if set(number_map)!=set(np.unique(instances))-{0}:raise ValueError('Tooth metadata mismatch')
    if demo and manifests:raise ValueError('Synthetic markers and external predictions cannot be mixed')
    if len(manifests)>4:raise ValueError('Maximum 4 overlay layers')
    layers=[]; summaries=[]
    if demo:
        # Deliberately simple geometric calibration markers; no lesion label and no AI output.
        zz,yy,xx=np.ogrid[:shape[0],:shape[1],:shape[2]]
        for j,(center,radius) in enumerate([((55,60,89),7),((105,40,49),9)]):
            mask=((zz-center[0])**2+(yy-center[1])**2+(xx-center[2])**2)<=radius**2
            layers+=_regions(mask,instances,source,'synthetic_test','geometric_test_marker',j,number_map)
            summaries.append({'layer':j,'class':'geometric_test_marker','model':None,'data_kind':'synthetic_test'})
    else:
        for j,mp in enumerate(manifests):
            mp=Path(mp);m=json.loads(mp.read_text())
            if m.get('clinical_use') is not False or m.get('data_kind')!='external_research_prediction' or m.get('modality')!='cbct_3d' or m.get('source_sha256')!=SOURCE_SHA or m.get('class') not in ALLOWED:
                raise ValueError('Invalid external overlay manifest')
            if not isinstance(m.get('model'),str) or not m['model'].strip() or not re.fullmatch('[a-f0-9]{64}',str(m.get('model_sha256',''))) or not isinstance(m.get('rights_reference'),str) or not m['rights_reference'].strip():
                raise ValueError('Missing declared model provenance or rights')
            mask_path=(mp.parent/m['mask']).resolve()
            if mask_path.parent!=mp.parent.resolve() or sha(mask_path)!=m.get('mask_sha256'):
                raise ValueError('Mask path or digest mismatch')
            mask=_binary(sitk.ReadImage(str(mask_path)),source)
            layers+=_regions(mask,instances,source,'external_research_prediction',m['class'],j,number_map)
            summaries.append({k:m[k] for k in ('model','model_sha256','class','data_kind','mask_sha256','rights_reference')}|{'layer':j})
    if len(layers)>12:raise ValueError('Maximum 12 regions in portable viewer')
    state='synthetic_overlay_test' if demo else 'external_masks_unverified' if manifests else 'not_evaluated'
    report={'state':state,'clinical_use':False,'source_sha256':SOURCE_SHA,'layers':summaries,
            'regions':[{k:v for k,v in row.items() if k!='mask'} for row in layers],
            'note':'Synthetic geometric markers; NOT PATHOLOGIES.' if demo else 'External mask declarations only; no detector executed; no clinical interpretation; empty mask does not exclude disease.'}
    return layers,report
