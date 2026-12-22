"""Research-only 2D result adapter: strict source-bound masks, SC export."""
import argparse,json
from pathlib import Path
import numpy as np
import pydicom
from pydicom.uid import generate_uid
from dental import DEMO_ID,render_sc
from export import make_sr

def run(source_path,manifest_path,output):
    src=pydicom.dcmread(source_path)
    if src.PatientID!=DEMO_ID or src.Modality not in ("DX","PX","IO") or int(src.get("NumberOfFrames",1))!=1 or src.SamplesPerPixel!=1:
        raise ValueError("Only synthetic single-frame grayscale 2D dental image")
    manifest=json.loads(Path(manifest_path).read_text())
    if manifest.get("source_sop_instance_uid")!=str(src.SOPInstanceUID):
        raise ValueError("Results do not refer to this image")
    if manifest.get("mode")!="research": raise ValueError("Research-only input required")
    a=src.pixel_array
    if a.ndim!=2: raise ValueError("Expected grayscale 2D")
    masks=[]
    for item in manifest["masks"]:
        raw=np.load(Path(manifest_path).parent/item["file"],allow_pickle=False)
        if raw.shape!=a.shape or not np.all((raw==0)|(raw==1)):
            raise ValueError("Mask is not a source-aligned binary image")
        masks.append((item["label"],item["model"],raw.astype(np.uint8)))
    out=Path(output);out.mkdir(parents=True,exist_ok=False)
    # Normalize for the derived presentation only, original pixels remain intact.
    f=a.astype(float);lo,hi=float(f.min()),float(f.max())
    f=(f-lo)/max(hi-lo,1)*2000-600
    if src.PhotometricInterpretation=="MONOCHROME1":f=800-f
    status=manifest.get("status")
    no_detection=status=="no_detection_returned_not_negative_diagnosis"
    sc=render_sc(src,f,[m for _,_,m in masks],generate_uid(),1,False,labels=[f"{name}: {label}" for label,name,_ in masks],status_text="NO MODEL DETECTION - NOT A NEGATIVE DIAGNOSIS" if no_detection else None)
    sc.SeriesDescription="AtlasMedAI 2D Research SC"
    sc.save_as(out/"sc.dcm",enforce_file_format=True)
    make_sr([src],masks,("2D research model: no detections returned; not a negative diagnosis." if no_detection else "Source-bound 2D research masks; scores are model scores, not diagnostic probabilities.")).save_as(out/"sr.dcm",enforce_file_format=True)
    return [out/"sc.dcm",out/"sr.dcm"]

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("dicom");p.add_argument("manifest");p.add_argument("output")
    a=p.parse_args();print(run(a.dicom,a.manifest,a.output))
