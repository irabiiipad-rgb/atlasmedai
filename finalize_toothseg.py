"""Finish the two-branch research experiment using the upstream postprocessing."""
import argparse,json,sys
from pathlib import Path
import numpy as np
import SimpleITK as sitk
from scipy.stats import multivariate_normal
from research_cbct import same_grid, labels, compare
from toothseg_adapter import fdi

def finalize(run,repo):
    run,repo=Path(run).resolve(),Path(repo).resolve()
    sys.path.insert(0,str(repo))
    from toothseg.toothseg.postprocess_predictions.border_core_to_instances import load_convert_semantic_to_instance_save
    from toothseg.toothseg.postprocess_predictions.assign_mincost_tooth_labels import process_case
    img=sitk.ReadImage(str(run/'source.nii.gz'))
    for k in ('instances','resized','final'):(run/k).mkdir(exist_ok=True)
    load_convert_semantic_to_instance_save(str(run/'border/case.nii.gz'),str(run/'instances/case.nii.gz'),16,0,True,16)
    ins=sitk.ReadImage(str(run/'instances/case.nii.gz'))
    res=sitk.Resample(ins,img,sitk.Transform(),sitk.sitkNearestNeighbor,0,ins.GetPixelID())
    instfile=run/'resized/case.nii.gz';sitk.WriteImage(res,str(instfile))
    if np.any(sitk.GetArrayViewFromImage(res)):
        pair=json.loads((repo/'toothseg/datasets/toothfairy2/fdi_pair_distrs.json').read_text())
        normals=[[None if i//16!=j//16 else multivariate_normal(mean=pair['means'][i][j][:2],cov=np.array(pair['covs'][i][j])[:2,:2]) for j in range(32)] for i in range(32)]
        process_case(run/'semantic',run/'final',normals,True,instfile)
    else:sitk.WriteImage(res,str(run/'final/case.nii.gz'))
    final=sitk.ReadImage(str(run/'final/case.nii.gz'))
    f=labels(final,img,32)
    sem=labels(sitk.ReadImage(str(run/'semantic/case.nii.gz')),img,32)
    a=labels(sitk.ReadImage(str(run/'dental.nii.gz')),img,5)
    ref=labels(sitk.ReadImage(str(run/'reference.nii.gz')),img,255)
    r={'case':'STS-3D-Tooth ROI_L_017','clinical_use':False,'scope':'ROI partiel; inférence CPU expérimentale, deux branches + post-traitement amont, TTA désactivée','source_grid':list(img.GetSize()),'spacing_mm':list(img.GetSpacing()),'labels_reference':[int(x) for x in np.unique(ref) if x],'numbering_validated':False,'instance_candidates':[{ 'class':int(x),'fdi':fdi(int(x)),'voxels':int((f==x).sum()) } for x in np.unique(f) if x],'instance_regions_before_correction':int(len(np.unique(sitk.GetArrayViewFromImage(res)))-1),'dice_binary':{'DentalSegmentator':compare(np.isin(a,[3,4]),ref>0),'ToothSeg_semantic':compare(sem>0,ref>0),'ToothSeg_corrected':compare(f>0,ref>0)},'pathology_3d':'not evaluated','treatment_plan':'not generated'}
    (run/'final_report.json').write_text(json.dumps(r,indent=2))
    print(json.dumps(r,indent=2))
    return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run');p.add_argument('repo');a=p.parse_args();finalize(a.run,a.repo)
