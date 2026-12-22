"""Research-only panoramic detector, ONNX CPU, pinned graph and approved samples."""
import argparse,hashlib,json,time
from pathlib import Path
import numpy as np
from PIL import Image

MODEL_SHA='4cee38b54203634d895ed30a8910f5d7c4cefe22b18f9116b5561d9dd6e83a71'
MODEL_REV='8bef2036b099e80e51f93f24de4b0c0edd366256'
APPROVED={'A_L_001': '5f2d870000250e85e12dd2fba2c4de09f1862618231afe7c158de43d8513cc7d', 'A_L_002': '270e30f9c12102c4ebaf287b6ca4bc85e5171132a54b03312274287512f60d20', 'A_L_003': 'ebf0328afe12845ea93c18053adb815c9148404be7b1da5d8f559f25cd4982c7', 'A_L_004': 'ecc6443511ef9a5a0d6711441e42a2eeb12355c4f58e72de677d63d6a94d4eab', 'A_L_005': 'a25a13073e48b3db55056e3feb8a62a1666d925e653c2653c84ee8472b38f844', 'A_L_006': '1fe838bb78ed09343caebcc341ec7c8f279af122a5a2ec1435fd0132003b2a1b', 'A_L_007': 'af5c2eef2e3ec56fab5f7ea49b20a1f453a3b39b3690d3c286051ae41b3601b2', 'A_L_008': 'c9d0a7e244292d940dab7097b196112845a4759630d38e10e73ae209388ff979', 'A_L_009': 'b22fae8f0b880cb90b7c389c7cde02b9d0e7887831df6c7bf36c43b3a899a703', 'A_L_010': 'd43488a3516fab0b809dd9c1b22326c2e71003197c8089f5aa1dc1c5e9add800'}
NAMES=['caries','periapical_lesion','impacted_tooth']
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def preprocess(rgb,size=640):
    if rgb.ndim!=3 or rgb.shape[-1]!=3 or rgb.dtype!=np.uint8:raise ValueError('Expected uint8 RGB')
    h,w=rgb.shape[:2];scale=min(size/w,size/h)
    nw,nh=round(w*scale),round(h*scale);dx=(size-nw)//2;dy=(size-nh)//2
    canvas=np.full((size,size,3),114,np.uint8);canvas[dy:dy+nh,dx:dx+nw]=np.asarray(Image.fromarray(rgb).resize((nw,nh),Image.Resampling.BILINEAR))
    return canvas.transpose(2,0,1)[None].astype(np.float32)/255,(w,h,nw/w,nh/h,dx,dy)
def iou(box,boxes):
    inter=np.maximum(0,np.minimum(box[2:],boxes[:,2:])-np.maximum(box[:2],boxes[:,:2])).prod(1)
    area=np.maximum(0,box[2:]-box[:2]).prod();areas=np.maximum(0,boxes[:,2:]-boxes[:,:2]).prod(1)
    return inter/np.maximum(area+areas-inter,1e-9)
def decode(out,geom,threshold=.45,nms=.35):
    if not (0<threshold<=1 and 0<nms<=1):raise ValueError('Invalid thresholds')
    if out.shape!=(1,7,8400) or not np.isfinite(out).all():raise ValueError('Unexpected detector output')
    p=out[0].T; scores=p[:,4:].max(1);classes=p[:,4:].argmax(1)
    if np.any((p[:,4:]<0)|(p[:,4:]>1)):raise ValueError('Model scores out of range')
    pidx=np.flatnonzero(scores>=threshold);p=p[pidx];scores=scores[pidx];classes=classes[pidx]
    b=np.concatenate((p[:,:2]-p[:,2:4]/2,p[:,:2]+p[:,2:4]/2),axis=1)
    w,h,sx,sy,dx,dy=geom
    b[:,[0,2]]=np.clip((b[:,[0,2]]-dx)/sx,0,w);b[:,[1,3]]=np.clip((b[:,[1,3]]-dy)/sy,0,h)
    keep=[]
    for cls in range(3):
        q=np.flatnonzero((classes==cls)&(b[:,2]>b[:,0])&(b[:,3]>b[:,1]))
        q=q[np.argsort(-scores[q],kind='stable')]
        while len(q):
            i=q[0];keep.append(i);q=q[1:];q=q[iou(b[i],b[q])<=nms]
    keep=sorted(keep,key=lambda i:-scores[i])[:100]
    return [{'class':NAMES[int(classes[i])],'score':round(float(scores[i]),6),'box_xyxy':[round(float(x),2) for x in b[i]],'fdi':None,'review':'unverified'} for i in keep]
def load_model(path):
    import onnxruntime as ort
    if sha(path)!=MODEL_SHA:raise ValueError('Unrecognized graph SHA-256')
    opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1
    s=ort.InferenceSession(str(path),sess_options=opts,providers=['CPUExecutionProvider'])
    if [(i.name,i.shape,i.type) for i in s.get_inputs()]!=[('images',[1,3,640,640],'tensor(float)')]:raise ValueError('Unexpected graph input')
    if [(o.name,o.shape,o.type) for o in s.get_outputs()]!=[('output0',[1,7,8400],'tensor(float)')]:raise ValueError('Unexpected graph output')
    return s
def run(weights,source,approved,output):
    source=Path(source);approved=Path(approved)
    records=json.loads(approved.read_text());match=[r for r in records if r['sha256']==sha(source) and source.stem==r['id']]
    if len(match)!=1 or APPROVED.get(source.stem)!=sha(source):raise ValueError('Only pinned public research panoramics allowed')
    a=np.asarray(Image.open(source).convert('RGB'));x,geo=preprocess(a)
    s=load_model(weights);t=time.monotonic();o=s.run(['output0'],{'images':x})[0];dt=time.monotonic()-t
    detections=decode(o,geo)
    report={'case_id':match[0]['id'],'source_sha256':match[0]['sha256'],'source_dataset':'STS-2D-Tooth adult, CC BY 4.0','modality':'panoramic_2d','clinical_use':False,'model':'Liodon AI YOLO11n','model_revision':MODEL_REV,'model_sha256':MODEL_SHA,'license':'CC BY-NC 4.0; ONNX metadata AGPL-3.0; research only, commercial rights unresolved','width':a.shape[1],'height':a.shape[0],'threshold':.45,'nms_iou':.35,'inference_seconds':round(dt,3),'classes_evaluated':NAMES,'detections':detections,'state':'candidates_returned' if detections else 'no_candidate_returned_not_negative_diagnosis','fdi_association':'not performed','pathology_reference':'no independent pathology reference available','review_required':True}
    Path(output).write_text(json.dumps(report,indent=2));return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('weights');p.add_argument('source');p.add_argument('approved');p.add_argument('output');a=p.parse_args();print(json.dumps(run(a.weights,a.source,a.approved,a.output),indent=2))
