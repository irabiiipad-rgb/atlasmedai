"""Research surface extraction from the actual V0.7 model output; no diagnosis."""
import argparse,base64,json,struct
from pathlib import Path
import numpy as np
from skimage.measure import marching_cubes
LABELS={1:("Maxillaire / crâne","Maxillaire et partie du crâne","#e5b56f"),2:("Mandibule","Mandibule","#77a9dc"),3:("Dents supérieures","Dents supérieures","#f5ebd0"),4:("Dents inférieures","Dents inférieures","#c5eedc"),5:("Canal mandibulaire","Canal mandibulaire","#ff688c")}
def mesh(mask,spacing,origin,direction):
    if not mask.any():return None
    # Padding closes surfaces at the acquired ROI edge. These caps are computational, not anatomical.
    vertices,faces,_,_=marching_cubes(np.pad(mask.astype(np.uint8),1),level=.5,allow_degenerate=False,gradient_direction='descent')
    xyz=(vertices[:,::-1]-1)*spacing
    world=xyz@direction.reshape(3,3).T+origin
    # marching_cubes face order with the zyx-to-xyz permutation is outward for a proper direction matrix.
    if np.linalg.det(direction.reshape(3,3))<0:faces=faces[:,::-1]
    return world.astype('<f4'),faces.astype('<u4')
def stl(path,verts,faces):
    # binary STL: original LPS mm coordinates, no patient/UID metadata
    tri=verts[faces]; normals=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    norm=np.linalg.norm(normals,axis=1);normals/=np.maximum(norm[:,None],1e-12)
    arr=np.zeros(len(tri),dtype=[('normal','<f4',(3,)),('triangle','<f4',(3,3)),('attr','<u2')])
    arr['normal']=normals;arr['triangle']=tri
    with open(path,'wb') as f:
        f.write(b'AtlasMedAI research ROI - LPS millimeters'.ljust(80,b' '));f.write(struct.pack('<I',len(tri)));f.write(arr.tobytes())
def encode(a):return base64.b64encode(a.tobytes()).decode()
def generate(layers,source2d,out,overlays=(),fusion=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);mesh_dir=out/'stl';mesh_dir.mkdir(exist_ok=True)
    with np.load(layers,allow_pickle=False) as z:
        labels=z['anatomy'];spacing=z['spacing'];origin=z['origin'];direction=z['direction'];semantic=z['semantic_teeth'] if 'semantic_teeth' in z.files else None;corrected=z['corrected_teeth'] if 'corrected_teeth' in z.files else None;instances=z['tooth_instances'] if 'tooth_instances' in z.files else None
    if labels.ndim!=3 or not set(np.unique(labels))<=set(range(6)) or np.any(spacing<=0) or not np.allclose(direction.reshape(3,3)@direction.reshape(3,3).T,np.eye(3),atol=1e-5):raise ValueError('Invalid geometry / label map')
    if semantic is not None and semantic.shape!=labels.shape:raise ValueError('Mismatched semantic shape')
    if corrected is not None and (corrected.shape!=labels.shape or not set(np.unique(corrected))<=set(range(33))):raise ValueError('Invalid corrected mask')
    center=origin+direction.reshape(3,3)@((np.array(labels.shape[::-1])-1)*spacing/2)
    size=(np.array(labels.shape[::-1])-1)*spacing
    meta=[];payload=[]
    entries=[(str(k),v[0],v[1],v[2],labels==k,k in (1,2),True) for k,v in LABELS.items()]
    if semantic is not None:entries.append(('ts','ToothSeg sémantique','Branche expérimentale (non corrigée)','#ffe146',semantic>0,False,False))
    if corrected is not None:
        from toothseg_adapter import fdi
        if instances is not None:
            if instances.shape!=labels.shape or not np.array_equal(instances>0,corrected>0):raise ValueError('Invalid instance map')
            for region in np.unique(instances):
                if not region:continue
                mask=instances==region;group=np.unique(corrected[mask])
                if len(group)!=1 or not group[0]:raise ValueError('Ambiguous instance label')
                n=int(group[0]);entries.append((f'fdi-{fdi(n)}-r{int(region)}',f'Région {int(region)} · FDI {fdi(n)}', 'ToothSeg autocorrigé expérimental', ['#f7c45f','#52c9d7','#cf94ff','#f68b9e','#78de9e','#81a9ff','#f1e171','#e5a172'][(n-1)%8],mask,False,False))
        else:
            for n in np.unique(corrected):
                if n:entries.append((f'fdi-{fdi(int(n))}',f'FDI {fdi(int(n))} (candidate)', 'ToothSeg autocorrigé expérimental', ['#f7c45f','#52c9d7','#cf94ff','#f68b9e','#78de9e','#81a9ff','#f1e171','#e5a172'][(int(n)-1)%8],corrected==n,False,False))
    for item in overlays:
        if item['mask'].shape!=labels.shape:raise ValueError('Invalid overlay shape')
        entries.append((item['id'],item['label'],'Test géométrique, non pathologique' if item['data_kind']=='synthetic_test' else 'Masque externe non vérifié',item['color'],item['mask'],False,False))
    for k,name,desc,color,mask,bone,visible in entries:
        data=mesh(mask,spacing,origin,direction)
        if data is None:
            meta.append({"id":k,"label":name,"available":False,"voxels":0});continue
        vertices,faces=data;stl(mesh_dir/(k+'.stl'),vertices,faces)
        # Map LPS x/y/z -> right-handed scene x/z/-y, with ROI center translated to origin
        w=vertices-center
        scene=w[:,[0,2,1]].copy();scene[:,2]*=-1
        item={"id":k,"label":name,"desc":desc,"color":color,"bone":bone,"visible":visible,"positions":encode(scene.astype('<f4')),"indices":encode(faces),"vertices":len(vertices),"triangles":len(faces)}
        payload.append(item);meta.append({"id":k,"label":name,"available":True,"vertices":len(vertices),"triangles":len(faces),"voxels":int(mask.sum()),"stl":"stl/"+k+".stl"})
    report={"case":"STS-3D-Tooth ROI_L_017","clinical_use":False,"source":"Actual DentalSegmentator prediction V0.7, aligned grid at 0.35 mm","size_xyz":list(labels.shape[::-1]),"extent_mm":size.tolist(),"surfaces":meta,"geometry":"LPS mm STL, marching cubes 0.5; ROI boundary caps; no smoothing","toothseg":"experimental two-branch corrected FDI candidates" if corrected is not None else "optional experimental semantic foreground; not corrected instances"}
    if fusion is not None:report['overlay_research']=fusion
    (out/'surface_report.json').write_text(json.dumps(report,indent=2))
    library=(Path(__file__).parent/'vendor/three-r160.min.js').read_text()
    license_text=(Path(__file__).parent/'vendor/THREE-LICENSE.txt').read_text()
    template=(Path(__file__).parent/'mesh_viewer_template.html').read_text()
    result=template.replace('__THREE__',library.replace('</script','<\\/script')).replace('__LICENSE__',license_text.replace('--','—')).replace('__MESHES__',json.dumps(payload,separators=(',',':')).replace('<',chr(92)+'u003c')).replace('__META__',json.dumps(report,separators=(',',':')).replace('<',chr(92)+'u003c')).replace('__2D__',base64.b64encode(Path(source2d).read_bytes()).decode())
    (out/'viewer.html').write_text(result)
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('layers');p.add_argument('viewer2d');p.add_argument('out');a=p.parse_args();print(json.dumps(generate(a.layers,a.viewer2d,a.out),indent=2))
