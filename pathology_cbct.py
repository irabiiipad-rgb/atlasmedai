"""Geometry-bound ingestion of real external CBCT pathology masks; no detector implied.
A manifest is an explicit declaration by the model adapter, not clinical validation.
"""
import json,hashlib
from pathlib import Path
import numpy as np
import SimpleITK as sitk
from scipy import ndimage
from research_cbct import same_grid
ALLOWED={'caries_3d','periapical_lesion_3d','other_pathology_3d','odontogenic_lesion_3d'}
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def ingest(source,tooth_instances,manifest):
    """Returns separate candidate regions and overlap with existing tooth regions.
    No association uses distance alone, no finding means no diagnostic exclusion.
    """
    source,manifest=Path(source),Path(manifest)
    m=json.loads(manifest.read_text())
    if m.get('clinical_use') is not False or m.get('source_sha256')!=sha(source) or m.get('modality')!='cbct_3d':raise ValueError('Source or modality mismatch')
    if not isinstance(m.get('model'),str) or not m['model'].strip() or not isinstance(m.get('model_sha256'),str) or len(m['model_sha256'])!=64:raise ValueError('Missing model provenance')
    if m.get('class') not in ALLOWED:raise ValueError('Unknown class')
    p=manifest.parent/m['mask']
    if p.resolve().parent!=manifest.parent.resolve() or m.get('mask_sha256')!=sha(p):raise ValueError('Mask path or digest mismatch')
    im=sitk.ReadImage(str(source));mask=sitk.ReadImage(str(p));teeth=sitk.ReadImage(str(tooth_instances))
    if not same_grid(im,mask) or not same_grid(im,teeth):raise ValueError('Grid mismatch')
    a=sitk.GetArrayFromImage(mask);ti=sitk.GetArrayFromImage(teeth)
    if not np.all((a==0)|(a==1)) or not np.all(np.isfinite(ti)) or not np.all((ti>=0)&(ti==np.floor(ti))):raise ValueError('Invalid mask or regions')
    reg,n=ndimage.label(a,structure=ndimage.generate_binary_structure(3,1));regions=[]
    spacing=np.array(im.GetSpacing());vol=float(spacing.prod())
    for i in range(1,n+1):
        select=reg==i;z,y,x=np.argwhere(select).mean(0)
        ids,counts=np.unique(ti[select],return_counts=True)
        overlaps=[{'region_id':int(k),'voxels':int(v)} for k,v in zip(ids,counts) if k]
        regions.append({'region_id':i,'class':m['class'],'voxels':int(select.sum()),'mask_volume_mm3':round(float(select.sum())*vol,6),'centroid_lps_mm':im.TransformContinuousIndexToPhysicalPoint((float(x),float(y),float(z))),'tooth_region_overlap':overlaps,'fdi':None,'review':'unverified'})
    return {'state':'candidates_returned' if regions else 'no_candidate_returned_not_negative_diagnosis','clinical_use':False,'model':m['model'],'source_sha256':m['source_sha256'],'regions':regions,'note':'External model mask intake only. No lesion detector executed here; overlap does not establish diagnosis or tooth attribution.'}
