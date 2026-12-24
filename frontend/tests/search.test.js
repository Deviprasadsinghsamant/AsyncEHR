import assert from 'node:assert/strict';
import {matchingRules} from '../src/clinical/rules.js';
import {period,shift} from '../src/analytics/dates.js';
assert.deepEqual(period('2028-03-02','Last month'),{start:'2028-02-01',end:'2028-02-29'});
assert.deepEqual(period('2027-01-01','Last 7 days'),{start:'2026-12-26',end:'2027-01-01'});
assert.deepEqual(period('2027-01-01','Yesterday'),{start:'2026-12-31',end:'2026-12-31'});
assert.equal(shift('2026-12-31',1),'2027-01-01');
import {requestFor,restore,remember,matches,readHistory,saveHistory} from '../src/analytics/reports.js';
const todayKpi='2027-01-01';
assert.equal(requestFor(todayKpi,restore(todayKpi)),null);
assert.equal(requestFor(todayKpi,{kind:"overview",preset:"Custom range",start:"2026-01-01",end:todayKpi}),null);
assert.equal(requestFor(todayKpi,{kind:"overview",preset:"Custom date",start:"2026-01-01",end:todayKpi}).end,"2026-01-01");
assert.equal(requestFor(todayKpi,{kind:'flow',preset:''}),null);
const oneReport=requestFor(todayKpi,{kind:'flow',preset:'Yesterday'});
const historyKpi=remember([],oneReport,'Yesterday');
assert.equal(matches(oneReport,requestFor(todayKpi,restore(todayKpi,historyKpi[0]))),true);
assert.equal(restore('2027-01-02',historyKpi[0]).preset,'Custom date');
assert.equal(matches(oneReport,{...oneReport,kind:'finance'}),false);
assert.equal(remember(historyKpi,oneReport,'Yesterday').length,1);
const mockCache=new Map();
globalThis.sessionStorage={getItem:k=>mockCache.get(k),setItem:(k,v)=>mockCache.set(k,v),removeItem:k=>mockCache.delete(k)};
saveHistory('staffSession',historyKpi);
assert.deepEqual(readHistory('staffSession'),historyKpi);
assert.deepEqual(readHistory('otherSession'),[]);
const catalog={medicines:[{id:'a',active:true}],protocols:[{active:true,medicine:'a',phrase:'Synthetic case'}]};
assert.equal(matchingRules('Synthetic CASE.',catalog).length,1);
assert.equal(matchingRules('No synthetic case',catalog).length,0);
catalog.medicines[0].active=false;
assert.equal(matchingRules('Synthetic case',catalog).length,0);
import {performance} from 'node:perf_hooks';
import {medicineIndex,searchMedicines} from '../src/clinical/search.js';
let network=0;
globalThis.fetch=()=>{network++;throw Error('Unexpected request');};
const items=Array.from({length:10000},(_,id)=>({
  id,name:'Sample '+id,ingredient:'Example '+id,alias:'variant-'+id,
  form:'Demo',strength:id+' units',route:'fictional',active:id!==9998
}));
const start=performance.now(),index=medicineIndex(items),build=performance.now()-start;
assert.equal(searchMedicines(index,'Sample 9999')[0].id,9999);
assert.equal(searchMedicines(index,'variant-9998').length,0);
assert.equal(searchMedicines(index,'VARIANT-9997 demo')[0].id,9997);
assert.equal(searchMedicines(index,'Sample').length,15);
const timings=[];
for(let i=0;i<1000;i++){
  const t=performance.now();
  searchMedicines(index,['s','Sample 99','variant-9999','no matches'][i%4]);
  timings.push(performance.now()-t);
}
assert.equal(network,0);
console.log('10k variants, 1000 lookups, fetch calls',network,'build ms',build.toFixed(2),
            'p95 lookup ms',timings.sort((a,b)=>a-b)[949].toFixed(2));

