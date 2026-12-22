"""Optional headless browser test of official OHIF, against the demo's Orthanc database."""
import argparse,json,secrets,socket
from pathlib import Path
from playwright.sync_api import sync_playwright
from orthanc_local import start
def port():
    with socket.socket() as s:s.bind(("127.0.0.1",0));return s.getsockname()[1]
def main():
    p=argparse.ArgumentParser();p.add_argument("binary_dir");p.add_argument("demo_root");p.add_argument("--chromium",required=True)
    a=p.parse_args();r=Path(a.demo_root);report=json.loads((r/"report.json").read_text())
    pw=secrets.token_hex(16)
    proc,c=start(a.binary_dir,r/"orthanc-runtime",port(),port(),port(),pw)
    try:
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(executable_path=a.chromium,args=["--no-sandbox","--disable-dev-shm-usage","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
            ctx=browser.new_context(http_credentials={"username":"atlas-test","password":pw},viewport={"width":1440,"height":900},device_scale_factor=1)
            page=ctx.new_page()
            logs=[];responses=[]
            page.on("console",lambda m:logs.append({"type":m.type,"message":m.text[:300]}))
            page.on("pageerror",lambda e:logs.append({"type":"pageerror","message":str(e)[:300]}))
            page.on("response",lambda res:responses.append({"url":res.url,"status":res.status}) if "dicom-web" in res.url else None)
            for job in report["jobs"]:
                label="ct" if job["route"].startswith("CT") else "2d"
                page.goto(c.base+"/ohif/viewer?StudyInstanceUIDs="+job["study_uid"],wait_until="domcontentloaded",timeout=60000)
                page.wait_for_timeout(7000)
                for label_to_close in ("Skip all","Confirm and Hide"):
                    try:page.get_by_text(label_to_close,exact=True).click(timeout=1500)
                    except Exception:pass
                state={"url":page.url,"title":page.title(),"text":page.locator("body").inner_text()[:5000],"canvas_count":page.locator("canvas").count(),"successful_dicomweb_responses":sum(200<=r["status"]<300 for r in responses)}
                assert state["canvas_count"]>0 and state["successful_dicomweb_responses"]>0
                page.screenshot(path=str(r/("ohif_"+label+".png")))
                sc_name="AtlasMedAI - RESEARCH ONLY" if label=="ct" else "AtlasMedAI 2D Research SC"
                page.get_by_text(sc_name,exact=True).first.dblclick(timeout=8000);page.wait_for_timeout(2000)
                assert page.locator("canvas").count()>0
                page.screenshot(path=str(r/("ohif_"+label+"_sc.png")))
                if label=="ct":
                    page.get_by_text("AtlasMedAI Research SEG",exact=True).first.dblclick(timeout=8000)
                    page.get_by_text("Yes",exact=True).click(timeout=8000);page.wait_for_timeout(4000)
                    page.mouse.move(900,430);page.mouse.wheel(0,600);page.wait_for_timeout(1200)
                    page.screenshot(path=str(r/"ohif_seg_loaded.png"))
                page.get_by_text("AtlasMedAI Research SR",exact=True).first.dblclick(timeout=8000)
                page.wait_for_timeout(2000)
                assert "NOT A DIAGNOSIS" in page.locator("body").inner_text()
                page.screenshot(path=str(r/("ohif_"+label+"_sr.png")))
                (r/("ohif_"+label+".json")).write_text(json.dumps(state,indent=2))
                print(label,json.dumps(state,indent=2),flush=True)
            (r/"ohif_browser_log.json").write_text(json.dumps({"console":logs[-100:],"dicomweb_responses":responses},indent=2))
            browser.close()
    finally:proc.terminate();proc.wait(timeout=10)
if __name__=="__main__":main()
