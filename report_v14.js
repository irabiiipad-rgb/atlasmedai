// V1.5: local research review workflow; nothing authored by AI is a clinical finding.
const REGION_ROWS=D.report.instance_regions||[], nums=[18,17,16,15,14,13,12,11,21,22,23,24,25,26,27,28,48,47,46,45,44,43,42,41,31,32,33,34,35,36,37,38];
const categories=[['caries','Caries'],['periapical','Périapical'],['periodontal','Parodonte'],['resorption','Résorption'],['fracture','Fracture'],['restoration','Restauration / endodontie']];
const manualValues=[['not_assessed','Non évalué'],['manual_observation','Observation manuelle à documenter'],['not_observed_by_reviewer','Non observé lors de la revue']];
const instanceMap=D.instance_labels?decode(D.instance_labels,Uint16Array):null;
const toothRecords=Object.fromEntries(nums.map(n=>[n,{fdi:n,regions:REGION_ROWS.filter(r=>r.fdi===n),pathology_status:'not_evaluated',manual:{status:'not_reviewed',note:'',priority:'unset',categories:Object.fromEntries(categories.map(([k])=>[k,'not_assessed']))}}]));
let selectedTooth=nums.find(n=>toothRecords[n].regions.length)||11, selectedRegion=0;
let measurements=[], pointMode=0, points=[], tasks=[], approval=null, revision=0, sequence=0;
const textOf=(tag,text,cls)=>{const a=document.createElement(tag);a.textContent=text;if(cls)a.className=cls;return a};
const safeId=()=> 'item-'+(++sequence);
function physical(p){const g=D.report.geometry,xyz=p.slice().reverse().map((x,i)=>x*g.spacing_mm[i]);return g.origin.map((o,i)=>o+xyz.reduce((a,v,j)=>a+g.direction[i*3+j]*v,0))}
function calcMeasure(p){const q=p.map(physical);const sub=(a,b)=>a.map((x,i)=>x-b[i]), norm=a=>Math.hypot(...a);
 if(q.length===2)return {value:norm(sub(q[1],q[0])),unit:'mm',type:'distance_3d'};
 const a=sub(q[0],q[1]),b=sub(q[2],q[1]),n=norm(a)*norm(b);if(n===0)return null;
 return {value:Math.acos(Math.max(-1,Math.min(1,a.reduce((s,x,i)=>s+x*b[i],0)/n)))*180/Math.PI,unit:'deg',type:'angle_3d'};
}
function invalidate(){revision++;approval=null;$('ack').checked=false;refreshPlanState()}
function refreshPlanState(){
 const valid=tasks.length>0&&tasks.every(t=>t.text.trim()&&['accepted','rejected'].includes(t.status))&&tasks.some(t=>t.status==='accepted')&&$('reviewer').value.trim()&&$('ack').checked;
 $('approvePlan').disabled=!valid||!!approval;
 $('planState').textContent=approval?'Revue de recherche attestée localement (pas de signature clinique).':'Brouillon non validé. Toute modification annule l’attestation.';
}
function beginMeasure(n){pointMode=n;points=[];$('measureStatus').textContent='Cliquer '+n+' points dans les coupes.';draw()}
function handleMeasureClick(p){
 if(!pointMode)return;points.push(p.slice());$('measureStatus').textContent=points.length+' / '+pointMode+' points';
 if(points.length===pointMode){const m=calcMeasure(points);if(m){measurements.push({...m,id:safeId(),points_zyx:points.map(x=>x.slice()),points_lps_mm:points.map(physical),linked_fdi:null,provenance:'manual_voxel_selection_research'});invalidate();renderMeasures();$('measureStatus').textContent=m.value.toFixed(2)+' '+(m.unit==='deg'?'°':m.unit)+' · mesure ajoutée';}else $('measureStatus').textContent='Angle indéfini : points confondus.';pointMode=0;points=[];}
}
function renderMeasurePoints(ctx,axis){
 const paths=[points,...measurements.map(m=>m.points_zyx)];
 for(const path of paths){if(path.length<2||!path.every(p=>p[axis]===pos[axis]))continue;ctx.strokeStyle='#ff784b';ctx.lineWidth=1.2;ctx.beginPath();for(const [i,p] of path.entries()){const u=axis===2?p[1]:p[2],v=axis===0?p[1]:Z-1-p[0];if(i===0)ctx.moveTo(u+.5,v+.5);else ctx.lineTo(u+.5,v+.5)}ctx.stroke()}
 const show=points.concat(...measurements.map(m=>m.points_zyx));ctx.fillStyle='#fff';ctx.strokeStyle='#ff784b';ctx.lineWidth=1;
 for(const p of show){if(p[axis]!==pos[axis])continue;const u=axis===2?p[1]:p[2],v=axis===0?p[1]:Z-1-p[0];ctx.beginPath();ctx.arc(u+.5,v+.5,2.1,0,Math.PI*2);ctx.fill();ctx.stroke();}
}
function renderMeasures(){
 $('measureList').replaceChildren();for(const m of measurements){const line=document.createElement('div');line.className='recordline';line.append(textOf('span',(m.type==='distance_3d'?'Distance':'Angle')+' · '+m.value.toFixed(2)+' '+(m.unit==='deg'?'°':m.unit)+' · '+(m.linked_fdi?'FDI '+m.linked_fdi:'non rattachée')));
 const jump=textOf('button','Voir point 1');jump.onclick=()=>{pos=m.points_zyx[0].slice();draw()};const bind=textOf('button','Associer à FDI '+selectedTooth);bind.onclick=()=>{m.linked_fdi=selectedTooth;invalidate();renderMeasures()};const x=textOf('button','Supprimer');x.onclick=()=>{measurements=measurements.filter(z=>z.id!==m.id);invalidate();renderMeasures();draw()};line.append(jump,bind,x);$('measureList').append(line)}
}
function renderTeeth(){
 $('odontogramV14').replaceChildren();for(const n of nums){const t=toothRecords[n],b=textOf('button',String(n),'toothbutton '+(t.regions.length>1?'ambiguous':t.regions.length?'predicted':'unknown')+(n===selectedTooth?' selected':''));b.dataset.fdi=n;b.title=t.regions.length?t.regions.length+' région(s) candidate(s)':'Non prédit / non évalué';b.onclick=()=>{focusTooth(n)};$('odontogramV14').append(b)}
}
function renderTooth(){
 const t=toothRecords[selectedTooth];$('toothTitle').textContent='FDI '+selectedTooth;
 $('toothEvidence').replaceChildren(textOf('p',t.regions.length>1?'Ambiguïté : plusieurs régions candidates':t.regions.length?'Région candidate ToothSeg, non vérifiée':'Non prédite dans ce ROI — absence non déduite','bad'));
 for(const r of t.regions){const g=r.geometry_metrics;if(!g)continue;const div=document.createElement('div');div.className='evidence';div.append(textOf('b','Région '+r.region),textOf('p','Volume du masque : '+g.volume_mm3.toFixed(2)+' mm³ ; boîte image X/Y/Z : '+g.bbox_xyz_mm.map(v=>v.toFixed(2)).join(' × ')+' mm'+(g.touches_roi_boundary?' · touche le bord du ROI':'')));const jump=textOf('button','Localiser la région');jump.onclick=()=>{focusRegion(r)};div.append(jump);$('toothEvidence').append(div)}
 $('manualCategories').replaceChildren();for(const [key,label] of categories){const l=textOf('label',label,'formlabel'),sel=document.createElement('select');sel.id='category-'+key;for(const [v,txt] of manualValues){const o=textOf('option',txt);o.value=v;sel.append(o)}sel.value=t.manual.categories[key];sel.onchange=saveTooth;l.append(sel);$('manualCategories').append(l)}
 $('reviewStatus').value=t.manual.status;$('toothNote').value=t.manual.note;$('toothPriority').value=t.manual.priority;renderSummary()
}
function saveTooth(){const t=toothRecords[selectedTooth];const n={status:$('reviewStatus').value,note:$('toothNote').value,priority:$('toothPriority').value,categories:Object.fromEntries(categories.map(([k])=>[k,$('category-'+k).value]))};if(JSON.stringify(t.manual)!==JSON.stringify(n)){t.manual=n;invalidate();renderSummary();publishProgress();renderQuick()}}
function renderSummary(){const a=Object.values(toothRecords);$('reviewSummary').textContent=a.filter(t=>t.regions.length).length+' positions candidates · '+a.filter(t=>t.regions.length>1).length+' ambiguës · '+a.filter(t=>t.manual.status!=='not_reviewed').length+' revues manuellement. Pathologies 3D non évaluées.'}
function addTask(n){tasks.push({id:safeId(),fdi:n,text:'Revoir les observations documentées et la région FDI '+n+' avec le praticien.',priority:toothRecords[n].manual.priority,kind:'review_task',status:'pending'});invalidate();renderPlan()}
function renderPlan(){
 $('planItems').replaceChildren();for(const item of tasks){const box=document.createElement('div');box.className='task';box.append(textOf('b','FDI '+item.fdi+' · '+(item.priority==='priority'?'priorité manuelle':'revue')));
 const kind=document.createElement('select');kind.setAttribute('aria-label','Type de tâche '+item.fdi);for(const [v,t] of [['review_task','Revue clinique à organiser'],['manual_treatment_option','Acte envisagé (saisie manuelle)'],['followup_task','Suivi à organiser']]){const o=textOf('option',t);o.value=v;kind.append(o)}kind.value=item.kind;kind.onchange=()=>{item.kind=kind.value;item.status='pending';sel.value='pending';if(item.kind==='manual_treatment_option'){item.text='';area.value=''}invalidate()};
 const area=document.createElement('textarea');area.maxLength=1200;area.value=item.text;area.setAttribute('aria-label','Tâche '+item.fdi);area.oninput=()=>{item.text=area.value;item.status='pending';sel.value='pending';invalidate()};
 const sel=document.createElement('select');sel.setAttribute('aria-label','Décision de revue '+item.fdi);for(const [v,t] of [['pending','À revoir'],['accepted','Retenue pour revue'],['rejected','Écartée']]){const op=textOf('option',t);op.value=v;sel.append(op)}sel.value=item.status;sel.onchange=()=>{item.status=sel.value;invalidate()};
 const del=textOf('button','Retirer');del.onclick=()=>{tasks=tasks.filter(t=>t.id!==item.id);invalidate();renderPlan()};box.append(kind,area,sel,del);$('planItems').append(box)}refreshPlanState()
}
function reportSnapshot(){
 saveTooth();return {schema:'atlasmedai-research-report-v1.5',clinical_use:false,case:D.report.case,source_sha256:D.report.source_sha256||null,geometry:D.report.geometry,scope:D.report.scope,pathology_3d:D.report.pathology_3d,automated_anatomical_summary:technicalSummary(),teeth:Object.values(toothRecords),measurements,notes:$('globalNote').value,treatment_plan:{state:approval?'research_review_attested':'draft_unverified',tasks,attestation:approval,clinical_validation:false},warning:'Research only. No diagnosis or treatment recommendation. Synthetic markers excluded. Not a signed clinical report.'}
}
function downloadReport(){const r=reportSnapshot();const u=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=u;a.download='AtlasMedAI-Dental-Rapport-Recherche-V1.5.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}
function printReport(){const r=reportSnapshot(),p=$('printSnapshot');p.replaceChildren(textOf('h1','AtlasMedAI Dental — Rapport de recherche'),textOf('p',r.warning),textOf('p',r.case+' · '+r.scope),textOf('h2','Rapport dent par dent'));const table=document.createElement('table');const head=document.createElement('tr');for(const h of ['FDI','Régions IA candidates','Statut manuel','Observation','Rubriques manuelles','Priorité'])head.append(textOf('th',h));table.append(head);for(const t of r.teeth){const row=document.createElement('tr');for(const v of [t.fdi,t.regions.length,t.manual.status,t.manual.note,Object.entries(t.manual.categories).filter(([k,v])=>v!=='not_assessed').map(([k,v])=>k+': '+v).join('; '),t.manual.priority])row.append(textOf('td',String(v)));table.append(row)}p.append(table,textOf('h2','Mesures'),...r.measurements.map(m=>textOf('p',m.type+' : '+m.value.toFixed(2)+' '+m.unit+' · FDI '+(m.linked_fdi||'non rattachée'))),textOf('h2','Notes'),textOf('p',r.notes),textOf('h2','Tâches de revue — '+r.treatment_plan.state),...r.treatment_plan.tasks.map(t=>textOf('p','FDI '+t.fdi+' · '+t.kind+' · '+t.text+' · '+t.status)),textOf('p',r.treatment_plan.attestation?'Attestation locale : '+r.treatment_plan.attestation.reviewer+' · '+r.treatment_plan.attestation.timestamp:'Non validé'));window.print()}
$('measureDistance').onclick=()=>beginMeasure(2);$('measureAngle').onclick=()=>beginMeasure(3);$('measureCancel').onclick=()=>{pointMode=0;points=[];$('measureStatus').textContent='Sélection annulée.';draw()};
for(const id of ['reviewStatus','toothNote','toothPriority'])$(id).oninput=saveTooth;
$('saveTooth').onclick=saveTooth;$('globalNote').oninput=invalidate;$('reviewer').oninput=invalidate;
$('ack').onchange=()=>{if(!$('ack').checked&&approval)invalidate();else refreshPlanState()};
$('addReviewTask').onclick=()=>{saveTooth();addTask(selectedTooth)};$('buildReviewTasks').onclick=()=>{saveTooth();for(const t of Object.values(toothRecords))if(t.manual.priority==='priority'&&!tasks.some(q=>q.fdi===t.fdi))addTask(t.fdi)};
$('approvePlan').onclick=()=>{saveTooth();refreshPlanState();if($('approvePlan').disabled)return;approval={reviewer:$('reviewer').value.trim(),timestamp:new Date().toISOString(),revision,kind:'local_research_attestation_not_signature'};refreshPlanState()};
$('downloadV14').onclick=downloadReport;$('download').onclick=downloadReport;$('printReport').onclick=printReport;
// Automatic anatomy-only review queue. Ambiguity and mask boundary are technical, never clinical priority.
const byCandidate=nums.filter(n=>toothRecords[n].regions.length);
function technicalSummary(){return {candidate_fdi_count:byCandidate.length,region_count:REGION_ROWS.length,ambiguous_fdi:byCandidate.filter(n=>toothRecords[n].regions.length>1),unevaluated_fdi:nums.filter(n=>!toothRecords[n].regions.length),boundary_regions:REGION_ROWS.filter(r=>r.geometry_metrics?.touches_roi_boundary).map(r=>r.region),pathology_status:'not_evaluated',provenance:'precomputed research anatomy; no pathology conclusion'}}
const queue=byCandidate.slice().sort((a,b)=>{const score=n=>(toothRecords[n].regions.length>1?2:0)+(toothRecords[n].regions.some(r=>r.geometry_metrics?.touches_roi_boundary)?1:0);return score(b)-score(a)});
function tell(type,props={}){if(window.parent!==window)window.parent.postMessage({type,...props},'*')}
function publishProgress(){tell('workspaceProgress',{done:byCandidate.filter(n=>toothRecords[n].manual.status!=='not_reviewed').length,total:byCandidate.length})}
function renderQuick(){const t=toothRecords[selectedTooth],r=t.regions.find(r=>r.region===selectedRegion)||t.regions[0],g=r?.geometry_metrics;$('quickTitle').textContent='Dent FDI '+selectedTooth;$('quickBadge').textContent=t.regions.length>1?'Numérotation ambiguë':t.regions.length?'Candidat anatomique':'Non prédite / non évaluée';$('quickText').textContent=t.regions.length+' région(s) candidate(s) · '+(t.manual.status==='not_reviewed'?'revue à effectuer':'revue manuelle renseignée');$('quickVolume').textContent=g?g.volume_mm3.toFixed(1)+' mm³':'—';$('quickBox').textContent=g?g.bbox_xyz_mm.map(v=>v.toFixed(1)).join(' × '):'—';$('quickRegions').replaceChildren();for(const rr of t.regions){const b=textOf('button','Région '+rr.region,rr.region===selectedRegion?'active':'');b.onclick=()=>focusRegion(rr);$('quickRegions').append(b)}}
function focusRegion(r){if(!r?.geometry_metrics)return;selectedRegion=r.region;chosen=r.class;pos=r.geometry_metrics.target_zyx.slice();renderQuick();draw();tell('workspaceFocus',{fdi:selectedTooth,region:r.region})}
function focusTooth(n){if(!nums.includes(Number(n)))return;saveTooth();selectedTooth=Number(n);selectedRegion=0;chosen=0;renderTeeth();renderTooth();renderMeasures();const t=toothRecords[selectedTooth];if(t.regions.length)focusRegion(t.regions[0]);else{renderQuick();draw()}}
function nextCandidate(){saveTooth();const index=queue.indexOf(selectedTooth),ordered=queue.slice(index+1).concat(queue.slice(0,index+1)),next=ordered.find(n=>toothRecords[n].manual.status==='not_reviewed');if(next!==undefined)focusTooth(next);else $('quickText').textContent='Tous les candidats ont un statut de revue renseigné. Aucune validation clinique automatique.'}
function setWorkspace(mode){$('mprMain').className=['overview','mpr','report','plan'].includes(mode)?mode:'overview';requestAnimationFrame(draw)}
function globalView(){chosen=0;selectedRegion=0;pos=[Math.floor(Z/2),Math.floor(Y/2),Math.floor(X/2)];draw()}
$('quickReport').onclick=()=>{tell('workspaceRequestMode',{mode:'report'});setWorkspace('report')};$('quickNext').onclick=nextCandidate;$('quickGlobal').onclick=()=>{globalView();tell('workspaceRequestGlobal')};$('saveNextTooth').onclick=nextCandidate;
const auto=technicalSummary();$('autoSummary').textContent='Synthèse anatomique automatique : '+auto.candidate_fdi_count+' positions candidates, '+auto.region_count+' régions, '+auto.ambiguous_fdi.length+' ambiguïtés FDI, '+auto.boundary_regions.length+' régions touchant le bord du ROI. Pathologies 3D non évaluées. Rapport préparé à partir des masques de recherche.';
$('autoQueueInfo').textContent='Liste préremplie au démarrage : contrôle des doublons FDI et des masques au bord du ROI. Ce sont des vérifications de qualité, pas des priorités de traitement.';
function prepareTechQueue(){const previous=tasks.length;for(const n of queue){const t=toothRecords[n];const reasons=[];if(t.regions.length>1)reasons.push('numérotation ambiguë');if(t.regions.some(r=>r.geometry_metrics?.touches_roi_boundary))reasons.push('masque au bord du ROI');if(reasons.length&&!tasks.some(q=>q.fdi===n&&q.provenance==='automatic_technical_check'))tasks.push({id:safeId(),fdi:n,kind:'review_task',text:'Contrôle technique FDI '+n+' : '+reasons.join(' ; ')+'.',priority:'unset',status:'pending',provenance:'automatic_technical_check'})}if(tasks.length!==previous)invalidate();renderPlan()}
$('prepareTechQueue').onclick=()=>{saveTooth();prepareTechQueue()};
window.addEventListener('message',e=>{if(e.source!==window.parent||!e.data)return;const d=e.data;if(d.type==='workspaceMode')setWorkspace(d.mode);if(d.type==='workspaceTooth')focusTooth(d.fdi);if(d.type==='workspaceNext')nextCandidate();if(d.type==='workspaceGlobal')globalView();if(d.type==='workspaceExport')downloadReport()});
if(queue.length){selectedTooth=queue[0];const initial=toothRecords[selectedTooth].regions[0];if(initial?.geometry_metrics){pos=initial.geometry_metrics.target_zyx.slice();}}
renderTeeth();renderTooth();renderMeasures();prepareTechQueue();renderQuick();publishProgress();tell('workspaceReady');

if(window.parent!==window){new ResizeObserver(()=>window.parent.postMessage({type:'researchMprHeight',height:document.querySelector('main').getBoundingClientRect().height},'*')).observe(document.querySelector('main'))}
