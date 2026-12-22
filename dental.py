"""AtlasMedAI Dental V0 — research-only local DICOM pipeline."""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileDataset, FileMetaDataset
from pydicom.uid import CTImageStorage, XRayRadiationDoseSRStorage, SecondaryCaptureImageStorage, ExplicitVRLittleEndian, generate_uid, UID, SegmentationStorage, ComprehensiveSRStorage, DigitalXRayImageStorageForPresentation, DigitalIntraOralXRayImageStorageForPresentation
from pynetdicom import AE, evt, StoragePresentationContexts
from pynetdicom.sop_class import Verification
from PIL import Image, ImageDraw
import SimpleITK as sitk

PREFIX = "ATLASMEDAI RESEARCH — NOT FOR CLINICAL USE"
DEMO_ID = "ATLAS-SYNTHETIC-ONLY"
ALLOWED = {str(CTImageStorage), str(SecondaryCaptureImageStorage), str(SegmentationStorage), str(ComprehensiveSRStorage), str(DigitalXRayImageStorageForPresentation), str(DigitalIntraOralXRayImageStorageForPresentation)}

def valid_uid(value):
    s = str(value)
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", s) or not UID(s).is_valid:
        raise ValueError("Invalid DICOM UID")
    return s

def read_series(folder):
    files = sorted(Path(folder).glob("*.dcm"))
    if not files:
        raise ValueError("No DICOM instances")
    ds = [pydicom.dcmread(p) for p in files]
    for tag in ("StudyInstanceUID", "SeriesInstanceUID", "PatientID", "SOPClassUID"):
        if len({str(getattr(x, tag, "")) for x in ds}) != 1:
            raise ValueError("Mixed series or patient: " + tag)
    if any(x.PatientID != DEMO_ID for x in ds):
        raise ValueError("V0 accepts only the generated synthetic test data")
    if len({str(x.SOPInstanceUID) for x in ds}) != len(ds):
        raise ValueError("Duplicate SOP instances")
    if any("DERIVED" in x.get("ImageType", []) for x in ds):
        raise ValueError("Derived inputs forbidden (prevents processing loops)")
    if any(int(x.get("NumberOfFrames",1)) != 1 for x in ds):
        raise ValueError("Multi-frame input not supported in V0")
    if len({(x.Rows, x.Columns) for x in ds}) != 1:
        raise ValueError("Inconsistent matrix")
    return ds

def start_receiver(root, port, aet, allowed_caller, block=True, source_only=False, guard=None):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    ae = AE(ae_title=aet)
    ae.require_called_aet = True
    ae.require_calling_aet = [allowed_caller]
    ae.add_supported_context(Verification)
    permitted = ALLOWED if not source_only else {str(CTImageStorage), str(DigitalXRayImageStorageForPresentation), str(DigitalIntraOralXRayImageStorageForPresentation)}
    lock = threading.Lock()
    for ctx in StoragePresentationContexts:
        if str(ctx.abstract_syntax) in permitted:
            ae.add_supported_context(ctx.abstract_syntax, ExplicitVRLittleEndian)
    def store(event):
        try:
            d = event.dataset
            d.file_meta = event.file_meta
            if d.get("PatientID") != DEMO_ID:
                return 0xC210
            if str(d.SOPClassUID) not in permitted or (source_only and ("DERIVED" in d.get("ImageType", []) or int(d.get("NumberOfFrames",1)) != 1)):
                return 0xC210
            if str(event.request.AffectedSOPInstanceUID) != str(d.SOPInstanceUID) or str(event.request.AffectedSOPClassUID) != str(d.SOPClassUID):
                return 0xC210
            study, series, sop = (valid_uid(d[k].value) for k in ("StudyInstanceUID","SeriesInstanceUID","SOPInstanceUID"))
            folder = root / study / series
            folder.mkdir(parents=True, exist_ok=True)
            # Lock makes conflicting retransmissions fail, while exact duplicates are idempotent.
            with lock:
                if guard is not None and not guard(d): return 0xC210
                target=folder/(sop+".dcm")
                if target.exists():
                    old=pydicom.dcmread(target)
                    return 0 if old == d else 0xC210
                with tempfile.NamedTemporaryFile(dir=folder, suffix=".part", delete=False) as f:
                    tmp = Path(f.name)
                try:
                    d.save_as(tmp, enforce_file_format=True)
                    os.replace(tmp,target)
                finally:
                    tmp.unlink(missing_ok=True)
            return 0
        except Exception:
            return 0xC211
    return ae.start_server(("127.0.0.1", port), block=block, evt_handlers=[(evt.EVT_C_STORE, store)])

