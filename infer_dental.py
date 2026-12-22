"""Single-case nnU-Net adapter avoiding a multiprocessing DICOM service."""
import argparse,os
os.environ.setdefault("nnUNet_compile","F")
import torch
from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("model");p.add_argument("image");p.add_argument("output");p.add_argument("--device",default="cpu");p.add_argument("--tile-step",type=float,default=.5)
    a=p.parse_args()
    torch.set_num_threads(min(4,os.cpu_count() or 1))
    if not .25<=a.tile_step<=1:raise ValueError("tile step must be in [.25,1]")
    predictor=nnUNetPredictor(tile_step_size=a.tile_step,use_mirroring=False,perform_everything_on_device=a.device=="cuda",
        device=torch.device(a.device),verbose=True)
    predictor.initialize_from_trained_model_folder(a.model,(0,),checkpoint_name="checkpoint_final.pth")
    reader=predictor.plans_manager.image_reader_writer_class()
    image,props=reader.read_images([a.image])
    predictor.predict_single_npy_array(image,props,output_file_truncated=a.output)
