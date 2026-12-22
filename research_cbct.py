"""Offline research-only STS-Tooth benchmark; never routes to clinical DICOM."""
import argparse,base64,hashlib,io,json
from pathlib import Path
import numpy as np
import SimpleITK as sitk
from PIL import Image
from toothseg_adapter import fdi

SOURCE_HASH="c18edd22dd2adeba7f96b5d56dc1c14ab74dfd2e39bec686e51061f5a117332a"
REFERENCE_HASH="e37c5035e3add28d328455757a96fcd68bfcf070b1d5b055c1731410a7465601"
ANATOMY={1:"Crâne / maxillaire",2:"Mandibule",3:"Dents supérieures",4:"Dents inférieures",5:"Canal mandibulaire"}
COLORS=np.array([[0,0,0],[255,172,75],[84,167,255],[48,220,168],[48,220,168],[255,93,153]],dtype=np.uint8)
def digest(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
    return h.hexdigest()
def same_grid(a,b):
    return a.GetSize()==b.GetSize() and all(np.allclose(x,y,atol=1e-5,rtol=0) for x,y in [(a.GetSpacing(),b.GetSpacing()),(a.GetOrigin(),b.GetOrigin()),(a.GetDirection(),b.GetDirection())])
def prepare(scan,mask,output):
    if digest(scan)!=SOURCE_HASH or digest(mask)!=REFERENCE_HASH:raise ValueError("Only pinned published STS-Tooth research sample")
    out=Path(output);out.mkdir(parents=True,exist_ok=False)
    i=sitk.ReadImage(str(scan));m=sitk.ReadImage(str(mask))
    if not same_grid(i,m):raise ValueError("Source/reference grid mismatch")
    original={"size":i.GetSize(),"spacing_mm":i.GetSpacing(),"origin":i.GetOrigin(),"direction":i.GetDirection()}
    i=sitk.DICOMOrient(i,"LPS");m=sitk.DICOMOrient(m,"LPS")
    sp=(.35,)*3;size=[int(round((n-1)*a/b))+1 for n,a,b in zip(i.GetSize(),i.GetSpacing(),sp)]
    source=sitk.Resample(i,size,sitk.Transform(),sitk.sitkLinear,i.GetOrigin(),sp,i.GetDirection(),-1000,sitk.sitkInt16)
    ref=sitk.Resample(m,source,sitk.Transform(),sitk.sitkNearestNeighbor,0,sitk.sitkUInt8)
    sitk.WriteImage(source,str(out/"source.nii.gz"));sitk.WriteImage(ref,str(out/"reference.nii.gz"))
    (out/"provenance.json").write_text(json.dumps({"dataset":"STS-3D-Tooth ROI_L_017","doi":"10.5281/zenodo.10597292","license":"CC BY 4.0","source_sha256":SOURCE_HASH,"reference_sha256":REFERENCE_HASH,"original":original,"research_spacing_mm":sp,"clinical_use":False},indent=2))
def labels(image,ref,maxvalue):
    if not same_grid(image,ref):raise ValueError("Prediction/reference grid mismatch")
    a=sitk.GetArrayFromImage(image)
    if not np.isfinite(a).all() or not np.all(a==a.astype(np.int64)) or np.any((a<0)|(a>maxvalue)):raise ValueError("Unexpected label map")
    return a.astype(np.uint8)
def compare(a,b):
    a=np.asarray(a,dtype=bool);b=np.asarray(b,dtype=bool)
    tp=int(np.count_nonzero(a&b));na=int(a.sum());nb=int(b.sum())
    return {"predicted_voxels":na,"reference_voxels":nb,"intersection":tp,"dice":2*tp/(na+nb) if na+nb else None,"precision":tp/na if na else None,"recall":tp/nb if nb else None}
def png(a):
    f=io.BytesIO();Image.fromarray(a).save(f,format="PNG");return "data:image/png;base64,"+base64.b64encode(f.getvalue()).decode()
def contour(a):
    p=np.pad(a,1,constant_values=False)
    eroded=p[1:-1,1:-1]&p[:-2,1:-1]&p[2:,1:-1]&p[1:-1,:-2]&p[1:-1,2:]
    return a&~eroded
def display(raw,anatomy,teeth,reference):
    grey=np.clip((raw.astype(float)+800)/3000*255,0,255).astype(np.uint8)
    base=np.repeat(grey[...,None],3,axis=-1);result={"source":png(base),"width":int(raw.shape[1]),"height":int(raw.shape[0])}
    layers={}
    for key,lab in [("anatomy",anatomy),("tooth",teeth),("reference",reference)]:
        if lab is None:continue
        layer=np.zeros((*lab.shape,4),np.uint8)
        for i in np.unique(lab):
            if i==0:continue
            color=COLORS[int(i)] if key=="anatomy" else ((255,225,70) if key=="tooth" else (239,98,198))
            region=contour(lab==i);layer[region,:3]=color;layer[region,3]=255
        layers[key]=png(layer)
    result.update(layers);return result
def report(run,output):
    run=Path(run);out=Path(output);out.mkdir(parents=True,exist_ok=False)
    source=sitk.ReadImage(str(run/"source.nii.gz"));ref=sitk.ReadImage(str(run/"reference.nii.gz"))
    truth=labels(ref,source,255);a=labels(sitk.ReadImage(str(run/"dental.nii.gz")),source,5)
    t=labels(sitk.ReadImage(str(run/"tooth_semantic.nii.gz")),source,32) if (run/"tooth_semantic.nii.gz").exists() else None
    r={"case":"STS-3D-Tooth ROI_L_017","license":"CC BY 4.0","clinical_use":False,"source_is_research_roi":True,"spacing_mm":source.GetSpacing(),"size":source.GetSize(),"anatomy":{ANATOMY[k]:int((a==k).sum()) for k in ANATOMY},"reference_labels":[int(x) for x in np.unique(truth)],"dental_tooth_foreground":compare(np.isin(a,[3,4]),truth>0),"toothseg_semantic":None,"pathology_3d":"not evaluated","treatment_plan":"not generated","human_review":{"state":"required","items":["Vérifier la géométrie et la visibilité des structures sur les coupes originales.","Vérifier les contours anatomiques et les différences entre modèles.","Vérifier toute numérotation candidate sur le volume original ; la branche sémantique seule ne suffit pas.","Aucune détection de pathologie 3D ni évaluation thérapeutique réalisée."]}}
    if t is not None:
        r["toothseg_semantic"]={"mode":"experimental CPU tile size, semantic branch only, not self-corrected instance segmentation","candidate_fdi":[fdi(int(x)) for x in np.unique(t) if x],"comparison":compare(t>0,truth>0),"anatomical_agreement":compare(t>0,np.isin(a,[3,4]))}
    (out/"report.json").write_text(json.dumps(r,indent=2))
    # Multiple aligned channels, no forced consensus and no overwrite of conflicting voxels.
    np.savez_compressed(out/"model_layers.npz",anatomy=a,**({"semantic_teeth":t} if t is not None else {}),spacing=source.GetSpacing(),origin=source.GetOrigin(),direction=source.GetDirection())
    raw=sitk.GetArrayFromImage(source)
    views={}
    # choose 9 evenly spaced sections per plane: not cherry-picked by model/reference
    for plane,axis in [("Axial",0),("Coronal",1),("Sagittal",2)]:
        ids=np.linspace(0,raw.shape[axis]-1,11,dtype=int)[1:-1]
        views[plane]=[dict(index=int(i),**display(*[np.take(v,i,axis=axis) if v is not None else None for v in (raw,a,t,truth)])) for i in ids]
    html_report(r,views,out/"viewer.html")
    return r
def html_report(r,views,path):
    metrics=r["dental_tooth_foreground"];t=r["toothseg_semantic"]
    pct=lambda n:"n/a" if n is None else f"{n*100:.1f}%"
    sem=pct(t["comparison"]["dice"]) if t else "Non exécutée"
    candidates=", ".join(map(str,t["candidate_fdi"])) if t else "Non disponible"
    data=json.dumps(views,separators=(",",":"))
    html="""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AtlasMedAI Dental | V0.7 recherche</title><style>
    *{box-sizing:border-box}body{margin:0;background:#edf2f7;color:#152b3f;font:15px/1.5 system-ui,sans-serif}header{background:#102a43;padding:22px 5%;color:white;font-size:22px;font-weight:700}header span{color:#79e2bc}main{max-width:1250px;margin:auto;padding:28px 20px}h1{margin:0;font-size:30px}.note{background:#fff4da;color:#85571b;padding:12px 16px;border-radius:8px;margin:15px 0}.grid{display:grid;grid-template-columns:minmax(0,2fr) minmax(260px,1fr);gap:18px}.panel{background:white;border:1px solid #d8e1eb;border-radius:12px;padding:18px}h2{margin:0 0 12px;font-size:19px}label{display:block;padding:7px 0}input[type=checkbox]{accent-color:#13846a}select,input[type=range]{width:100%}select{padding:8px;border:1px solid #becbd7;border-radius:6px}.viewport{position:relative;background:#0b1119;height:490px;display:grid;place-items:center;border-radius:8px;overflow:hidden}.stack{position:relative;width:min(100%,440px);height:auto}.stack img{display:block;width:100%;image-rendering:auto}.stack img:not(:first-child){position:absolute;inset:0}.metric{font-size:30px;font-weight:700;color:#13775b}.muted{color:#64748b;font-size:13px}.legend{display:flex;gap:12px;flex-wrap:wrap;font-size:13px}.legend i{width:10px;height:10px;display:inline-block;border-radius:2px}.legend .a{background:#38dba8}.legend .t{background:#ffe146}.legend .r{background:#ef62c6}@media(max-width:700px){.grid{grid-template-columns:1fr}.viewport{height:340px}}</style></head>
    <body><header>AtlasMedAI <span>Dental</span> · V0.7</header><main><h1>CBCT de recherche — superposition multimodèle</h1><p class="muted">STS-3D-Tooth · ROI_L_017 · 0,35 mm · données publiées, CC BY 4.0</p><div class="note">Recherche uniquement. Pas d'interprétation individuelle, ni recommandation de traitement. La numérotation sémantique est expérimentale et non corrigée.</div><div class="grid"><section class="panel"><div class="viewport"><div class="stack"><img id="source" alt="Coupe CBCT de recherche"><img id="anatomy" alt="Contours anatomiques"><img id="tooth" alt="Contours ToothSeg"><img id="reference" alt="Contours du masque de référence"></div></div><div class="legend"><span><i class="a"></i> Anatomie (couleurs par classe)</span><span><i class="t"></i> ToothSeg sémantique</span><span><i class="r"></i> Référence</span></div><label>Plan<select id="plane"><option>Axial</option><option>Coronal</option><option>Sagittal</option></select></label><label id="slicelabel">Coupe</label><input type="range" id="slice" min="0" max="8" value="4"></section><aside class="panel"><h2>Couches superposées</h2><label><input type="checkbox" id="anatomyToggle" checked> DentalSegmentator · anatomie</label><label><input type="checkbox" id="toothToggle" checked> ToothSeg · sémantique expérimentale</label><label><input type="checkbox" id="referenceToggle"> Annotation de référence</label><hr><h2>Recouvrement avec référence</h2><div class="muted">DentalSegmentator — Dice du masque dentaire binaire</div><div class="metric">__DICE__</div><div class="muted">ToothSeg sémantique — Dice binaire</div><div class="metric">__SEM__</div><p class="muted">Un seul ROI, métriques exploratoires. La référence peut ne couvrir qu'une partie des dents.</p><h2>Classes FDI candidates</h2><p>__FDI__</p><p class="muted">Classes présentes dans la sortie brute, pas une confirmation de dents présentes/absentes.</p></aside></div><p class="muted">Attribution : Wang et al., Scientific Data 12, 117 (2025), DOI 10.1038/s41597-024-04306-9. Source Zenodo 10597292 ; miroir MedOtter/STS-3D-Tooth. Rééchantillonnage et contours AtlasMedAI.</p></main><script>const views=__DATA__;const el=id=>document.getElementById(id);function render(){const v=views[el('plane').value][+el('slice').value];const vp=document.querySelector('.viewport');document.querySelector('.stack').style.width=Math.min(440,vp.clientWidth,vp.clientHeight*v.width/v.height)+'px';el('slicelabel').textContent='Coupe '+v.index+' · '+(+el('slice').value+1)+'/9';for(const k of ['source','anatomy','tooth','reference']){const i=el(k);if(v[k])i.src=v[k];i.style.display=v[k]&&(k==='source'||el(k+'Toggle').checked)?'block':'none';}el('toothToggle').disabled=!v.tooth;}document.querySelectorAll('input,select').forEach(e=>e.addEventListener('input',render));window.addEventListener('resize',render);render();</script></body></html>"""
    path.write_text(html.replace("__DICE__",pct(metrics["dice"])).replace("__SEM__",sem).replace("__FDI__",candidates).replace("__DATA__",data))
if __name__=="__main__":
    p=argparse.ArgumentParser();s=p.add_subparsers(dest="cmd",required=True)
    x=s.add_parser("prepare");x.add_argument("scan");x.add_argument("mask");x.add_argument("output")
    x=s.add_parser("report");x.add_argument("run");x.add_argument("output")
    a=p.parse_args()
    if a.cmd=="prepare":prepare(a.scan,a.mask,a.output)
    else:print(json.dumps(report(a.run,a.output),indent=2))