def send(files, port, called, caller):
    files = list(files)
    if not files:
        raise ValueError("No files to send")
    ae = AE(ae_title=caller)
    ae.acse_timeout=10;ae.dimse_timeout=20;ae.network_timeout=20
    datasets = [pydicom.dcmread(p) for p in files]
    for c in {str(d.SOPClassUID) for d in datasets}:
        ae.add_requested_context(c, ExplicitVRLittleEndian)
    assoc = ae.associate("127.0.0.1", port, ae_title=called)
    if not assoc.is_established:
        raise RuntimeError("DICOM association rejected")
    try:
        for d in datasets:
            status = assoc.send_c_store(d)
            if not status or status.Status != 0:
                raise RuntimeError("C-STORE failed: "+str(status))
    finally:
        assoc.release()

def create_dataset(sop, study, series):
    uid = generate_uid()
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = sop
    meta.MediaStorageSOPInstanceUID = uid
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    d = FileDataset(None, {}, file_meta=meta, preamble=b"\0"*128)
    d.SOPClassUID, d.SOPInstanceUID = sop, uid
    d.StudyInstanceUID, d.SeriesInstanceUID = study, series
    d.PatientName, d.PatientID = "SYNTHETIC^TEST", DEMO_ID
    d.PatientBirthDate, d.PatientSex = "", ""
    d.StudyDate = datetime.now().strftime("%Y%m%d")
    d.StudyTime = datetime.now().strftime("%H%M%S")
    d.AccessionNumber = d.StudyID = d.ReferringPhysicianName = ""
    d.SeriesNumber, d.InstanceNumber = 1, 1
    d.Manufacturer = "AtlasMedAI - Research Prototype"
    return d

def synthetic(folder):
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    study, series, frame = generate_uid(), generate_uid(), generate_uid()
    y,x=np.mgrid[:128,:128]
    for n in range(12):
        d=create_dataset(CTImageStorage,study,series)
        d.Modality="CT"; d.ImageType=["ORIGINAL","PRIMARY","AXIAL"]
        d.FrameOfReferenceUID=frame
        d.ImagePositionPatient=[0,0,n*0.5]
        d.ImageOrientationPatient=[1,0,0,0,1,0]
        d.PixelSpacing=[0.5,0.5]; d.SliceThickness=0.5
        d.InstanceNumber=n+1; d.Rows=d.Columns=128
        d.SamplesPerPixel=1; d.PhotometricInterpretation="MONOCHROME2"
        d.BitsAllocated=d.BitsStored=16; d.HighBit=15; d.PixelRepresentation=1
        d.RescaleSlope=1; d.RescaleIntercept=0
        d.WindowCenter=400; d.WindowWidth=2000
        a=np.full((128,128),-900,dtype=np.int16)
        a[(x-64)**2+(y-64)**2<48**2]=100
        a[(x-64)**2+(y-64)**2<26**2]=1100+n*4
        d.PixelData=a.astype("<i2").tobytes()
        d.save_as(folder/f"{n:03}.dcm",enforce_file_format=True)
    return study,series

