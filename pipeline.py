"""V0.2 explicit-completion job, aligned mask fusion and SC/SEG/SR export."""
import argparse,json
from pathlib import Path
import numpy as np
import SimpleITK as sitk
from pydicom.uid import generate_uid
from dental import read_series,volume_from_series,nnunet,render_sc,send
from export import make_seg,make_sr

def checked_mask(path, ref):
    m=sitk.ReadImage(str(path))
    if m.GetSize()!=ref.GetSize() or not all(np.allclose(a,b,atol=1e-4) for a,b in [(m.GetOrigin(),ref.GetOrigin()),(m.GetSpacing(),ref.GetSpacing()),(m.GetDirection(),ref.GetDirection())]):
        raise ValueError("Output mask not aligned with source grid")
    a=sitk.GetArrayFromImage(m)
    if not np.all(np.isfinite(a)) or not np.all(a>=0) or not np.all(a==np.floor(a)):
        raise ValueError("Expected integer non-negative labelmap")
    return a

def split_mask(a, name, names=None):
    labels=[]
    for n in np.unique(a):
        if n==0: continue
        label=(names or {}).get(int(n),f"Label {int(n)}")
        labels.append((label,name,(a==n).astype(np.uint8)))
    return labels

def run(folder, output, expected, model=None, external_masks=(), device="cpu", formats=("sc","seg","sr"), demo=False):
    ds=read_series(folder)
    if expected<2 or len(ds)!=expected:
        raise ValueError("Series incomplete or unexpected count: explicit complete series required")
    ordered,img=volume_from_series(folder,ds)
    arr=sitk.GetArrayFromImage(img)
    masks=[]
    mode="unvalidated models on synthetic input"
    if demo:
        if model or external_masks: raise ValueError("Never mix demo and model masks")
        z,y,x=np.indices(arr.shape)
        masks=[("Synthetic circle A","Test generator",((x-64)**2+(y-64)**2<30**2).astype(np.uint8)),
          ("Synthetic circle B","Test generator",((x-49)**2+(y-72)**2<10**2).astype(np.uint8))]
        mode="synthetic geometric test (not AI)"
    else:
        if not model and not external_masks: raise ValueError("Select model or explicit demo")
        if model:
            a=nnunet(img,model,device)
            names={int(v):k for k,v in json.loads((Path(model)/"dataset.json").read_text())["labels"].items() if isinstance(v,int)}
            masks.extend(split_mask(a,"DentalSegmentator",names))
        for name,path in external_masks:
            a=checked_mask(path,img)
            if name=="ToothSeg":
                from toothseg_adapter import fdi
                if np.any(a>32): raise ValueError("Invalid ToothSeg label")
                masks.extend(split_mask(a,name,{n:f"FDI {fdi(n)}" for n in range(1,33)}))
            else:
                masks.extend(split_mask(a,name))
    out=Path(output); out.mkdir(parents=True,exist_ok=False)
    paths=[]
    if "sc" in formats:
        series=generate_uid()
        for i,d in enumerate(ordered):
            sc=render_sc(d,arr[i],[m[i] for _,_,m in masks],series,i+1,demo,labels=[f"{name}: {label}" for label,name,_ in masks])
            p=out/f"sc_{i:03}.dcm";sc.save_as(p,enforce_file_format=True);paths.append(p)
    if "seg" in formats:
        seg=make_seg(ordered,masks)
        if seg is not None:
            p=out/"seg.dcm";seg.save_as(p,enforce_file_format=True);paths.append(p)
    if "sr" in formats:
        sr=make_sr(ordered,masks,mode)
        p=out/"sr.dcm";sr.save_as(p,enforce_file_format=True);paths.append(p)
    (out/"manifest.json").write_text(json.dumps({"mode":mode,"clinical_use":False,"input_count":len(ds),
        "study_uid":str(ds[0].StudyInstanceUID),"source_series_uid":str(ds[0].SeriesInstanceUID),
        "masks":[{"label":label,"model":name,"voxels":int(np.count_nonzero(m))} for label,name,m in masks],
        "output":[p.name for p in paths]},indent=2))
    return paths

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder");p.add_argument("output");p.add_argument("--expected",type=int,required=True)
    p.add_argument("--demo",action="store_true");p.add_argument("--model");p.add_argument("--device",choices=["cpu","cuda"],default="cpu")
    p.add_argument("--mask",nargs=2,metavar=("MODEL","NIFTI"),action="append",default=[])
    p.add_argument("--formats",nargs="+",choices=["sc","seg","sr"],default=["sc","seg","sr"])
    p.add_argument("--return-port",type=int);p.add_argument("--return-aet",default="TEST_PACS")
    a=p.parse_args()
    paths=run(a.folder,a.output,a.expected,a.model,a.mask,a.device,a.formats,a.demo)
    if a.return_port:send(paths,a.return_port,a.return_aet,"ATLAS_AI")
    print("Generated:",*[p.name for p in paths])
