"""Research-only binary CBCT lesion segmentation dataset preparation and evaluation.
No clinical model or ground truth is manufactured; demo data is explicitly synthetic.
"""
import argparse, json, re, shutil
from pathlib import Path
import numpy as np
import SimpleITK as sitk
from scipy import ndimage
from scipy.optimize import linear_sum_assignment
from pathology_cbct import sha
from research_cbct import same_grid

NAME = "Dataset742_DentalLesions"
CLASSES = {"odontogenic_lesion_3d", "periapical_lesion_3d", "caries_3d"}
PARTS = {"train", "val", "test"}

def read_pair(image, mask):
    im, seg = sitk.ReadImage(str(image)), sitk.ReadImage(str(mask))
    if im.GetDimension() != 3 or seg.GetDimension() != 3 or im.GetNumberOfComponentsPerPixel()!=1 or seg.GetNumberOfComponentsPerPixel()!=1:
        raise ValueError("Scalar 3D arrays required")
    if not same_grid(im, seg):
        raise ValueError("Physical geometry mismatch")
    a, b = sitk.GetArrayFromImage(im), sitk.GetArrayFromImage(seg)
    if not np.isfinite(a).all() or not np.isin(b, [0,1]).all():
        raise ValueError("Nonfinite image or nonbinary mask")
    return a,b,im