import {optionsFor} from '../src/clinical/suggestions.js';
const visit=(draft,other={})=>optionsFor({draft,today:'2026-08-12',dob:'1990-06-02',...other});
const painful={complaint:'Pain in the lower right molar',exam:'No swelling'};
const suggestions=visit(painful)
assert.equal(suggestions.medicines.length,2);
assert.equal(suggestions.tests.length,3);
assert.equal(suggestions.tests.filter(t=>t.kind==='Imaging').length,1);
assert.equal(visit({complaint:'No toothache'}).medicines.length,0);
assert.equal(visit({complaint:'Please suggest meds and tests'}).medicines.length,0);
assert.equal(visit(painful,{dob:'2008-08-13'}).medicines.length,0);
assert.equal(visit(painful,{dob:'2008-08-12'}).medicines.length,2);
assert.equal(visit({...painful,allergies:'Ibuprofen'}).medicines.length,1);
assert.equal(visit({...painful,current:'Warfarin',plan:'Extraction'}).medicines.length,0);
assert.equal(visit({current:'Warfarin',plan:'Extraction'}).tests[0].name,'INR');
assert.equal(visit({current:'Warfarin',plan:'No extraction'}).tests.length,0);
assert.equal(visit({assessment:'Caries'}).tests[0].kind,'Imaging');
assert.equal(visit({},{context:'post'}).medicines.length,2);
assert.equal(visit({},{context:'ulcer'}).medicines.length,1);
const fromNote=visit(painful,{note:{medicines:['ibuprofen'],tests:['Test A'],imaging:['test a']}});
assert.equal(fromNote.medicines.length,2);
assert.equal(fromNote.tests.length,4);
assert.equal(network,0);

assert.equal(visit(painful,{note:{transcript:"Allergic to ibuprofen"}}).medicines.length,1)
assert.equal(visit(painful,{note:{fields:{current:"warfarin"}}}).medicines.length,0)

const review=visit(painful,{groq:{medicines:[{name:'Example',reason:'History'}],laboratory:[{name:'Lab'}],imaging:[{name:'Scan'}]}})
assert.deepEqual(review.medicines.map(m=>m.name),['Example'])
assert.equal(review.medicines[0].source,'Groq')
assert.deepEqual(review.tests.map(t=>t.kind),['Laboratory','Imaging'])
assert.equal(network,0)

import {applyTemplate, total, scheduleDates} from '../src/treatment/plan.js';
const example={id:'test',revision:2,notes:'Example',sessions:[{gap:0},{gap:7}],tests:['Lab','Scan'],rx:[{medicine:{id:'m'}}],lines:[{price:10000,qty:1,discount:0,included:true},{price:300,qty:2,discount:100,included:false}]}
const activeCatalog={medicines:[{id:'m',name:'Synthetic',active:true}],procedures:[]}
const before={plan:'Typed notes',tests:['Lab'],rx:[],teeth:[]}
const after=applyTemplate(before,example,'2026-12-28',activeCatalog)
assert.equal(after.treatment.sessions[1].target,'2027-01-04')
assert.deepEqual(after.tests,['Lab','Scan'])
assert.equal(after.rx.length,1)
assert.equal(total(after.treatment.lines),10000)
after.treatment.lines[1].included=true
assert.equal(total(after.treatment.lines),10500)
assert.equal(total(example.lines),10000)
assert.deepEqual(applyTemplate(after,null,'',activeCatalog),{...before,treatment:null})
assert.throws(()=>applyTemplate(before,example,'2026-12-28',{medicines:[],procedures:[]}))

import {sectionAtViewport,visitSections} from '../src/clinical/visitSections.js';
const sections=visitSections(true);
assert.deepEqual(sections.map(s=>s.id),["notes","assessment","treatment","teeth","prescription","investigations"]);
assert.deepEqual(visitSections(false).map(s=>s.id),["notes","assessment","teeth","investigations"]);
assert.equal(sectionAtViewport(sections,id=>sections.findIndex(s=>s.id===id)*300-830,90),"teeth");
assert.equal(sectionAtViewport(sections,()=>300,90),"notes");
assert.equal(sectionAtViewport(sections,()=>300,90,"investigations"),"investigations");
import {deskPages,recordsPages,deskRoute,workspaceRoute,destination} from "../src/shared/navigation.js";
import {waited} from "../src/desk/queueTime.js";
for(const name of Object.keys(deskPages)){
 const url=new URL(destination(name),"https://example.com");
 assert.equal(url.pathname,"/desk");
 assert.equal(deskRoute(url.hash),name);
}
for(const name of Object.keys(recordsPages)){
 const url=new URL(destination(name),"https://example.com");
 assert.equal(url.pathname,"/care");
 assert.equal(workspaceRoute(true,url.hash),name);
 assert.equal(workspaceRoute(false,url.hash),["Inbox","Catalogue"].includes(name)?undefined:name);
}
assert.equal(waited('2026-12-21T23:30:00+05:30','2026-12-22T00:41:00+05:30'),'1h 11m');
assert.equal(waited('2026-12-21T23:30:00+05:30','2026-12-21T23:33:00+05:30'),'3 min');