def volume_from_series(folder, ds):
    if str(ds[0].SOPClassUID)!=str(CTImageStorage) or len(ds)<2:
        raise ValueError("Only single-frame CT image series in V0")
    if len({str(getattr(d,"FrameOfReferenceUID","")) for d in ds})!=1:
        raise ValueError("Mixed frame of reference")
    ids=sitk.ImageSeriesReader.GetGDCMSeriesIDs(str(folder))
    if not ids or len(ids)!=1:
        raise ValueError("Expected exactly one readable series")
    names=sitk.ImageSeriesReader.GetGDCMSeriesFileNames(str(folder),ids[0])
    if len(names)!=len(ds):
        raise ValueError("Series count mismatch")
    ordered=[pydicom.dcmread(p) for p in names]
    positions=np.array([d.ImagePositionPatient for d in ordered],float)
    orientations=np.array([d.ImageOrientationPatient for d in ordered],float)
    spacings=np.array([d.PixelSpacing for d in ordered],float)
    if not np.allclose(orientations,orientations[0],atol=1e-4) or not np.allclose(spacings,spacings[0],atol=1e-4):
        raise ValueError("Nonuniform orientation/spacing")
    steps=np.diff(positions,axis=0)
    if np.linalg.norm(steps[0])<1e-6 or not np.allclose(steps,steps[0],atol=1e-3):
        raise ValueError("Nonuniform slice spacing")
    normal=np.cross(orientations[0,:3],orientations[0,3:])
    if np.linalg.norm(np.cross(steps[0],normal))>1e-3:
        raise ValueError("Tilted acquisition not supported")
    reader=sitk.ImageSeriesReader()
    reader.SetFileNames(names)
    img=reader.Execute()
    return ordered,img

def nnunet(img, model, device):
    # Real adapter: local model weights must be supplied separately.
    model=Path(model).resolve()
    if not (model/"dataset.json").is_file() or not (model/"plans.json").is_file():
        raise ValueError("Expected nnU-Net trained model folder with dataset.json/plans.json")
    with tempfile.TemporaryDirectory() as tmp:
        inp=Path(tmp)/"in"; out=Path(tmp)/"out"
        inp.mkdir(); out.mkdir()
        sitk.WriteImage(img,str(inp/"case_0000.nii.gz"))
        subprocess.run([sys.executable,str(Path(__file__).with_name("infer_dental.py")),str(model),str(inp/"case_0000.nii.gz"),str(out/"case"),"--device",device],check=True,timeout=3600)
        seg=sitk.ReadImage(str(out/"case.nii.gz"))
        if seg.GetSize()!=img.GetSize() or not all(np.allclose(a,b,atol=1e-4) for a,b in [(seg.GetOrigin(),img.GetOrigin()),(seg.GetSpacing(),img.GetSpacing()),(seg.GetDirection(),img.GetDirection())]):
            raise ValueError("Model output geometry mismatch: refuse to overlay")
        return sitk.GetArrayFromImage(seg)

