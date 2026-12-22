"""Multi-layer DICOM export for the explicitly synthetic, local research circuit.
Never creates original CT references for the public NIfTI ROI.
"""
import argparse,json,hashlib
from pathlib import Path
import numpy as np
import SimpleITK as sitk
import pydicom
import highdicom as hd
from pydicom.uid import generate_uid
from pydicom.sr.coding import Code
from dental import read_series,volume_from_series,synthetic,render_sc,send
from research_cbct import same_grid
from pathology_cbct import sha
from export import code

GROUPS=('anatomy','tooth_instances','pathology_fixture')
def series_digest(ordered):
    """Bind UID, actual pixel bytes and geometry. No patient identifiers copied here."""
    records=[]
    for d in ordered:
        records.append({'sop':str(d.SOPInstanceUID),'series':str(d.SeriesInstanceUID),'study':str(d.StudyInstanceUID),
            'frame':str(d.FrameOfReferenceUID),'position':list(map(float,d.ImagePositionPatient)),
            'orientation':list(map(float,d.ImageOrientationPatient)),'spacing':list(map(float,d.PixelSpacing)),
            'shape':[int(d.Rows),int(d.Columns)],'sop_class':str(d.SOPClassUID),'transfer_syntax':str(d.file_meta.TransferSyntaxUID),'pixel_format':[int(d.BitsAllocated),int(d.BitsStored),int(d.HighBit),int(d.PixelRepresentation),int(d.SamplesPerPixel),str(d.PhotometricInterpretation)],'rescale':[float(d.get('RescaleSlope',1)),float(d.get('RescaleIntercept',0))],'pixel_sha256':hashlib.sha256(d.PixelData).hexdigest()})
    return hashlib.sha256(json.dumps(records,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def make_fixture(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=False)
    synthetic(root/'source')
    ordered,im=volume_from_series(root/'source',read_series(root/'source'))
    z,y,x=np.indices(im.GetSize()[::-1])
    masks=[
        ('anatomy','Geometric anatomy A',((x-64)**2+(y-64)**2<28**2)),
        ('anatomy','Geometric anatomy B',((x-64)**2+(y-64)**2>=28**2)&((x-64)**2+(y-64)**2<36**2)),
        ('tooth_instances','Geometric tooth region 1',((x-48)**2+(y-63)**2<10**2)&(z>2)),
        ('tooth_instances','Geometric tooth region 2',((x-76)**2+(y-68)**2<10**2)&(z<9)),
        ('pathology_fixture','Artificial marker NOT a lesion',((x-48)**2+(y-63)**2+(z-5)**2<5**2))]
    entries=[]
    for i,(group,label,mask) in enumerate(masks):
        f=root/f'mask-{i+1}.nii.gz';m=sitk.GetImageFromArray(mask.astype(np.uint8));m.CopyInformation(im);sitk.WriteImage(m,str(f))
        entries.append({'group':group,'label':label,'path':f.name,'sha256':sha(f),'algorithm':'Atlas synthetic fixture generator'})
    manifest={'clinical_use':False,'data_kind':'synthetic_fixture','source_series_sha256':series_digest(ordered),'source_series_uid':str(ordered[0].SeriesInstanceUID),
              'expected_instances':len(ordered),'layers':entries}
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2));return manifest

def read_layers(source,manifest):
    manifest=Path(manifest);m=json.loads(manifest.read_text())
    if m.get('clinical_use') is not False or m.get('data_kind')!='synthetic_fixture':raise ValueError('Only explicit synthetic DICOM fixtures supported')
    ds=read_series(source)
    if len(ds)!=m['expected_instances'] or len(ds)<2:raise ValueError('Incomplete source series')
    ordered,im=volume_from_series(source,ds)
    if str(ordered[0].SeriesInstanceUID)!=m['source_series_uid'] or series_digest(ordered)!=m['source_series_sha256']:raise ValueError('Source fingerprint mismatch')
    layers=[];names=set()
    if not 1<=len(m['layers'])<=32:raise ValueError('1-32 layers required')
    for item in m['layers']:
        if item['group'] not in GROUPS or not isinstance(item['label'],str) or not item['label'].startswith(('Geometric ','Artificial ')) or item['label'] in names or len(item['label'])>64 or item['algorithm']!='Atlas synthetic fixture generator':raise ValueError('Invalid synthetic layer metadata')
        names.add(item['label']);p=(manifest.parent/item['path']).resolve()
        if p.parent!=manifest.parent.resolve() or sha(p)!=item['sha256']:raise ValueError('Mask digest/path mismatch')
        mask=sitk.ReadImage(str(p))
        if mask.GetDimension()!=3 or mask.GetNumberOfComponentsPerPixel()!=1 or not same_grid(im,mask):raise ValueError('Mask physical grid mismatch')
        a=sitk.GetArrayFromImage(mask)
        if not np.isin(a,[0,1]).all() or not a.any():raise ValueError('Expected nonempty binary mask')
        layers.append((item,a.astype(np.uint8)))
    if set(x[0]['group'] for x in layers)!=set(GROUPS):raise ValueError('Every fixture group required')
    return ordered,im,layers