def prepare(manifest, root):
    manifest, root = Path(manifest), Path(root)
    m = json.loads(manifest.read_text())
    if m.get("clinical_use") is not False or m.get("class") not in CLASSES:
        raise ValueError("Research-only supported target required")
    if m.get("data_kind") not in {"synthetic_test", "authorized_research"}:
        raise ValueError("Explicit data kind required")
    if not m.get("dataset") or not m.get("rights_reference") or m.get("research_training_authorized") is not True:
        raise ValueError("Documented data authorization required")
    if root.exists(): raise ValueError("Output must not exist")
    cases = m["cases"]; groups = {}; caseids=set(); hashes=set(); by_part={p:[] for p in PARTS}; checked=[]
    for c in cases:
        cid, patient, part = c["case_id"], c["patient_group"], c["split"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+",cid) or cid in caseids or part not in PARTS or not isinstance(patient,str) or not patient.strip():
            raise ValueError("Invalid case ID, patient group or split")
        if patient in groups and groups[patient]!=part: raise ValueError("Patient leakage")
        caseids.add(cid); groups[patient]=part
        if c.get("annotation_complete") is not True: raise ValueError("Incomplete annotation cannot be background")
        paths=[(manifest.parent/c[k]).resolve() for k in ("image","mask")]
        if any(not p.is_relative_to(manifest.parent.resolve()) or not p.name.endswith(".nii.gz") for p in paths):
            raise ValueError("Only local NIfTI .nii.gz inputs")
        ih,mh=map(sha,paths)
        if ih!=c.get("image_sha256") or mh!=c.get("mask_sha256"): raise ValueError("File integrity mismatch")
        if ih in hashes: raise ValueError("Duplicate image")
        hashes.add(ih)
        _,b,_=read_pair(*paths)
        checked.append((c,paths,int(b.sum())))
        by_part[part].append(cid)
    if any(not v for v in by_part.values()): raise ValueError("All three partitions required")
    if not any(n for c,_,n in checked if c["split"]=="train"): raise ValueError("No positive training target")
    try:
        base=root/"nnUNet_raw"/NAME
        for sub in ("imagesTr","labelsTr","imagesTs"): (base/sub).mkdir(parents=True,exist_ok=True)
        ref=root/"heldout_reference";ref.mkdir()
        for c,(im,mask),_ in checked:
            cid=c["case_id"]; test=c["split"]=="test"
            shutil.copyfile(im,base/("imagesTs" if test else "imagesTr")/(cid+"_0000.nii.gz"))
            shutil.copyfile(mask,(ref if test else base/"labelsTr")/(cid+".nii.gz"))
        ds={"channel_names":{"0":"CBCT"},"labels":{"background":0,m["class"]:1},"numTraining":len(by_part["train"])+len(by_part["val"]),"file_ending":".nii.gz"}
        (base/"dataset.json").write_text(json.dumps(ds,indent=2))
        pre=root/"nnUNet_preprocessed"/NAME;pre.mkdir(parents=True)
        (pre/"splits_final.json").write_text(json.dumps([{"train":sorted(by_part["train"]),"val":sorted(by_part["val"])}],indent=2))
        lock={"clinical_use":False,"dataset":m["dataset"],"data_kind":m["data_kind"],"class":m["class"],"rights_reference":m["rights_reference"],"manifest_sha256":sha(manifest),"cases":[{**{k:c[k] for k in ("case_id","patient_group","split","image_sha256","mask_sha256")},"foreground_voxels":n} for c,_,n in checked]}
        (root/"dataset_lock.json").write_text(json.dumps(lock,indent=2))
    except Exception:
        # Only our newly created output is removed.
        shutil.rmtree(root,ignore_errors=True);raise
    return lock

def evaluate_arrays(ref,pred,spacing,match_iou=.1):
    """One-to-one lesion matching, exploratory threshold; empty Dice undefined."""
    if not 0<match_iou<=1 or ref.ndim!=3 or ref.shape!=pred.shape or not np.isin(ref,[0,1]).all() or not np.isin(pred,[0,1]).all():
        raise ValueError("Invalid comparison inputs")
    r,p=ref.astype(bool),pred.astype(bool)
    inter=int((r&p).sum()); nr=int(r.sum());npred=int(p.sum())
    rr,nrcomp=ndimage.label(r);pp,npcomp=ndimage.label(p)
    if nrcomp*npcomp>10_000_000: raise ValueError("Too many components for dense matching")
    iou=np.zeros((nrcomp,npcomp))
    if nrcomp and npcomp:
        ar=np.bincount(rr.ravel());ap=np.bincount(pp.ravel())
        x,y=rr[r&p],pp[r&p]
        pairs,counts=np.unique(np.stack((x,y),axis=1),axis=0,return_counts=True)
        for (i,j),n in zip(pairs,counts): iou[i-1,j-1]=n/(ar[i]+ap[j]-n)
        # Maximize number of valid matches first, IoU second.
        valid=iou>=match_iou
        rows,cols=linear_sum_assignment(-(valid*(min(nrcomp,npcomp)+1+iou)))
        tp=int(valid[rows,cols].sum())
    else:tp=0
    voxel=float(np.prod(spacing))
    return {"dice":2*inter/(nr+npred) if nr+npred else None,"reference_lesions":nrcomp,"predicted_lesions":npcomp,"tp":tp,"fp":npcomp-tp,"fn":nrcomp-tp,"reference_volume_mm3":nr*voxel,"predicted_volume_mm3":npred*voxel}

def evaluate(root,predictions,out,match_iou=.1):
    root,predictions,out=Path(root),Path(predictions),Path(out)
    lock=json.loads((root/"dataset_lock.json").read_text())
    test=[c for c in lock["cases"] if c["split"]=="test"]
    expected={c["case_id"]+".nii.gz" for c in test}
    if {p.name for p in predictions.glob("*.nii.gz")}!=expected: raise ValueError("Prediction set differs from held-out test set")
    rows=[]
    for c in test:
        cid=c["case_id"]; ref=root/"heldout_reference"/(cid+".nii.gz")
        source=root/"nnUNet_raw"/NAME/"imagesTs"/(cid+"_0000.nii.gz")
        if sha(ref)!=c["mask_sha256"] or sha(source)!=c["image_sha256"]: raise ValueError("Held-out data changed")
        _,r,im=read_pair(source,ref);_,p,_=read_pair(source,predictions/(cid+".nii.gz"))
        rows.append({"case_id":cid,**evaluate_arrays(r,p,im.GetSpacing(),match_iou)})
    tp,fp,fn=(sum(r[k] for r in rows) for k in ("tp","fp","fn"))
    dices=[r["dice"] for r in rows if r["dice"] is not None]
    report={"clinical_use":False,"data_kind":lock["data_kind"],"class":lock["class"],"matching_iou_threshold":match_iou,"case_count":len(rows),"mean_dice_nonempty":float(np.mean(dices)) if dices else None,"lesion_sensitivity":tp/(tp+fn) if tp+fn else None,"lesion_precision":tp/(tp+fp) if tp+fp else None,"false_positives_per_case":fp/len(rows),"cases":rows,"note":"Exploratory technical evaluation only; no clinical claim. Synthetic tests never indicate model performance."}
    out.write_text(json.dumps(report,indent=2));return report

if __name__=="__main__":
    p=argparse.ArgumentParser();s=p.add_subparsers(dest="cmd",required=True)
    a=s.add_parser("prepare");a.add_argument("manifest");a.add_argument("root")
    a=s.add_parser("evaluate");a.add_argument("root");a.add_argument("predictions");a.add_argument("output");a.add_argument("--match-iou",type=float,default=.1)
    a=p.parse_args()
    print(json.dumps(prepare(a.manifest,a.root) if a.cmd=="prepare" else evaluate(a.root,a.predictions,a.output,a.match_iou),indent=2))
