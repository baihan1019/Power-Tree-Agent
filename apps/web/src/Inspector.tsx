import {lazy,Suspense,useState} from "react";
import {Dialog} from "radix-ui";
import type {components} from "./generated/api";
import sample from "../../../examples/tb2.json";
import "./inspector.css";

const Bom=lazy(()=>import("./Bom"));
type S=components["schemas"];
type Payload=S["CalculationResult"];
type Result={design:S["DesignInput"]} & Payload & Required<Pick<Payload,"choices"|"steps"|"issues"|"corners">>;
const names:Record<string,string>={Rtop:"反馈上臂",Rbottom:"反馈下臂",L:"电感",Cin:"输入电容",Cout:"输出电容",Cff:"前馈估算",Cboot:"自举电容"};
const metrics:Record<string,string>={fbError:"最坏误差",vLow:"下界",vNom:"标称",vHigh:"上界",iPeak:"峰值电流",iValley:"谷值电流",ccmRipple:"电感纹波",idealInput:"理想输入下界",inputRipple:"输入纹波",outputRipple:"输出纹波",duty:"占空比",iRms:"电感 RMS",capRms:"输出电容 RMS"};
export function show(q?:S["Q"]|null){
 if(!q)return "—";
 const n=Number(q.value);
 const scales:Record<string,[number,string]>={H:[1e6,"µH"],F:n<1e-9?[1e12,"pF"]:[1e6,"µF"],Ohm:n>=1000?[.001,"kΩ"]:[1,"Ω"],"1":[100,"%"],s:[1e9,"ns"],Hz:[.001,"kHz"]};
 const [k,u]=scales[q.unit]??[1,q.unit];
 return Number((n*k).toPrecision(5))+" "+u;
}
async function runPreview(v:string[],demo:boolean){
 const d=structuredClone(sample) as unknown as S["DesignInput"];
 if(!demo){
 const r=d.requirements,l=r.loads[0],src=r.source;
 [src.voltage.min.value,src.voltage.nominal.value,src.voltage.max.value,l.voltage.value,l.continuous.value]=v;
 for(const n of d.tree.nodes)if(n.kind==="RAIL")n.target=n.id==="n_raw"?src.voltage.nominal:l.voltage;
 l.light=l.step=src.continuousLimit=r.currentReserve=null;
 r.traces[0].note="本地草稿预览，附带界面所列筛选条件";
 d.evidence[0].locator="local:preview";

 const hash=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(JSON.stringify(r)));
 d.evidence[0].hash=Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,"0")).join("");
 const firstSeen="pt-first-seen-"+d.evidence[0].hash;
 d.evidence[0].capturedAt=localStorage.getItem(firstSeen)??new Date().toISOString();
 localStorage.setItem(firstSeen,d.evidence[0].capturedAt);
 }
 const token=(await (await fetch("/api/v1/session")).json()).token;
 const res=await fetch("/api/v1/buck/preview",{method:"POST",headers:{"content-type":"application/json","x-pt-token":token,"idempotency-key":crypto.randomUUID()},body:JSON.stringify(d)});
 if(!res.ok) throw Error((await res.json()).message);
 const result:Payload=await res.json();
 return {...result,design:d,choices:result.choices??[],steps:result.steps??[],issues:result.issues??[],corners:result.corners??[]};
}

