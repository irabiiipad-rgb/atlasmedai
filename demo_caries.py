"""Real-model local end-to-end demonstration; no real patient data."""
import sys,socket,json
from pathlib import Path
import pydicom
from caries import synthetic,run
from dental import start_receiver,send

def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0));return s.getsockname()[1]

root=Path(sys.argv[2]);root.mkdir(parents=True,exist_ok=False)
source=synthetic(root/"source.dcm")
a,b=port(),port()
receiver=start_receiver(root/"inbox",a,"ATLAS_AI","TEST_SCANNER",False)
pacs=start_receiver(root/"pacs",b,"TEST_PACS","ATLAS_AI",False)
try:
    send([source],a,"ATLAS_AI","TEST_SCANNER")
    inbox=list((root/"inbox").rglob("*.dcm"));assert len(inbox)==1
    result=run(inbox[0],"bitewing",sys.argv[1],root/"result")
    send(result,b,"TEST_PACS","ATLAS_AI")
    received=list((root/"pacs").rglob("*.dcm"))
    ids=lambda files:{str(pydicom.dcmread(p).SOPInstanceUID) for p in files}
    assert ids(received)==ids(result)
    d=json.loads((root/"result/manifest.json").read_text())
    report={"input_c_store":len(inbox),"return_c_store":len(received),"uid_match":True,
            "generated_sop_classes":[str(pydicom.dcmread(p).SOPClassUID) for p in result],
            "result":d}
    (root/"test_report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
finally:
    receiver.shutdown();pacs.shutdown()
