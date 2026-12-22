"""Research-only SEG and SR generation with exact source references."""
import numpy as np
import highdicom as hd
from pydicom.uid import generate_uid
from pydicom.sr.coding import Code

def code(value, meaning): return Code(value,"99ATLAS",meaning)

def make_seg(source, masks):
    """Masks: list of (label, model, binary ZYX mask), same source slice order."""
    if not masks:
        return None
    shape=(len(source),int(source[0].Rows),int(source[0].Columns))
    desc=[]; px=[]
    for label,model,mask in masks:
        if mask.shape!=shape or not np.all((mask==0)|(mask==1)):
            raise ValueError("Mask must be binary and aligned to original source")
        if not mask.any():
            continue
        ix=len(desc)+1
        desc.append(hd.seg.SegmentDescription(
            segment_number=ix,segment_label=label[:64],
            segmented_property_category=code("RESEARCH","Research mask"),
            segmented_property_type=code("MASK"+str(ix),label[:64]),
            algorithm_type="AUTOMATIC",
            algorithm_identification=hd.AlgorithmIdentificationSequence(
                name=model,family=code("ALGORITHM","Research algorithm"),version="0.2"),
            tracking_uid=generate_uid(),tracking_id=f"{model}: {label}"[:64]))
        px.append(mask.astype(np.uint8))
    if not desc: return None
    seg=hd.seg.Segmentation(source_images=source,pixel_array=np.stack(px,axis=-1),
        segmentation_type="BINARY",segment_descriptions=desc,series_instance_uid=generate_uid(),
        series_number=901,sop_instance_uid=generate_uid(),instance_number=1,
        manufacturer="AtlasMedAI",manufacturer_model_name="Dental Research V0.2",
        software_versions="0.2",device_serial_number="TEST",
        content_description="Research masks - NOT CLINICAL",content_label="RESEARCH",
        omit_empty_frames=False)
    seg.SeriesDescription="AtlasMedAI Research SEG"
    return seg

def make_sr(source, masks, mode):
    root=hd.sr.ContainerContentItem(name=code("REPORT","AtlasMedAI research processing report"))
    items=[hd.sr.TextContentItem(name=code("WARNING","Usage warning"),
      value="RESEARCH ONLY. NOT A DIAGNOSIS. Synthetic input. Unverified output.",relationship_type="CONTAINS"),
      hd.sr.TextContentItem(name=code("MODE","Run mode"),value=mode,relationship_type="CONTAINS")]
    for label,model,mask in masks:
        items.append(hd.sr.TextContentItem(name=code("MASK","Model mask status"),
            value=f"{model}: {label} - {int(np.count_nonzero(mask))} foreground voxels (technical count only)",
            relationship_type="CONTAINS"))
    root.ContentSequence=items
    sr=hd.sr.ComprehensiveSR(evidence=source,content=root,series_instance_uid=generate_uid(),
        series_number=902,sop_instance_uid=generate_uid(),instance_number=1,
        manufacturer="AtlasMedAI",is_complete=False,is_final=False,is_verified=False)
    sr.SeriesDescription="AtlasMedAI Research SR"
    return sr
