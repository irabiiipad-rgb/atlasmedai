"""Actual Orthanc C-STORE → AI → Orthanc → QIDO/WADO/OHIF integration test."""
import argparse,io,json,secrets,socket,time,hashlib
from email.parser import BytesParser
from email.policy import default
from pathlib import Path
from urllib.parse import urlencode
import numpy as np
import pydicom
import highdicom as hd
from pydicom.uid import CTImageStorage,SegmentationStorage,ComprehensiveSRStorage,SecondaryCaptureImageStorage
from dental import synthetic,send,start_receiver
from caries import synthetic as xray
from orchestrator import Orchestrator
from orthanc_local import start

def port():
    with socket.socket() as s:s.bind(("127.0.0.1",0));return s.getsockname()[1]
def tags(d):return str(d.StudyInstanceUID),str(d.SeriesInstanceUID),str(d.SOPInstanceUID)
def val(item,tag):return item[tag]["Value"][0]
def wado(client,study,series,sop):
    raw,h=client.raw(f"/dicom-web/studies/{study}/series/{series}/instances/{sop}",accept='multipart/related; type="application/dicom"; transfer-syntax=*')
    assert h["Content-Type"].startswith("multipart/related"),h["Content-Type"]
    msg=BytesParser(policy=default).parsebytes(("Content-Type: "+h["Content-Type"]+"\r\nMIME-Version: 1.0\r\n\r\n").encode()+raw)
    parts=list(msg.iter_parts());assert len(parts)==1
    return pydicom.dcmread(io.BytesIO(parts[0].get_payload(decode=True)))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary_dir");p.add_argument("caries_weights");p.add_argument("dental_model");p.add_argument("root")
    a=p.parse_args();root=Path(a.root);root.mkdir(parents=True,exist_ok=False)
    http,ret,recv=port(),port(),port()
    o=Orchestrator(root/"ai",{"caries_weights":str(Path(a.caries_weights).resolve()),"dental_model":str(Path(a.dental_model).resolve()),"pacs_port":ret})
    proc,c=start(a.binary_dir,root/"orthanc-runtime",http,ret,recv,secrets.token_hex(16))
    receiver=start_receiver(o.inbox,recv,"ATLAS_AI","TEST_PACS",False,source_only=True,guard=o.guard)
    try:
        system=c.get("/system");plugins=c.get("/plugins")
        assert system["Version"]=="1.12.8" and {"dicom-web","ohif"}<=set(plugins)
        synthetic(root/"scanner/ct");ct=sorted((root/"scanner/ct").glob("*.dcm"))
        x=xray(root/"scanner/radio.dcm")
        inputs={tags(pydicom.dcmread(f))[1]:[] for f in [*ct,x]}
        for f in [*ct,x]:
            d=pydicom.dcmread(f);inputs[str(d.SeriesInstanceUID)].append(str(d.SOPInstanceUID))
        send([*ct,x],ret,"TEST_PACS","TEST_SCANNER")
        source_series=c.get("/series")
        assert len(source_series)==2
        jobs=[]
        for sid in source_series:
            series=c.get("/series/"+sid)
            uid=series["MainDicomTags"]["SeriesInstanceUID"]
            assert uid in inputs
            r=c.submit(o,sid,"bitewing" if len(inputs[uid])==1 else None);jobs.append(r)
            assert r["source_count"]==len(inputs[uid])
        o.tick()
        assert all(o.get(j["job"])["state"]=="delivered" for j in jobs),o.list()
        report={"orthanc_version":system["Version"],"plugins":plugins,"clinical_use":False,"jobs":[],"dicomweb":{}}
        report["ohif"]={}
        retrieved=root/"retrieved";retrieved.mkdir()
        for job in jobs:
            r=o.get(job["job"]);expected={(r["study"],r["series"],sop) for sop in json.loads(r["uids"])}
            result_files={}
            for manifest_item in json.loads(r["outputs"]):
                f=o.jobs/r["id"]/manifest_item["path"]
                d=pydicom.dcmread(f);expected.add(tags(d));result_files[tags(d)]=d
            # QIDO-RS lists series and instances in the same study.
            q=c.get("/dicom-web/studies?"+urlencode({"StudyInstanceUID":r["study"]}))
            assert len(q)==1
            series_q=c.get(f"/dicom-web/studies/{r['study']}/series")
            found=set()
            sc_preview=None
            for s in series_q:
                series_uid=val(s,"0020000E")
                instances=c.get(f"/dicom-web/studies/{r['study']}/series/{series_uid}/instances")
                for item in instances:
                    sop=val(item,"00080018");key=(r["study"],series_uid,sop);found.add(key)
                    actual=wado(c,*key)
                    assert tags(actual)==key
                    if key in result_files:
                        original=result_files[key]
                        assert str(actual.SOPClassUID)==str(original.SOPClassUID)
                        if "PixelData" in original:
                            assert np.array_equal(actual.pixel_array,original.pixel_array)
                        if str(actual.SOPClassUID)==str(SegmentationStorage):
                            seg=hd.seg.Segmentation.from_dataset(actual)
                            assert len(seg.SegmentSequence)>0
                            source_ref_uids={str(i.ReferencedSOPInstanceUID) for ss in seg.ReferencedSeriesSequence for i in ss.ReferencedInstanceSequence}
                            assert source_ref_uids==set(json.loads(r["uids"]))
                        if str(actual.SOPClassUID)==str(ComprehensiveSRStorage):
                            assert actual.VerificationFlag=="UNVERIFIED"
                        if str(actual.SOPClassUID)==str(SecondaryCaptureImageStorage):
                            src_uid=actual.SourceImageSequence[0].ReferencedSOPInstanceUID
                            assert str(src_uid) in json.loads(r["uids"])
                            if sc_preview is None or int(actual.InstanceNumber)==6:
                                sc_preview=actual
                        actual.save_as(retrieved/(sop+".dcm"),enforce_file_format=True)
            assert found==expected,(found,expected)
            if sc_preview is not None:
                from PIL import Image
                Image.fromarray(sc_preview.pixel_array).save(retrieved/(r["id"]+"_sc.png"))
            report["jobs"].append({"route":r["route"],"state":r["state"],"source_count":len(json.loads(r["uids"])),"result_count":len(result_files),"elapsed_seconds":r["elapsed"],"study_uid":r["study"],"qido_count":len(found),"wado_verified":len(found),"output_classes":sorted({str(d.SOPClassUID) for d in result_files.values()}),"source_and_results_same_study":True})
            # Attempt duplicate submission: no new process or retransmission.
            again=c.submit(o,next(sid for sid in source_series if c.get("/series/"+sid)["MainDicomTags"]["SeriesInstanceUID"]==r["series"]),"bitewing" if len(json.loads(r["uids"]))==1 else None)
            assert again["job"]==r["id"] and again["orthanc_transfer"]["already_registered"]
        # Derived series cannot be forwarded from Orthanc to AI.
        rejected=0
        for sid in set(c.get("/series"))-set(source_series):
            try:c.series_inputs(sid)
            except ValueError:rejected+=1
        assert rejected==len(set(c.get("/series"))-set(source_series))
        report["derived_series_rejected"]=rejected
        report["orthanc_total_instances"]=len(c.get("/instances"))
        report["orthanc_studies"]=len(c.get("/studies"))
        for route in (" /ohif/".strip(),"/ohif/viewer?"+urlencode({"StudyInstanceUIDs":jobs[0]["study_uid"]})):
            html,header=c.raw(route,accept="text/html")
            assert b"<html" in html.lower() and "text/html" in header["Content-Type"]
            report["ohif"][route]={"http":"ok","html_bytes":len(html)}
        # OHIF JavaScript files served by actual plugin, not a substitute.
        import re
        assets=re.findall(r'<script[^>]+src="([^"]+)"',html.decode())
        for asset in assets:
            path=asset if asset.startswith("/") else "/ohif/"+asset.removeprefix("./")
            if path.startswith("/ohif/"):
                b,h=c.raw(path,accept="*/*")
                assert len(b)>0
        report["ohif"]["script_assets_checked"]=len(assets)
        report["ohif"]["browser_rendered"]=False
        (root/"report.json").write_text(json.dumps(report,indent=2))
        print(json.dumps(report,indent=2),flush=True)
    finally:
        receiver.shutdown();proc.terminate();proc.wait(timeout=10)
if __name__=="__main__":main()