def seg_object(ordered,layers,number,desc):
    definitions=[]
    for i,(item,_) in enumerate(layers,1):
        definitions.append(hd.seg.SegmentDescription(segment_number=i,segment_label=item['label'],
            segmented_property_category=code('RESEARCH','Research geometry'),segmented_property_type=code('SYNTHETIC','Synthetic marker'),
            algorithm_type='AUTOMATIC',algorithm_identification=hd.AlgorithmIdentificationSequence(name=item['algorithm'],family=code('FIXTURE','Geometric test generator'),version='1.4'),
            tracking_uid=generate_uid(),tracking_id=f"fixture {i} {item['group']}"))
    seg=hd.seg.Segmentation(source_images=ordered,pixel_array=np.stack([x[1] for x in layers],axis=-1),
        segmentation_type='BINARY',segment_descriptions=definitions,series_instance_uid=generate_uid(),series_number=number,
        sop_instance_uid=generate_uid(),instance_number=1,manufacturer='AtlasMedAI',manufacturer_model_name='Dental Research V1.4',software_versions='1.4',device_serial_number='SYNTHETIC',
        content_label='RESEARCH',content_description='SYNTHETIC TEST ONLY',omit_empty_frames=False)
    seg.SeriesDescription=desc;return seg

def write_export(source,manifest,out):
    ordered,im,layers=read_layers(source,manifest);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    segs=[];paths=[];info=[]
    for j,(name,subset) in enumerate([('fusion',layers)]+[(g,[x for x in layers if x[0]['group']==g]) for g in GROUPS]):
        seg=seg_object(ordered,subset,940+j,'AtlasMedAI synthetic '+name);p=out/(name+'.seg.dcm');seg.save_as(p,enforce_file_format=True)
        # Exact read-back of each segment by source instance UID with overlaps intact.
        back=hd.seg.segread(p);uids=[str(d.SOPInstanceUID) for d in ordered]
        got=back.get_pixels_by_source_instance(uids,segment_numbers=list(range(1,len(subset)+1)))
        if not np.array_equal(got,np.stack([x[1] for x in subset],axis=-1)):raise RuntimeError('SEG roundtrip mismatch')
        segs.append(seg);paths.append(p)
        info.append({'file':p.name,'sop_uid':str(seg.SOPInstanceUID),'segments':len(subset),'segments_overlap':str(seg.SegmentsOverlap),'readback':'exact'})
    root=hd.sr.ContainerContentItem(name=code('REPORT','Synthetic dental research report'))
    contents=[hd.sr.TextContentItem(name=code('WARNING','Research warning'),value='SYNTHETIC GEOMETRY ONLY. NO DIAGNOSIS OR TREATMENT PLAN. NOT VERIFIED.',relationship_type='CONTAINS')]
    voxel=float(np.prod(im.GetSpacing()))
    for i,(item,mask) in enumerate(layers,1):
        container=hd.sr.ContainerContentItem(name=code('LAYER','Research layer'),relationship_type='CONTAINS')
        container.ContentSequence=[
            hd.sr.TextContentItem(name=code('LABEL','Layer label'),value=item['label'],relationship_type='CONTAINS'),
            hd.sr.NumContentItem(name=code('VOLUME','Synthetic mask volume'),value=int(mask.sum())*voxel,unit=Code('mm3','UCUM','cubic millimeter'),relationship_type='CONTAINS'),
            hd.sr.ImageContentItem(name=code('SEGREF','Referenced segmentation'),referenced_sop_class_uid=segs[0].SOPClassUID,referenced_sop_instance_uid=segs[0].SOPInstanceUID,referenced_segment_numbers=[i],relationship_type='CONTAINS')]
        contents.append(container)
    root.ContentSequence=contents
    sr=hd.sr.ComprehensiveSR(evidence=ordered+segs,content=root,series_instance_uid=generate_uid(),series_number=944,sop_instance_uid=generate_uid(),instance_number=1,manufacturer='AtlasMedAI',is_complete=False,is_final=False,is_verified=False)
    sr.SeriesDescription='AtlasMedAI synthetic research SR';p=out/'report.sr.dcm';sr.save_as(p,enforce_file_format=True);paths.append(p)
    arr=sitk.GetArrayFromImage(im);series=generate_uid()
    for i,d in enumerate(ordered):
        sc=render_sc(d,arr[i],[a[i] for _,a in layers],series,i+1,True,[x['label'] for x,_ in layers])
        p=out/f'overlay-{i+1:03}.sc.dcm';sc.save_as(p,enforce_file_format=True);paths.append(p)
    report={'clinical_use':False,'data_kind':'synthetic_fixture','source_series_sha256':series_digest(ordered),'source_series_uid':str(ordered[0].SeriesInstanceUID),'segments':info,'sr_state':str(sr.VerificationFlag),'derived_objects':len(paths),'files':[p.name for p in paths]}
    (out/'export_report.json').write_text(json.dumps(report,indent=2))
    return paths

if __name__=='__main__':
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='cmd',required=True)
    a=sp.add_parser('fixture');a.add_argument('root')
    a=sp.add_parser('export');a.add_argument('source');a.add_argument('manifest');a.add_argument('output');a.add_argument('--loopback-port',type=int)
    a=p.parse_args()
    if a.cmd=='fixture':make_fixture(a.root)
    else:
        files=write_export(a.source,a.manifest,a.output)
        if a.loopback_port:send(files,a.loopback_port,'TEST_PACS','ATLAS_AI')
        print(len(files),'DICOM objects')
