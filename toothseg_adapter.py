"""AtlasMedAI research adapter for official ToothSeg two-branch checkpoints.

Full-volume mode follows the published workflow. The probe is a computational
smoke test with an artificial tensor, not the full inference workflow.
"""
import argparse,json,os,subprocess,sys
from pathlib import Path
os.environ.setdefault('nnUNet_compile','F')
SEM='Dataset121_ToothFairy2_Teeth'
INST='Dataset123_ToothFairy2fixed_teeth_spacing02_brd3px'

def resolve(root,dataset):
    paths=list(Path(root).glob(f'**/{dataset}/*/fold_5/checkpoint_final.pth'))
    if len(paths)!=1:raise ValueError(f'Expected one official fold_5 checkpoint for {dataset}, found {len(paths)}')
    p=paths[0].parent.parent
    for name in ('dataset.json','plans.json'):
        if not (p/name).is_file():raise ValueError(f'Missing {name}')
    return p

def fdi(n):
    if not 1<=n<=32:raise ValueError('Expected class 1..32')
    return ((n-1)//8+1)*10+(n-1)%8+1

def predictor(model,device):
    import torch
    from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor
    torch.set_num_threads(min(4,os.cpu_count() or 1))
    p=nnUNetPredictor(use_mirroring=False,perform_everything_on_device=device=='cuda',
       device=torch.device(device),verbose=True)
    # The official trainers change augmentation, not network architecture.
    # Initialize from the saved plan explicitly so unrelated optional trainers
    # are not imported on newer PyTorch runtimes.
    from nnunetv2.utilities.plans_handling.plans_handler import PlansManager
    from nnunetv2.utilities.label_handling.label_handling import determine_num_input_channels
    from nnunetv2.utilities.get_network_from_plans import get_network_from_plans
    ds=json.loads((model/'dataset.json').read_text())
    pm=PlansManager(json.loads((model/'plans.json').read_text()))
    ck=torch.load(model/'fold_5/checkpoint_final.pth',map_location='cpu',weights_only=False)
    if ck['trainer_name'] not in ('nnUNetTrainer','nnUNetTrainer_onlyMirror01_DASegOrd0'):
        raise ValueError('Unexpected trainer')
    cm=pm.get_configuration(ck['init_args']['configuration'])
    net=get_network_from_plans(cm.network_arch_class_name,cm.network_arch_init_kwargs,
      cm.network_arch_init_kwargs_req_import,determine_num_input_channels(pm,cm,ds),
      pm.get_label_manager(ds).num_segmentation_heads,allow_init=False,deep_supervision=False)
    net.load_state_dict(ck['network_weights'],strict=True)
    p.manual_initialization(net,pm,cm,[ck['network_weights']],ds,ck['trainer_name'],ck.get('inference_allowed_mirroring_axes'))
    return p

def probe(root,device):
    import torch
    for dataset,classes in ((SEM,33),(INST,3)):
        p=predictor(resolve(root,dataset),device)
        p.network.load_state_dict(p.list_of_parameters[0])
        p.network.to(device).eval()
        # Using one 64-cubed tensor ONLY to exercise actual pretrained parameters.
        with torch.inference_mode():
            y=p.network(torch.zeros((1,1,64,64,64),device=device))
            if isinstance(y,(list,tuple)):y=y[0]
        assert y.shape==(1,classes,64,64,64),tuple(y.shape)
        assert torch.isfinite(y).all()
        print(f'{dataset}: actual checkpoint forward pass, shape={tuple(y.shape)}',flush=True)
        del p,y

def branch(model,image,out,device,prob,experimental_cpu_tiles=False):
    p=predictor(Path(model),device)
    if experimental_cpu_tiles:
        if device!='cpu':raise ValueError('Experimental tiles CPU only')
        # Use original base-plan tile size instead of the large training override.
        # Experimental branch only: not equivalent to the official GPU inference.
        base=p.plans_manager.get_configuration('3d_fullres').patch_size
        p.configuration_manager.configuration['patch_size']=list(base)
        print('Experimental CPU tile size:',base,flush=True)
    reader=p.plans_manager.image_reader_writer_class()
    a,props=reader.read_images([str(image)])
    p.predict_single_npy_array(a,props,output_file_truncated=str(out),save_or_return_probabilities=prob)

def run(folder,expected,root,repo,out,device):
    # Research-only test source guard inherited from V0.2.
    from dental import read_series,volume_from_series
    import SimpleITK as sitk
    import numpy as np
    from scipy.stats import multivariate_normal
    ds=read_series(folder)
    if len(ds)!=expected or expected<2:raise ValueError('Wrong source instance count')
    _,img=volume_from_series(folder,ds)
    root,repo,out=map(lambda p:Path(p).resolve(),(root,repo,out))
    sem,inst=resolve(root,SEM),resolve(root,INST)
    if device!='cuda':raise ValueError('Full official inference requires a validated GPU environment; use probe for CPU smoke test')
    out.mkdir(parents=True,exist_ok=False)
    for d in ('semantic','border','instances','resized','final'):(out/d).mkdir()
    original=out/'source.nii.gz';sitk.WriteImage(img,str(original))
    spacing=(0.2,)*3
    size=[max(1,int(round(n*s/t))) for n,s,t in zip(img.GetSize(),img.GetSpacing(),spacing)]
    resized=sitk.Resample(img,size,sitk.Transform(),sitk.sitkLinear,img.GetOrigin(),spacing,img.GetDirection(),-1000.0,sitk.sitkFloat32)
    inst_input=out/'instance_input.nii.gz';sitk.WriteImage(resized,str(inst_input))
    # Keep branches in isolated sequential processes, releasing GPU memory.
    for model,im,target,prob in [(sem,original,out/'semantic'/'case',True),(inst,inst_input,out/'border'/'case',False)]:
        args=[sys.executable,str(Path(__file__).resolve()),'branch',str(model),str(im),str(target),'--device',device]
        if prob:args.append('--prob')
        subprocess.run(args,check=True,timeout=7200)
    sys.path.insert(0,str(repo))
    from toothseg.toothseg.postprocess_predictions.border_core_to_instances import load_convert_semantic_to_instance_save
    from toothseg.toothseg.postprocess_predictions.assign_mincost_tooth_labels import process_case
    load_convert_semantic_to_instance_save(str(out/'border'/'case.nii.gz'),str(out/'instances'/'case.nii.gz'),16,0,True,16)
    ins=sitk.ReadImage(str(out/'instances'/'case.nii.gz'))
    res=sitk.Resample(ins,img,sitk.Transform(),sitk.sitkNearestNeighbor,0,ins.GetPixelID())
    instfile=out/'resized'/'case.nii.gz';sitk.WriteImage(res,str(instfile))
    if np.any(sitk.GetArrayViewFromImage(res)):
        pair=json.loads((repo/'toothseg/datasets/toothfairy2/fdi_pair_distrs.json').read_text())
        normals=[[None if i//16!=j//16 else multivariate_normal(mean=pair['means'][i][j][:2],cov=np.array(pair['covs'][i][j])[:2,:2]) for j in range(32)] for i in range(32)]
        process_case(out/'semantic',out/'final',normals,True,instfile)
    else:
        sitk.WriteImage(res,str(out/'final'/'case.nii.gz'))
    result=out/'final'/'case.nii.gz'
    mask=sitk.ReadImage(str(result))
    a=sitk.GetArrayFromImage(mask)
    if mask.GetSize()!=img.GetSize() or np.any((a<0)|(a>32)):raise ValueError('Unexpected label grid')
    for u,v in [(mask.GetOrigin(),img.GetOrigin()),(mask.GetSpacing(),img.GetSpacing()),(mask.GetDirection(),img.GetDirection())]:
        if not np.allclose(u,v,atol=1e-4):raise ValueError('Geometry mismatch')
    (out/'manifest.json').write_text(json.dumps({'clinical_use':False,'fold':5,'source_count':expected,'labels':{int(n):fdi(int(n)) for n in np.unique(a) if n}},indent=2))
    print(result)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('probe');s.add_argument('weights');s.add_argument('--device',default='cpu')
    s=sub.add_parser('branch');s.add_argument('model');s.add_argument('image');s.add_argument('output');s.add_argument('--device',default='cuda');s.add_argument('--prob',action='store_true');s.add_argument('--experimental-cpu-tiles',action='store_true')
    s=sub.add_parser('run');s.add_argument('source');s.add_argument('weights');s.add_argument('repo');s.add_argument('output');s.add_argument('--expected',type=int,required=True);s.add_argument('--device',default='cuda')
    a=p.parse_args()
    if a.cmd=='probe':probe(a.weights,a.device)
    elif a.cmd=='branch':branch(a.model,a.image,a.output,a.device,a.prob,a.experimental_cpu_tiles)
    else:run(a.source,a.expected,a.weights,a.repo,a.output,a.device)