def render_sc(src, frame, masks, series, index, synthetic_demo, labels=None, status_text=None):
    base=np.clip((frame.astype(float)+600)/2000*255,0,255).astype(np.uint8)
    rgb=np.stack([base]*3,axis=-1)
    # Borders, not opaque filled masks. Each model is identifiable.
    palette=[(0,220,255),(255,170,0),(110,255,120),(255,110,160),(200,170,255)]
    if labels is not None:
        import colorsys
        palette=[tuple(round(c*255) for c in colorsys.hsv_to_rgb((i*0.61803398875)%1,0.75,1)) for i in range(max(1,len(labels)))]
    for j,mask in enumerate(masks):
        for cls in np.unique(mask):
            if cls==0: continue
            m=(mask==cls)
            interior=np.zeros_like(m)
            interior[1:-1,1:-1]=m[1:-1,1:-1]&m[:-2,1:-1]&m[2:,1:-1]&m[1:-1,:-2]&m[1:-1,2:]
            rgb[m&~interior]=palette[j%len(palette)] if labels is not None else palette[(j+int(cls)-1)%len(palette)]
    image=Image.fromarray(rgb)
    # Put the watermark outside the pixels of the original image.
    canvas=Image.new("RGB",(max(420,image.width),image.height+56+16*len(labels or [])),(20,20,20))
    canvas.paste(image,((canvas.width-image.width)//2,0))
    draw=ImageDraw.Draw(canvas)
    draw.text((6,image.height+6),"ATLASMEDAI | RESEARCH ONLY",fill=(255,255,255))
    draw.text((6,image.height+23),"SYNTHETIC TEST OVERLAY - NOT A DIAGNOSIS" if synthetic_demo else (status_text or "UNVALIDATED MODEL OUTPUT"),fill=(255,200,80))
    for j,label in enumerate(labels or []):
        y=image.height+45+j*16
        draw.rectangle((6,y,16,y+10),fill=palette[j])
        draw.text((23,y),label[:65],fill=(240,240,240))
    d=create_dataset(SecondaryCaptureImageStorage,src.StudyInstanceUID,series)
    for k in ("PatientID","PatientName","PatientBirthDate","PatientSex","StudyDate","StudyTime","AccessionNumber","StudyID","ReferringPhysicianName"):
        setattr(d,k,src.get(k,""))
    d.Modality="OT"; d.ConversionType="WSD"; d.ImageType=["DERIVED","SECONDARY"]
    d.SeriesDescription="AtlasMedAI - RESEARCH ONLY"
    d.DerivationDescription="Synthetic test overlay" if synthetic_demo else "Unvalidated model overlay"
    d.SeriesNumber=900; d.InstanceNumber=index
    d.BurnedInAnnotation="YES"; d.LossyImageCompression="00"
    ref=Dataset(); ref.ReferencedSOPClassUID=src.SOPClassUID; ref.ReferencedSOPInstanceUID=src.SOPInstanceUID
    d.SourceImageSequence=[ref]
    d.Rows,d.Columns=canvas.height,canvas.width
    d.SamplesPerPixel=3; d.PhotometricInterpretation="RGB"; d.PlanarConfiguration=0
    d.BitsAllocated=d.BitsStored=8; d.HighBit=7; d.PixelRepresentation=0
    d.PixelData=np.asarray(canvas).tobytes()
    return d

def process(folder, output, model=None, device="cpu"):
    ds=read_series(folder)
    ordered,img=volume_from_series(folder,ds)
    arr=sitk.GetArrayFromImage(img)
    if model:
        masks=[nnunet(img,model,device)]
    else:
        # Geometric test patterns ONLY, not medical findings.
        z,y,x=np.indices(arr.shape)
        masks=[((x-64)**2+(y-64)**2<30**2).astype(np.uint8), (((x-49)**2+(y-72)**2)<10**2).astype(np.uint8)]
    output=Path(output); output.mkdir(parents=True,exist_ok=True)
    if any(output.glob("*.dcm")): raise ValueError("Output directory already contains DICOM files")
    series=generate_uid(); files=[]
    for i,src in enumerate(ordered):
        d=render_sc(src,arr[i],[m[i] for m in masks],series,i+1,not model)
        p=output/f"{i:03}.dcm"; d.save_as(p,enforce_file_format=True); files.append(p)
    (output/"manifest.json").write_text(json.dumps({"mode":"synthetic" if not model else "unvalidated_nnunet","instances":len(files),"study_uid":str(ds[0].StudyInstanceUID),"source_series_uid":str(ds[0].SeriesInstanceUID),"output_series_uid":series,"clinical_use":False},indent=2))
    return files

def cli():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    s=sub.add_parser("synthetic");s.add_argument("folder")
    s=sub.add_parser("receive");s.add_argument("folder");s.add_argument("--port",type=int,default=11112);s.add_argument("--aet",default="ATLAS_AI");s.add_argument("--caller",default="TEST_SCANNER")
    s=sub.add_parser("send");s.add_argument("folder");s.add_argument("--port",type=int,default=11112);s.add_argument("--called",default="ATLAS_AI");s.add_argument("--caller",default="TEST_SCANNER")
    s=sub.add_parser("process");s.add_argument("folder");s.add_argument("output");s.add_argument("--model");s.add_argument("--device",choices=["cpu","cuda"],default="cpu")
    a=p.parse_args()
    if a.cmd=="synthetic": print(synthetic(a.folder))
    elif a.cmd=="receive": start_receiver(a.folder,a.port,a.aet,a.caller)
    elif a.cmd=="send": send(sorted(Path(a.folder).glob("*.dcm")),a.port,a.called,a.caller); print("C-STORE success")
    elif a.cmd=="process": print(len(process(a.folder,a.output,a.model,a.device)),"derived images")
if __name__=="__main__": cli()
