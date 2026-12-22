"""Research-only bitewing/periapical instance segmentation, DICOM roundtrip."""
import argparse, hashlib, json, time
from pathlib import Path
import numpy as np
import pydicom
from pydicom.uid import (DigitalXRayImageStorageForPresentation, DigitalIntraOralXRayImageStorageForPresentation, generate_uid)
from dental import DEMO_ID, send, create_dataset
from pano import run as render

CHECKPOINT_SHA256 = "7d619ba220451897f0f1055ea98ea327b7dbc858930e1da717a6cecf2e6c9beb"
MODEL = "YOLOv8n-seg caries research"
VIEWS = ("bitewing", "periapical")

def pixels(source, view):
    d = pydicom.dcmread(source)
    if (view not in VIEWS or d.get("PatientID") != DEMO_ID
        or str(d.SOPClassUID) not in {str(DigitalXRayImageStorageForPresentation),str(DigitalIntraOralXRayImageStorageForPresentation)}
        or d.get("Modality") not in ("DX","IO") or int(d.get("NumberOfFrames",1)) != 1
        or d.get("SamplesPerPixel") != 1 or d.get("PhotometricInterpretation") not in ("MONOCHROME1","MONOCHROME2")
        or "DERIVED" in d.get("ImageType",[])):
        raise ValueError("Only original synthetic single-frame intraoral X-ray, with explicit declared view")
    a = d.pixel_array
    if a.ndim != 2 or not np.isfinite(a).all() or a.shape != (d.Rows,d.Columns):
        raise ValueError("Invalid source pixels")
    a = a.astype(np.float32)
    lo,hi = a.min(),a.max()
    a = ((a-lo)/max(hi-lo,1)*255).astype(np.uint8)
    if d.PhotometricInterpretation == "MONOCHROME1": a=255-a
    return d,np.repeat(a[...,None],3,axis=-1)

def load_model(path):
    """Restrict checkpoint loading to fixed hash and audited class allowlist."""
    import torch
    from ultralytics import YOLO
    from ultralytics.nn.tasks import SegmentationModel
    from ultralytics.nn.modules import Bottleneck,C2f,DFL,Proto,SPPF,Concat,Conv,Segment
    from torch import nn
    path=Path(path)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=CHECKPOINT_SHA256:
        raise ValueError("Checkpoint SHA-256 not recognized")
    allowed=[(set,"__builtin__.set"),set,nn.SiLU,nn.BatchNorm2d,nn.ModuleList,nn.Sequential,nn.Conv2d,
             nn.ConvTranspose2d,nn.Identity,nn.MaxPool2d,nn.Upsample,Bottleneck,C2f,DFL,Proto,SPPF,Concat,Conv,Segment,SegmentationModel]
    with torch.serialization.safe_globals(allowed):
        checkpoint=torch.load(path,map_location="cpu",weights_only=True)
    loaded=checkpoint["model"].float()
    # Reconstruct from packaged standard architecture; do not execute repository code.
    model=YOLO("yolov8n-seg.yaml")
    fresh=SegmentationModel("yolov8n-seg.yaml",nc=len(loaded.names),verbose=False)
    fresh.load_state_dict(loaded.state_dict(),strict=True)
    fresh.names=loaded.names
    model.model=fresh.eval()
    model.overrides={"task":"segment"}
    return model

def predict(weights, rgb, conf, device):
    import torch
    if device=="cpu": torch.set_num_threads(min(4,torch.get_num_threads()))
    model=load_model(weights)
    names={int(i):str(v) for i,v in model.names.items()}
    if set(v.lower() for v in names.values())!={"caries","enamel"}:
        raise ValueError(f"Unexpected checkpoint label mapping: {names}")
    start=time.monotonic()
    res=model.predict(rgb,conf=conf,imgsz=640,device=device,retina_masks=True,verbose=False,save=False,max_det=50)[0]
    elapsed=time.monotonic()-start
    n=len(res.boxes)
    if n and (res.masks is None or len(res.masks.data)!=n):
        raise ValueError("Detection/mask count mismatch")
    detections=[]
    for idx in range(n):
        box=res.boxes[idx]
        detections.append((names[int(box.cls.item())],float(box.conf.item()),res.masks.data[idx].cpu().numpy()))
    return detections,{"seconds":round(elapsed,3),"model_classes":names}

