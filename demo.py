"""Demonstrate the full local C-STORE round trip without actual patient data."""
import argparse
from pathlib import Path
import socket
import pydicom
from PIL import Image
from dental import synthetic, start_receiver, send, process

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        return s.getsockname()[1]

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--output",default="demo-output")
    args=cli.parse_args()
    root=Path(args.output)
    root.mkdir(parents=True,exist_ok=False)
    study,series=synthetic(root/"scanner")
    p,q=free_port(),free_port()
    a=start_receiver(root/"inbox",p,"ATLAS_AI","TEST_SCANNER",False)
    b=None
    try:
        b=start_receiver(root/"pacs",q,"TEST_PACS","ATLAS_AI",False)
        send(sorted((root/"scanner").glob("*.dcm")),p,"ATLAS_AI","TEST_SCANNER")
        print("12 synthetic CT slices received by AtlasMedAI")
        result=process(root/"inbox"/study/series,root/"result")
        send(result,q,"TEST_PACS","ATLAS_AI")
        print(f"{len(result)} derived DICOM SC files delivered to test PACS")
        Image.fromarray(pydicom.dcmread(result[len(result)//2]).pixel_array).save(root/"preview.png")
        print("Result:",root/"pacs")
        print("Synthetic test only. Not diagnostic.")
    finally:
        a.shutdown()
        if b is not None:b.shutdown()
if __name__=="__main__":main()