export function Inspector({values,demo,disabled}:{values:string[];demo:boolean;disabled:boolean}){
 const [data,setData]=useState<Result>(),[busy,setBusy]=useState(false),[error,setError]=useState(""),[detail,open]=useState<string>(),[corner,pick]=useState("");
 const part=data?.choices.find(p=>p.role===detail);
 const problem=data?.issues.find(i=>i.id===detail);
 const cid=corner||problem?.cornerId||data?.steps.find(s=>part?.stepIds.includes(s.id))?.cornerId;
 const current=data?.corners.find(c=>c.id===cid);
 async function execute(){
 setBusy(true);setError("");setData(undefined);
 try{setData(await runPreview(values,demo))}catch(e){setError(String(e))}finally{setBusy(false)}
 }
 return <div className="inspector">
 <b>TPS54202DDCR · Buck</b>
 <p>±3% · 50 mVpp · 0–50 °C · 输入纹波 0.4 V<br/>{demo?"TB2 · 0.1 ↔ 0.8 A · 余量 20%":"预览假设 · 零载探测，未指定阶跃与源限流"}</p>
 <button className="primary" disabled={disabled||busy} onClick={execute}>{busy?"正在计算…":"运行 Buck 初筛"}</button>
 {error&&<p role="alert">{error}</p>}
 {data&&<>
 {data.choices.length>0&&<Suspense fallback={<p>载入物料表…</p>}><Bom design={data.design} show={show}/></Suspense>}
 <div className="summary" data-fail={data.verdict==="FAIL"}>{data.verdict==="FAIL"?"初筛未通过":"证据待补"} · {data.corners.length} 个角点</div>
 {data.choices.length>0&&<><table><thead><tr><th>参数</th><th>理论值</th><th>候选值</th></tr></thead><tbody>
 {data.choices.map(p=><tr key={p.role}><td><button onClick={()=>{pick("");open(p.role)}}>{names[p.role]}</button></td><td>{show(p.theoretical)}</td><td>{show(p.nominal)}</td></tr>)}</tbody></table>
 <p>候选为标称值，点击参数查看依据。<br/>最坏反馈误差 <strong>{show(data.steps.find(s=>s.metric==="fbError")?.result)}</strong></p></>}
 {data.issues.slice().sort((a,b)=>Number(b.verdict==="FAIL")-Number(a.verdict==="FAIL")).map(i=><button className="finding" key={i.id} data-fail={i.verdict==="FAIL"} onClick={()=>{pick("");open(i.id)}}>{i.code==="FB_TOLERANCE"?"反馈误差超限":i.message} ›</button>)}
 <Dialog.Root open={!!detail} onOpenChange={v=>{if(!v)open(undefined)}}><Dialog.Portal><Dialog.Overlay className="overlay"/><Dialog.Content className="evidence">
 <Dialog.Close style={{float:"right"}}>关闭</Dialog.Close>
 <Dialog.Title>{part?names[part.role]:problem?.code}</Dialog.Title>
 <Dialog.Description>{problem?problem.message+"。"+problem.remedy:"候选 "+show(part?.nominal)+" · 有效值 "+show(part?.effective)}</Dialog.Description>
 {problem?.actual&&<p>{show(problem.actual)} / 边界 {show(problem.criterion?.upper??problem.criterion?.lower)}</p>}
 <a href="https://www.ti.com/lit/ds/symlink/tps54202.pdf" target="_blank" rel="noreferrer">TI SLVSD26C · §5、§7.2.3</a>
 <p>预览策略 0.2.0 · E96 ±0.05% · 10 ppm/K · 电感 ±20% · 低 ESR 假设。参考电压限值对应 12 V 输入。缺少偏压、效率与动态验证，禁止放行。</p>
 {part&&data.steps.filter(s=>part.stepIds.includes(s.id)).map(s=><div className="row" key={s.id}>{metrics[s.metric]??s.metric}<code>{show(s.result)}</code>{s.ruleId}</div>)}
 {current&&<><h4>工况详情</h4><select aria-label="选择角点" value={cid} onChange={e=>pick(e.target.value)}>{data.corners.map(c=><option key={c.id}>{c.id}</option>)}</select>
 <p>{[current.vin,current.iout,current.ambient,current.overrides.vo,current.overrides.fs,current.overrides.L].map(show).join(" · ")}</p>
 {data.steps.filter(s=>s.cornerId===cid).map(s=><div className="row" key={s.id}>{metrics[s.metric]??s.metric}<code>{show(s.result)}</code>{s.status}</div>)}</>}
 </Dialog.Content></Dialog.Portal></Dialog.Root>
 </>}
 </div>
}
