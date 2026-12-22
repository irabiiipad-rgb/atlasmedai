"""Full local C-STORE demo: CT geometric fixture + actual 2D model, retry test."""
import json,socket,sys,time
from pathlib import Path
import pydicom
from dental import synthetic,send,start_receiver
from caries import synthetic as synthetic_2d
from orchestrator import Orchestrator
from dashboard import page
def port():
    with socket.socket() as s:s.bind(("127.0.0.1",0));return s.getsockname()[1]
def manifest(files):
    ds=[pydicom.dcmread(f) for f in files]
    return str(ds[0].StudyInstanceUID),str(ds[0].SeriesInstanceUID),[str(d.SOPInstanceUID) for d in ds]
def main():
    root=Path(sys.argv[2]);root.mkdir(parents=True,exist_ok=False)
    recv,ret=port(),port()
    cfg={"caries_weights":str(Path(sys.argv[1]).resolve()),"pacs_port":ret}
    if len(sys.argv)>3:cfg["dental_model"]=str(Path(sys.argv[3]).resolve())
    else:cfg["ct_demo"]=True
    o=Orchestrator(root,cfg)
    receiver=start_receiver(o.inbox,recv,"ATLAS_AI","TEST_SCANNER",False,source_only=True,guard=o.guard)
    try:
        synthetic(root/"scanner/ct");ct=sorted((root/"scanner/ct").glob("*.dcm"))
        x=synthetic_2d(root/"scanner/x.dcm")
        jct=o.register(*manifest(ct));jx=o.register(*manifest([x]),view="bitewing")
        send(ct[:-1],recv,"ATLAS_AI","TEST_SCANNER")
        o.tick();assert o.get(jct)["state"]=="waiting"
        send(ct[-1:],recv,"ATLAS_AI","TEST_SCANNER")
        send([x],recv,"ATLAS_AI","TEST_SCANNER")
        send([x],recv,"ATLAS_AI","TEST_SCANNER") # exact retransmission
        assert o.register(*manifest([x]),view="bitewing")==jx
        # Destination intentionally absent: processing succeeds, returns fail.
        o.tick()
        assert all(o.get(j)["state"]=="return_failed" for j in (jct,jx))
        saved={j:json.loads(o.get(j)["outputs"]) for j in (jct,jx)}
        # New orchestrator object simulates restart; persisted output reused.
        o=Orchestrator(root,o.config);o.recover()
        pacs=start_receiver(root/"pacs",ret,"TEST_PACS","ATLAS_AI",False)
        try:
            for j in (jct,jx):o.retry(j)
            o.tick()
            assert all(o.get(j)["state"]=="delivered" for j in (jct,jx))
            for j in (jct,jx):assert saved[j]==json.loads(o.get(j)["outputs"])
            received={str(pydicom.dcmread(p).SOPInstanceUID) for p in (root/"pacs").rglob("*.dcm")}
            assert received=={x["uid"] for outputs in saved.values() for x in outputs}
            report={"jobs":o.list(),"events":o.events(),"received_objects":len(received),"input_completion_verified":True,"duplicate_idempotence":True,"retry_preserves_uids":True,"clinical_use":False}
            (root/"test_report.json").write_text(json.dumps(report,indent=2))
            (root/"dashboard_snapshot.html").write_text(page(o).replace('<meta http-equiv="refresh" content="5">',"").replace('Supervision locale · Lecture seule','Instantané de démonstration').replace('Actualisation automatique toutes les 5 secondes · Heure UTC','Instantané statique · Heure UTC'))
            print(json.dumps({"jobs":[{"route":r["route"],"state":r["state"],"outputs":len(json.loads(r["outputs"])),"attempts":r["attempts"],"returns":r["returns"],"elapsed":r["elapsed"]} for r in o.list()],"objects":len(received),"retry_preserves_uids":True},indent=2))
        finally:pacs.shutdown()
    finally:receiver.shutdown()
if __name__=="__main__":main()