def package(source,view,output,detections,meta,confidence):
    d,rgb=pixels(source,view)
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    artifacts=output/"masks";artifacts.mkdir()
    items=[]
    for i,(label,score,mask) in enumerate(detections):
        mask=np.asarray(mask)
        if label.lower() not in {"caries","enamel"} or not np.isfinite(score) or not (confidence<=score<=1):
            raise ValueError("Unexpected label or score")
        if mask.shape != rgb.shape[:2] or not np.all((mask==0)|(mask==1)):
            raise ValueError("Mask not binary and aligned with source")
        if not mask.any(): continue
        filename=f"mask_{i:03}.npy"
        np.save(artifacts/filename,mask.astype(np.uint8),allow_pickle=False)
        items.append({"file":f"masks/{filename}","model":MODEL,"label":f"{label} ({score:.2f})","class":label,
                      "score":score,"pixels":int(mask.sum())})
    manifest={"source_sop_instance_uid":str(d.SOPInstanceUID),"mode":"research","masks":items,
              "view_declared":view,"clinical_use":False,"confidence_threshold":confidence,
              "status":"detections_returned" if items else "no_detection_returned_not_negative_diagnosis",
              "execution":meta}
    manifest_path=output/"manifest.json"
    manifest_path.write_text(json.dumps(manifest,indent=2))
    return render(source,manifest_path,output/"dicom")

def run(source,view,weights,output,conf=.25,device="cpu"):
    if not (0<conf<=1):raise ValueError("Confidence outside valid range")
    _,rgb=pixels(source,view)
    detections,meta=predict(weights,rgb,conf,device)
    meta.update({"type":"real_model_inference_on_synthetic_input","checkpoint_sha256":CHECKPOINT_SHA256,"device":device})
    return package(source,view,output,detections,meta,conf)

def synthetic(path):
    d=create_dataset(DigitalIntraOralXRayImageStorageForPresentation,generate_uid(),generate_uid())
    d.Modality="IO";d.ImageType=["ORIGINAL","PRIMARY"];d.Rows=384;d.Columns=640
    d.SamplesPerPixel=1;d.PhotometricInterpretation="MONOCHROME2"
    d.BitsStored=d.BitsAllocated=16;d.HighBit=15;d.PixelRepresentation=0
    y,x=np.indices((d.Rows,d.Columns))
    a=1000+100*np.sin(x/30)+50*np.cos(y/20)
    for pos in (80,200,320,440,560):
        a+=2500*(((x-pos)/45)**2+((y-125)/90)**2<1)
        a+=2500*(((x-pos)/45)**2+((y-280)/70)**2<1)
    d.PixelData=a.astype("<u2").tobytes()
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);d.save_as(path,enforce_file_format=True)
    return path

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source");p.add_argument("--view",choices=VIEWS,default="bitewing")
    p.add_argument("--synthetic",action="store_true");p.add_argument("--weights");p.add_argument("--output")
    p.add_argument("--confidence",type=float,default=.25);p.add_argument("--device",choices=["cpu","cuda"],default="cpu")
    p.add_argument("--return-port",type=int)
    a=p.parse_args()
    if a.synthetic:synthetic(a.source)
    else:
        if not a.weights or not a.output:p.error("--weights and --output required")
        paths=run(a.source,a.view,a.weights,a.output,a.confidence,a.device)
        if a.return_port:send(paths,a.return_port,"TEST_PACS","ATLAS_AI")
        print(*paths)
