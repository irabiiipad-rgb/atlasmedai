#!/usr/bin/env bash
# Execute on a GPU instance only after rights and external research data are verified.
set -euo pipefail
ROOT="$(realpath "${1:?prepared dataset path required}")"
STEP="${2:?choose preflight, preprocess, train, predict or evaluate}"
export nnUNet_raw="$ROOT/nnUNet_raw"
export nnUNet_preprocessed="$ROOT/nnUNet_preprocessed"
export nnUNet_results="$ROOT/nnUNet_results"
export nnUNet_n_proc_DA="${nnUNet_n_proc_DA:-2}"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-2}"
HERE="$(cd "$(dirname "$0")" && pwd)"
python - "$ROOT" "$STEP" <<'PY'
import json,sys,pathlib,shutil
r=pathlib.Path(sys.argv[1]); step=sys.argv[2]
m=json.loads((r/'dataset_lock.json').read_text())
if m['clinical_use'] is not False: raise SystemExit('Research dataset required')
if step in ('train','predict') and m['data_kind']!='authorized_research': raise SystemExit('No training or inference on synthetic fixture through this launcher')
import torch,importlib.metadata
print('nnUNet',importlib.metadata.version('nnunetv2'),'PyTorch',torch.__version__,'CUDA',torch.cuda.is_available())
if torch.cuda.is_available():
    print(torch.cuda.get_device_name(0),'VRAM GiB',round(torch.cuda.get_device_properties(0).total_memory/2**30,1))
if step in ('train','predict') and not torch.cuda.is_available(): raise SystemExit('GPU unavailable')
print('Available storage GiB',round(shutil.disk_usage(r).free/2**30,1))
print('Dataset',m['dataset'],'case count',len(m['cases']))
PY
case "$STEP" in
 preflight) ;;
 preprocess) nnUNetv2_plan_and_preprocess -d 742 --verify_dataset_integrity -npfp 1 -np 1 -c 3d_fullres ;;
 train) nnUNetv2_train 742 3d_fullres 0 -device cuda ;;
 predict)
   if [[ -e "$ROOT/predictions" ]]; then echo 'Predictions directory already exists; refusing overwrite'; exit 1; fi
   nnUNetv2_predict -i "$nnUNet_raw/Dataset742_DentalLesions/imagesTs" -o "$ROOT/predictions" -d 742 -c 3d_fullres -f 0 -device cuda -npp 1 -nps 1
   ;;
 evaluate) python "$HERE/pathology_training.py" evaluate "$ROOT" "$ROOT/predictions" "$ROOT/evaluation.json" ;;
 *) echo 'Unknown step' >&2; exit 1 ;;
esac
