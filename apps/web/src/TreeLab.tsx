import {useState,useEffect} from "react";
import {Dialog} from "radix-ui";
import "./tree.css";

type Fields=Record<string,string>;
type Candidate={id:string;schematic:string;buckRecheck:{initialRejection?:string;status:string};busA:string;sourceA:string;marginA:string;errors:string[];warnings:string[];ldo:{inputA:string;junctionEstimateC:string;junctionMarginC:string;currentCeilingA:string|null};boost:{inputA:string;nominalFeedbackV:string};bom:{ref:string;code:string;mpn:string;package:string;value?:string}[];netlist:Record<string,string[]>;noConnects:string[]};
type Study={lock:string;fields:Fields;candidates:Candidate[];revision:string};
type Trace={vin:number;fault:string|null;points:number;wave:number[][];metrics:{rise:{deviationV:number;recoverMs:number|null};fall:{deviationV:number;recoverMs:number|null};withinStudyLimits:boolean}};
const initial={minV:"9",maxV:"16",directMA:"800",ldoMA:"120",boostMA:"20"};
const labels:Fields={minV:"输入下限 V",maxV:"输入上限 V",directMA:"5 V 负载 mA",ldoMA:"3.3 V 负载 mA",boostMA:"12 V 负载 mA"};
const names:Fields={parallel:"5 V 并联供电",cascade:"3.3 V 级联升压"};
const fault:Fields={reference:"基准",DIVIDER:"分压偏差",CAPACITY:"输出容量不足",INDUCTANCE:"感量不足"};
const fmt=(n:string|number)=>Number(n).toFixed(4);

async function post(path:string,body:unknown){
 const {token}=await (await fetch("/api/v1/session")).json();
 const r=await fetch("/api/v1/tree/"+path,{method:"POST",headers:{"content-type":"application/json","x-pt-token":token,"idempotency-key":crypto.randomUUID()},body:JSON.stringify(body)});
 if(r.ok && r.headers.get("content-type")?.startsWith("application/zip")){
   const name=r.headers.get("content-disposition")?.match(/filename="([^"]+)"/)?.[1]||"PowerTree.zip";
   const a=document.createElement("a");a.href=URL.createObjectURL(await r.blob());a.download=name;a.click();
   setTimeout(()=>URL.revokeObjectURL(a.href),60000);return name;
 }
 const data=await r.json();
 if(!r.ok)throw Error(data.code||data.message||"请核对输入和量纲");
 return data;
}
function downloadReport(report:Trial,inputs:Fields){
 const a=document.createElement("a");
 a.href=URL.createObjectURL(new Blob([JSON.stringify({inputs,report},null,2)],{type:"application/json"}));
 a.download="buck-study.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
function download(data:Study){
 const a=document.createElement("a");
 a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
 a.download="DRAFT-tree-"+data.revision.slice(0,8)+".json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
function Wave({traces}:{traces:Trace[]}){
 const [index,pick]=useState(0);
 const t=traces[index]; if(!t)return null;
 const y=(v:number)=>235-v*34;
 return <div>
 <h3>TB2 · 平均模型回放</h3>
 <p>固定单路基准，独立于多轨输入。未验证芯片动态、开关纹波或保护行为。原始采样 {t.points} 点，绘图每 10 点取 1 点。</p>
 <select aria-label="工况回放" value={index} onChange={e=>pick(Number(e.target.value))}>{traces.map((x,i)=><option key={i} value={i}>{x.vin} V · {fault[x.fault||"reference"]}</option>)}</select>
 <svg viewBox="0 0 820 270" role="img" aria-label="启动和负载阶跃电压波形">
 <rect x="47" width="749" y={y(5.25)} height="17" fill="#d4f6ee"/>
 {[0,1,2,3,4,5,6,7].map(i=><g key={i}><path d={`M${47+107*i} 10V235`} stroke="#dddcd3"/><text x={47+107*i} y="255" textAnchor="middle">{i} ms</text></g>)}
 {[0,1,2,3,4,5,6].map(i=><g key={i}><path d={`M47 ${y(i)}H796`} stroke="#dddcd3"/><text x="12" y={y(i)+4}>{i} V</text></g>)}
 <polyline fill="none" stroke="#174db1" strokeWidth="2" points={t.wave.map(([a,b])=>(47+a*107)+","+y(b)).join(" ")}/>
 </svg>
 <p>绿色窗口 4.75–5.25 V　·　上跳偏差 {fmt(t.metrics.rise.deviationV)} V　·　下跳偏差 {fmt(t.metrics.fall.deviationV)} V</p>
 <p>上跳恢复 {t.metrics.rise.recoverMs?.toFixed(3)??"未恢复"} ms　·　下跳恢复 {t.metrics.fall.recoverMs?.toFixed(3)??"未恢复"} ms　·　{t.metrics.withinStudyLimits?"模型窗口内":"模型超限"}，禁止自动放行。</p>
 </div>
}
type Protection={autoEnable:{earliestMS:number;latestMS:number};candidate:Candidate;ticket:string;bomCsv:string;selection:{eachPF:number;minPM:number;bank:{count:number;lowUF:number;nominalUF:number}}};
function Circuit({c}:{c:Candidate}){
 const [selected,pick]=useState(c.netlist.VOUT?"VOUT":"rail_5");
 const pins=c.netlist[selected]||[];
 const cascade=c.id==="cascade";
 return <>
 <div className="railMap">
 <div className="railSource">{c.netlist.RAW?"TPS259570 限流":"直流输入"}<b>{fmt(c.sourceA)} A</b></div><span>→</span>
 <div className="railBuck">Buck · 5 V<b>{fmt(c.busA)} A</b>TPS54202</div><span>→</span>
 <div className="railLdo">LDO · 3.3 V<b>{fmt(c.ldo.inputA)} A 输入</b>TLV75533P</div><span>{cascade?"→":"＋"}</span>
 <div className="railBoost">Boost · 12 V<b>{fmt(c.boost.inputA)} A 输入</b>来自 {cascade?"3.3":"5"} V</div>
 </div>
 <p>5 V 直接负载另计入母线。预留 20% 后 Buck 余量 {fmt(c.marginA)} A，LDO 估算结温 {fmt(c.ldo.junctionEstimateC)} °C，Boost 标称反馈 {fmt(c.boost.nominalFeedbackV)} V。</p>
 {c.warnings.includes("BUCK_HEADROOM_UNVERIFIED")&&<p className="treeNotice">最低输入接近 5 V 母线，请复核最大占空比和导通压降。</p>}
 <p className={Number(c.ldo.junctionMarginC)<0?"treeNotice":""}>
   LDO 结温余量 {fmt(c.ldo.junctionMarginC)} °C　·　估算总输出电流上限 {c.ldo.currentCeilingA===null?"输入条件不满足":c.ldo.currentCeilingA+" A"}　·　按 DBV 热阻估算，未实测。
 </p>
 {c.buckRecheck.initialRejection==="NO_CANDIDATE_L"&&c.buckRecheck.status==="DRAFT"&&<p>首选电感未匹配，已按库内电感重新计算。当前结果仍为草稿。</p>}
 {c.schematic&&<details className="studyMap"><summary>展开三模块接线图</summary>
 <a download={c.id+"-draft.svg"} href={"data:image/svg+xml;charset=utf-8,"+encodeURIComponent(c.schematic)}>下载 SVG 草稿</a>
 <img alt="三模块接线图草稿" src={"data:image/svg+xml;charset=utf-8,"+encodeURIComponent(c.schematic)}/>
 </details>}
 <div className="treeSplit"><div><h4>网络追踪</h4>
 {Object.keys(c.netlist).map(n=><button key={n} aria-pressed={n===selected} onClick={()=>pick(n)}>{n}</button>)}
 <p>{pins.join(" · ")}</p><p>留空　{c.noConnects.join(" · ")}</p></div>
 <div className="treeTable"><table><thead><tr><th>位号</th><th>候选型号</th><th>立创编号</th><th>封装</th></tr></thead>
 <tbody>{c.bom.map(b=><tr key={b.ref} className={pins.some(p=>p.startsWith(b.ref+"."))?"onNet":""}><td>{b.ref}</td><td>{b.value&&b.value!==b.mpn&&<><b>{b.value}</b><br/></>}{b.mpn}</td><td>{b.code}</td><td>{b.package}</td></tr>)}</tbody></table></div></div>
 </>
}
type Selection={revision:string;choice:{nominalV:string;lowV:string;highV:string;code:string;r2Ohm:string;peakA:string;requiredEffectiveUF:string}};
type Trial={trial:string;status:string;selectedPF:string|null;trials:{pf:string;code:string;worstV:number;passed:boolean}[]};
function VoltageLab(){
 const [trial,record]=useState<Trial>();
 const [form,edit]=useState<Fields>({min_v:"9",max_v:"16",output_v:"3.3",load_ma:"600"});
 const [selection,set]=useState<Selection>(),[busy,wait]=useState(false),[msg,note]=useState("");
 async function action(path:string){
   if(busy)return;
   wait(true);note("");
   try{
     if(path==="select"){record(undefined);set(undefined);set(await post(path,form))}
     else if(path==="tune"){record(undefined);record(await post(path,form))}
     else note("已生成 "+await post(path,{...form,revision:selection?.revision,trial:trial?.trial}));
   }catch(e){note(String(e)+" · 请核对模板范围、元件约束和本机服务。")}
   finally{wait(false)}
 }
 const c=selection?.choice;
 return <details className="voltageLab">
 <summary>单级 Buck · 自定义电压</summary>
 <p>独立草稿，输入 9–16 V，输出 1.2–6 V，负载 200–1100 mA。部分组合会被拦截。</p>
 <fieldset disabled={busy} className="voltageGrid">
 <div><h4>01　输入与目标</h4>
 {Object.entries({min_v:"输入下限 V",max_v:"输入上限 V",output_v:"目标输出 V",load_ma:"单路负载 mA"}).map(([k,label])=><label key={k}>{label}<input value={form[k]} onChange={e=>{edit({...form,[k]:e.target.value});set(undefined);record(undefined);note("")}}/></label>)}
 <button className="primary" onClick={()=>action("select")}>计算并选料</button></div>
 <div><h4>02　反馈与器件选型</h4>
 {c?<><p>R2　{c.r2Ohm} Ω　·　{c.code}<br/>标称 {fmt(c.nominalV)} V<br/>静态范围 {fmt(c.lowV)} – {fmt(c.highV)} V<br/>峰值 {fmt(c.peakA)} A<br/>所需有效容量 ≥ {fmt(c.requiredEffectiveUF)} µF</p>
 <button onClick={()=>action("tune")}>自动仿真与修正</button></>:<p>计算后显示 E96 下臂电阻、立创编号与电压范围。</p>}</div>
 <div><h4>03　阶跃响应与工程</h4>
 {!trial&&<p>按输入电压下限、中点和上限检查负载变化。未仿真时只能生成初始草稿。</p>}
 {trial&&<div><p>ngspice 平均模型 · 最坏阶跃偏差 · 限值 {fmt(Number(form.output_v)*0.05)} V</p>
 {trial.trials.map(t=><div className="trialBar" key={t.pf} data-pass={t.passed}><span>{t.pf} pF × 2</span><span><i style={{width:100*t.worstV/Math.max(...trial.trials.map(x=>x.worstV),0.001)+"%"}}/></span><span>{fmt(t.worstV)} V</span><b>{t.passed?"通过":"未通过"}</b></div>)}
 <p>{trial.selectedPF?"模型通过 · C4 / C6 各 "+trial.selectedPF+" pF · "+trial.trials[trial.trials.length-1].code:"全部超限，已阻止修正稿导出"}</p>
 <button onClick={()=>downloadReport(trial,form)}>下载仿真记录</button></div>}
 {c&&<button className="primary" disabled={!!trial&&!trial.selectedPF} onClick={()=>action("buck-native")}>{trial?"复算并导出修正稿":"生成单级 .eprj3"}</button>}</div>
 </fieldset>
 <p role="status">{busy?"处理中，请保持页面打开…":msg||"仅作初筛，未验证偏压、温升和环路。"}</p>
 </details>
}
type StressPoint={vin:string;side:number;stepNs?:number;settings?:string;v5DeltaMV?:number;errors:string[];metrics?:Record<string,number>};
type JointReport={ticket:string|null;selected:string|null;trials:{loop?:{passed:boolean;cases:{side:number;delayCycles:number;unity:{hz:number;pmDeg:number}[];phase:{gmDB:number}[]}[]};inrush?:{passed:boolean;minLinearRampUs:number;cases:{vin:string;rampUs:number;inputPeakA:number;passed:boolean}[]};coutUF:number;stressMarginMV?:number;stress?:{bias?:{cases:{side:number;biasV:number;effectiveUF:number}[]};passed:boolean;corners:StressPoint[];reviews:StressPoint[]};cold?:{vin:string;passed:boolean;metrics:Record<string,number>};group:string;marginMV:number;cffPF:number;c8UF:string;passed:boolean;corners:{vin:string;stepNs:number;errors:string[];metrics:Record<string,number>}[]}[]};
function JointPanel({report}:{report:JointReport}){
 const {ticket:_,...publicReport}=report;
 function save(){
   const a=document.createElement("a");
   a.href=URL.createObjectURL(new Blob([JSON.stringify(publicReport,null,2)],{type:"application/json"}));
   a.download="joint-study.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
 }
 return <div className="treeTable">
 <p>三路同时从 20% 升至满载再回落。表内为各输入工况的最低至最高电压。Buck 为 PWM 行为模型，LDO 与 Boost 使用 TI 模型。</p>
 <table><thead><tr><th>C4/C6 各</th><th>5 V 电容组</th><th>C8</th><th>输入</th><th>5 V</th><th>3.3 V</th><th>12 V</th><th>初筛</th><th>5 V 组内最小余量</th></tr></thead>
 <tbody>{report.trials.map(t=>t.corners.map(x=><tr key={t.group+"-"+x.vin} className={x.errors.length?"":"onNet"}>
 <td>{t.cffPF} pF</td><td>{t.coutUF} µF</td><td>{t.c8UF} µF</td><td>{x.vin} V</td>
 {["v5","v33","out"].map(k=><td key={k}>{x.metrics[k+"low"].toFixed(3)}–{x.metrics[k+"high"].toFixed(3)}</td>)}
 <td>{x.errors.join(", ")||"通过"}</td><td>{t.marginMV.toFixed(2)} mV {report.selected===t.group?"· 选中":""}</td></tr>))}</tbody></table>
 {report.trials.map(t=>t.loop&&t.inrush&&<section key={t.group+"-limits"}>
 <h4>188 µF · 退容、环路与输入浪涌</h4>
 {t.stress?.bias&&<p>三星 25 °C 典型曲线与公差场景　{t.stress.bias.cases.map(c=>c.biasV+" V → "+c.effectiveUF.toFixed(2)+" µF").join("　")}</p>}
 <p>平均化 PWM 行为模型 · 相位裕量 ≥ 45°，增益裕量 ≥ 6 dB · {t.loop.passed?"初筛通过":"未通过"}。尚无芯片实测。</p>
 <table><thead><tr><th>偏差</th><th>PWM 延迟</th><th>交越频率</th><th>相位裕量</th><th>增益裕量</th></tr></thead>
 <tbody>{t.loop.cases.map(c=><tr key={c.side+"/"+c.delayCycles}><td>{["负","典型","正"][c.side+1]}</td><td>{c.delayCycles} 周期</td><td>{c.unity.map(x=>(x.hz/1000).toFixed(2)).join(", ")||"—"} kHz</td><td>{c.unity.map(x=>x.pmDeg.toFixed(2)).join(", ")||"—"}°</td><td>{c.phase.map(x=>x.gmDB.toFixed(2)).join(", ")||"—"} dB</td></tr>)}</tbody></table>
 <p>输入电容充电 · 100 µs 斜坡 {t.inrush.passed?"通过":"超出 2 A 预算"}。仅按输入 RC 估算，最短线性上升时间 {t.inrush.minLinearRampUs.toFixed(1)} µs。</p>
 <table><thead><tr><th>输入</th><th>上升时间</th><th>充电峰值</th><th>判定</th></tr></thead><tbody>{t.inrush.cases.map(c=><tr key={c.vin+"/"+c.rampUs}><td>{c.vin} V</td><td>{c.rampUs} µs</td><td>{c.inputPeakA.toFixed(3)} A</td><td>{c.passed?"通过":"超限"}</td></tr>)}</tbody></table>
 </section>)}
 {report.trials.map(t=>t.stress&&<section key={t.group}>
 <h4>寄生与容差复核 · C4/C6 各 {t.cffPF} pF · 输出电容 {t.coutUF} µF · {!t.stress.passed?"未通过":(t.stressMarginMV??0)<10?"余量不足":"通过"}</h4>
 {t.group==="wide"&&<p>5 V 电容组 C2、C5、C13、C14 各 47 µF，16 V，立创编号 C2932477。典型曲线无法保证批次和温度极限。</p>}
 {t.stressMarginMV!=null&&<p>含精度复算的最小双侧余量 {t.stressMarginMV.toFixed(3)} mV</p>}
 {t.group==="buffered"&&<p>5 V 输出端新增 C13、C14，各 22 µF，立创编号 C53084530。</p>}
 {t.cffPF===3300&&<p>修正方案　R3 3.74 kΩ · L2 22 µH · SW2 至地串联 R6 22 Ω、C12 1 nF</p>}
 <table><thead><tr><th>输入</th><th>偏差</th><th>5 V 最低</th><th>5 V 余量</th><th>12 V 范围</th><th>L2 峰值</th><th>判定</th></tr></thead>
 <tbody>{[...t.stress.corners,...t.stress.reviews].map(x=>{
   const m=x.metrics;
   const margin=m?1000*Math.min(m.v5low-4.75,5.25-m.v5high):null;
   return <tr key={x.vin+"/"+x.side+"/"+(x.settings||"default")} className={x.errors.length?"":"onNet"}>
   <td>{x.vin} V</td><td>{["负偏差","仅寄生","正偏差"][x.side+1]}{x.settings&&<small> · {x.settings} {x.stepNs&&x.stepNs+" ns"}{x.v5DeltaMV!=null&&" · 双步长差 "+x.v5DeltaMV.toFixed(3)+" mV"}</small>}</td>
   <td>{m?m.v5low.toFixed(5)+" V":"—"}</td><td>{margin===null?"—":margin.toFixed(2)+" mV"}</td>
   <td>{m?m.outlow.toFixed(3)+"–"+m.outhigh.toFixed(3)+" V":"—"}</td>
   <td>{m?(1000*m.peak2).toFixed(2)+" mA":"—"}</td>
   <td>{x.errors.join(", ")||(margin!==null&&margin<10?"余量不足":"通过")}</td></tr>
 })}</tbody></table>
 {t.cold&&<p>{t.cold.vin} V 冷启动 · {t.cold.passed?"通过":"未通过"} · 6 ms 后母线最低 {t.cold.metrics.v5min.toFixed(5)} V</p>}
 </section>)}
 <p>40 mV 门槛适用于标称阶跃。容差复核要求各轨保持在 ±5% 内，末值偏差不超过 3%，L2 峰值不超过 450 mA。5 V 容差复核需保留 10 mV。阻尼组最不利点以 RELTOL 0.001 复算，两次极值差不得超过 2 mV。小余量对模型和数值精度敏感，仅供工程复核。</p>
 <button onClick={save}>下载联合仿真记录</button>
 {report.selected?"标称阶跃及所列寄生工况通过。导出使用选中组。下方接线图与物料表保留原始候选。":"没有候选通过全部筛选，已阻止修正稿导出。"}
 </div>
}
type RailReadout={minAfter14msV:number;maxV:number;endV:number;marginMV:number;rise90MS:number|null};
type TreeReadout={rails:Record<string,RailReadout>;peakL1A:number;peakL2A:number;inputPeakA:number;enCrossingMS:number|null;errors:string[]};
function TreeMetrics({data}:{data:TreeReadout}){
 const labels:Fields={v5:"5 V",v33:"3.3 V",v12:"12 V"};
 return <><table><thead><tr><th>电源轨</th><th>14 ms 后最低</th><th>全程最高</th><th>末值</th><th>余量</th></tr></thead>
 <tbody>{Object.entries(data.rails).map(([key,v])=><tr key={key}><td>{labels[key]}</td>
 <td>{fmt(v.minAfter14msV)} V</td><td>{fmt(v.maxV)} V</td><td>{fmt(v.endV)} V</td><td>{v.marginMV.toFixed(2)} mV</td></tr>)}</tbody></table>
 <p>L1 峰值 {fmt(data.peakL1A)} A　L2 峰值 {fmt(data.peakL2A)} A　输入峰值 {fmt(data.inputPeakA)} A　使能 {data.enCrossingMS?.toFixed(3)??"未触发"} ms</p>
 <p>{data.errors.length?"未通过 · "+data.errors.join(" / "):"三轨标称工况通过"}</p></>
}
type TiPass={origin:"CACHE"|"LIVE";completedAt:string;timingSeconds?:{solver:number}};
type Provenance={mode?:"EIGHT"|"DUAL";origin?:"LIVE"|"CACHE"|"RESUMED";passes?:Record<string,TiPass>;elapsedSeconds?:number};
const sources={LIVE:"本次实跑",CACHE:"复用历史结果",RESUMED:"续跑完成"};
function RunSource({result:r}:{result:Provenance}){
 if(!r.passes)return null;
 return <section>
 <strong>{r.origin?sources[r.origin]:"部分结果"}</strong>{r.mode==="EIGHT"?" · 单次八通道（两表共用一次求解）":r.mode==="DUAL"?" · 双轮求解":""}{r.elapsedSeconds!==undefined&&" · 本组耗时 "+r.elapsedSeconds.toFixed(2)+" 秒"}
 {Object.entries(r.passes).map(([key,p])=><p key={key}>{key==="rails"?"三轨电压":"供电与使能"} · {sources[p.origin]} · {new Date(p.completedAt).toLocaleString("zh-CN")}{p.timingSeconds&&" · 原求解 "+p.timingSeconds.solver.toFixed(1)+" 秒"}</p>)}
 </section>
}
function Elapsed(){
 const [phase,setPhase]=useState("正在核对选料与缓存");
 useEffect(()=>{
   let disposed=false;
   async function poll(){
     try{
       const {active}=await (await fetch("/api/v1/tree/ti-progress",{cache:"no-store"})).json();
       if(!disposed&&active)setPhase(active.eachPF+" pF · "+(active.phase==="eight"?"八通道同时求解，三轨电压及供电":active.phase==="rails"?"第一轮，三轨电压与 L2":active.phase==="supply"?(active.completed?.rails==="CACHE"?"已复用第一轮，":"第一轮已保存，")+"第二轮，供电与使能":"正在校验模型与网表"));
     }catch{/* the study request reports errors */}
   }
   void poll();const timer=setInterval(poll,5000);return()=>{disposed=true;clearInterval(timer)}
 },[]);
 const [start]=useState(Date.now),[seconds,setSeconds]=useState(0);
 useEffect(()=>{const id=setInterval(()=>setSeconds(Math.floor((Date.now()-start)/1000)),1000);return()=>clearInterval(id)},[start]);
 return <p role="status">{phase} · 已等待 {Math.floor(seconds/60)} 分 {seconds%60} 秒。每组测量三轨电压与供电，单轮上限 180 分钟，最多三组。请保持页面和服务开启。</p>
}
type TiTrial={eachPF:number;minPM:number;requiredPM?:number;code:string;result:Partial<TreeReadout>&Provenance&{failedProfile?:string;simulation:string;reason?:string;passed:boolean;minAfter14msV:number;maxV:number;peakA:number;marginMV:number;endV:number}};
export function TreeLab(){
 const [ti,setTi]=useState<TiTrial[]>(),[runningTi,runTi]=useState(false);
 const [forceTi,setForceTi]=useState(false);
 const [fullTi,setFullTi]=useState(false),[margin55,select55]=useState(false);
 async function tuneTi(full=false){
   if(!result||busy)return;
   wait(true);setFullTi(full);runTi(true);warn("");complete("");setTi([]);
   try{
     const data=await post(full?"ti-tree":"ti",{...(full?{margin55,force:forceTi}:{}),fields:result.fields,lock:result.lock,revision:result.revision,candidate:result.candidates[idx].id});
     if(data.draft)showProtected(data.draft);
     setTi(data.trials);
   }catch(e){warn(String(e)+" · 请检查 PSpice for TI 和本机所需的 TI 模型包。未签发修正稿。")}
   finally{wait(false);runTi(false)}
 }
 const [protectedDraft,showProtected]=useState<Protection>();
 async function protect(){
   if(!result||busy)return;
   wait(true);warn("");complete("");recordJoint(undefined);showProtected(undefined);setTi(undefined);
   try{showProtected(await post("protected",{fields:result.fields,lock:result.lock,revision:result.revision,candidate:result.candidates[idx].id}))}
   catch(e){warn(String(e)+" · 无满足当前输入、容差和电流余量的限流组合。")}
   finally{wait(false)}
 }
 const [joint,recordJoint]=useState<JointReport>(),[simulating,simulate]=useState(false);
 async function tuneTree(){
   if(!result||busy)return;
   wait(true);simulate(true);showProtected(undefined);recordJoint(undefined);complete("");warn("");
   try{recordJoint(await post("joint",{fields:result.fields,lock:result.lock,revision:result.revision,candidate:result.candidates[idx].id}))}
   catch(e){warn(String(e)+" · 请确认 TI 模型、ngspice 和输入参数，未签发修正稿。")}
   finally{simulate(false);wait(false)}
 }
 const [fields,edit]=useState<Fields>(initial),[text,type]=useState("输入 9-16V，5V 800mA，3.3V 120mA，12V 20mA");
 const [origin,describe]=useState("");
 const [pending,review]=useState<Fields>(),[lock,fix]=useState("auto"),[result,set]=useState<Study>(),[err,warn]=useState("");
 const [exporting,startExport]=useState(false),[file,complete]=useState("");
 async function create(){
   if(!result||busy||exporting)return;
   startExport(true);wait(true);warn("");complete("");
   try{complete(await post("native",{ticket:protectedDraft?.ticket??joint?.ticket,fields:result.fields,lock:result.lock,revision:result.revision,candidate:result.candidates[idx].id}))}
   catch(e){warn(String(e)+" · 请检查本机嘉立创专业版连接和工程目录，未自动重试。")}
   finally{startExport(false);wait(false)}
 }
 const [busy,wait]=useState(false),[idx,choose]=useState(0),[waves,display]=useState<Trace[]>([]);
 async function run(mode:string){
 wait(true);warn("");try{
 if(mode==="parse"||mode==="model"){
   review(undefined);
   if(mode==="parse"){describe("本地规则");review((await post("extract",{text})).fields)}
   else{const r=await post("local-model",{text});describe(r.model+" · 建议 "+r.proposal.architectures.map((k:string)=>names[k]).join(" / "));review(r.proposal.fields)}
 }
 if(mode==="calc"){showProtected(undefined);recordJoint(undefined);complete("");set(undefined);display([]);choose(0);set(await post("study",{fields,lock}))}
 if(mode==="wave"){const res=await fetch("/api/v1/tree/waves");if(!res.ok)throw Error("未生成仿真数据");display(await res.json())}
 }catch(e){warn(String(e))}finally{wait(false)}
 }
 return <Dialog.Root><Dialog.Trigger>多轨实验台</Dialog.Trigger><Dialog.Portal><Dialog.Overlay className="overlay"/><Dialog.Content className="treeLab">
 <Dialog.Close style={{float:"right"}}>关闭</Dialog.Close>
 <Dialog.Title>多轨实验台　/　工程草稿</Dialog.Title>
 <Dialog.Description>默认规则解析 · 可选本机 Ollama · 独立于当前项目 · 仅新建独立工程</Dialog.Description>
 <div className="treeBody"><VoltageLab/><fieldset disabled={busy}>
 <h4>需求摘录</h4><textarea aria-label="多轨需求" value={text} onChange={e=>{type(e.target.value);review(undefined)}}/>
 <button onClick={()=>run("parse")}>解析并核对</button><button onClick={()=>run("model")} title="仅请求本机 Ollama，需已有 qwen3:8b">本机模型解析</button>
 {busy&&<p role="status">处理中，请稍候…</p>}
 {pending&&<div className="treeDiff"><strong>{origin}</strong>{Object.keys(pending).map(k=><div key={k}>{labels[k]}　{fields[k]} → {pending[k]}</div>)}<button onClick={()=>{edit(pending);review(undefined);set(undefined)}}>确认填入</button></div>}
 <h4>输入与负载</h4>
 {Object.keys(fields).map(k=><label key={k}>{labels[k]}<input value={fields[k]} onChange={e=>{edit({...fields,[k]:e.target.value});set(undefined);review(undefined)}}/></label>)}
 <label>架构锁定<select value={lock} onChange={e=>{fix(e.target.value);set(undefined)}}><option value="auto">自动比较</option>{Object.keys(names).map(k=><option key={k} value={k}>{names[k]}</option>)}</select></label>
 <button onClick={()=>{type("输入 9-16V，5V 800mA，3.3V 60mA，12V 15mA");edit({...initial,ldoMA:"60",boostMA:"15"});fix("cascade");review(undefined);set(undefined);warn("");complete("");display([]);showProtected(undefined);recordJoint(undefined)}}>填入级联示例 · 60 / 15 mA</button>
 <button className="primary" disabled={!!pending} onClick={()=>run("calc")}>计算多轨预算</button>
 <button onClick={()=>run("wave")}>仿真回放</button>
 <p>假设 Buck 效率 85%，Boost 80%，5 V 母线 ±3%，源上限 2 A，环境 50 °C。地电流按 40 µA 估算。</p>
 {err&&<p role="alert">{err}</p>}
 </fieldset>
 <div className="treeResults">
 {waves.length?<><button disabled={busy} onClick={()=>display([])}>返回多轨预算</button><Wave traces={waves}/></>:result?<>
 {!protectedDraft&&<button style={{float:"right"}} onClick={()=>download(result)}>导出候选 JSON</button>}
 {result.candidates.map((c,i)=><button key={c.id} disabled={busy} aria-pressed={i===idx} onClick={()=>{choose(i);showProtected(undefined);recordJoint(undefined);complete("")}}>{names[c.id]} · {fmt(c.sourceA)} A</button>)}
 <p className="treeNotice">{result.candidates[idx].errors.join(" · ")||"初筛待复核"}　·　候选物料仅供诊断。需复核母线选料、偏压、峰值、热条件及仿真。</p>
 <button disabled={busy||!!pending||!!result.candidates[idx].errors.length||!!result.candidates[idx].warnings.length} onClick={tuneTree}>{simulating?"正在求解阶跃、寄生与容差工况，请保持服务运行…":"三轨联合仿真与修正"}</button>
 <button disabled={busy||!!pending||!!result.candidates[idx].errors.length||!!result.candidates[idx].warnings.length} aria-pressed={!!protectedDraft} onClick={protect}>限流与补偿选料</button>
 {protectedDraft&&<section className="protectedStudy">
 <h4>TPS259570 · 限流审查稿　{protectedDraft.candidate.bom.length} 个器件</h4>
 <p>{names[protectedDraft.candidate.id]}　·　J1 仅接输入与地。R11、R12 和 C21 在受保护母线上自动延迟使能，冷启动估算 {protectedDraft.autoEnable.earliestMS.toFixed(2)}–{protectedDraft.autoEnable.latestMS.toFixed(2)} ms。</p>
 <p>延时受输入斜率和电容有效值影响。快速断电重启未验证。R3 与 R10 并联微调。</p>
 <p>{protectedDraft.selection.bank.count} × 47 µF　低容角 {protectedDraft.selection.bank.lowUF.toFixed(2)} µF　·　C4 / C6 各 {protectedDraft.selection.eachPF} pF　·　模型最小相位裕量 {protectedDraft.selection.minPM.toFixed(2)}°</p>
 <p>{!ti&&"已选料并完成小信号筛查，尚未运行官方模型。"}下方物料与网络对应限流审查稿，禁止量产。</p>
 <p>单轨模式审查 12 V → 5 V 单轨，预设输入斜坡、板载 RC 使能，31.25 Ω 负载叠加 640 mA 阶跃。未联算其余两轨或限流芯片。</p>
 {protectedDraft.selection.bank.count===6&&Number(result.fields.directMA)===800&&Number(result.fields.minV)<=12&&Number(result.fields.maxV)>=12?
 <button disabled={busy||!!pending} onClick={()=>tuneTi()}>{runningTi&&!fullTi?"正在运行 PSpice，单次最多 60 分钟，最多三组…":"TPS54202 官方仿真与修正"}</button>:<p>官方测试需输入范围包含 12 V、5 V 负载为 800 mA 且使用六颗输出电容。</p>}
 <p>三轨模式 · 12 V 输入，TPS259570 限流、TPS54202 降压、TLV75533P 稳压、TPS61040 升压同步冷启动和加载。仅复核标称输入及六颗电容的低容角。</p>
 {Number(result.fields.minV)===9&&Number(result.fields.maxV)===16&&Number(result.fields.directMA)===800&&Number(result.fields.ldoMA)===(result.candidates[idx].id==="cascade"?60:120)&&Number(result.fields.boostMA)===(result.candidates[idx].id==="cascade"?15:20)?
 <><p>匹配已验证内置库的默认并联 3300 pF 组合可一次求解八通道。默认复用本机匹配的完整测量轮次。仿真中断后再次点击即可补跑。强制重算会替换当前组合的缓存。</p>
 <label><input type="checkbox" checked={forceTi} disabled={busy||!!pending} onChange={e=>setForceTi(e.target.checked)}/> 强制重新仿真</label>
 <label><input type="checkbox" checked={margin55} disabled={busy||!!pending} onChange={e=>{select55(e.target.checked);setTi([]);complete("")}}/> 严格筛查 · 小信号相位裕量至少 55°（默认 50°）</label> <button disabled={busy||!!pending} onClick={()=>tuneTi(true)}>{runningTi&&fullTi?"PSpice 三轨求解中…":"三轨官方模型仿真与修正"}</button></>:<p>请使用默认并联或级联示例运行三轨原厂模型。</p>}
 {fullTi&&runningTi&&<Elapsed/>}
 {ti&&!ti.length&&!runningTi&&!err&&<p>筛查条件已更改，请重新运行三轨仿真。</p>}
 {ti&&!!ti.length&&!runningTi&&<div role="status">
 {!!ti.length&&<h4>{fullTi?"三轨 · 四芯片复核":"单轨 · TPS54202 复核"}</h4>}
 {ti.map(({eachPF,code,minPM,requiredPM,result:r})=> <div key={eachPF}><RunSource result={r}/>{eachPF} pF × 2 · {code}　{requiredPM&&<>小信号相位裕量 {minPM.toFixed(2)}° / 要求 ≥ {requiredPM}°　</>}{r.reason==="PHASE_MARGIN"?"低于筛查门槛，跳过本组瞬态仿真":r.simulation==="COMPLETED"?
 fullTi?<TreeMetrics data={r as TreeReadout}/>:<>14 ms 后最低 {fmt(r.minAfter14msV)} V · 全程最高 {fmt(r.maxV)} V · 电感峰值 {fmt(r.peakA)} A · 余量 {r.marginMV.toFixed(2)} mV · {r.passed?"通过":"未通过"}</>:(r.failedProfile==="supply"?"供电复核 · ":"")+(r.reason==="TI_ENGINE_BUSY"?"另一个三轨求解任务正在运行":r.reason==="FileNotFoundError"?"缺少 TI 模型包，请查看 README":r.reason)+" · 求解未完成"}</div>)}
 <p>{ti.some(t=>t.result.passed)?ti.length===1?"基准通过，保留原值。":"复算通过，已同步 C4、C6 至物料表和落图稿。":"未获得通过的波形，已阻止工程导出。可重新选料返回未仿真草稿。"}</p>
 {!!ti.length&&<a download={fullTi?"TI-tree-trials.json":"TPS54202-trials.json"} href={"data:application/json;charset=utf-8,"+encodeURIComponent(JSON.stringify({revision:result.revision,fields:result.fields,topology:result.candidates[idx].id,trials:ti},null,2))}>下载官方仿真记录</a>}
 </div>}
 <a download="PowerTree-BOM.csv" href={"data:text/csv;charset=utf-8,%EF%BB%BF"+encodeURIComponent(protectedDraft.bomCsv)}>下载 BOM.csv</a>
 <button disabled={busy} onClick={()=>{showProtected(undefined);complete("")}}>恢复原始候选</button>
 </section>}
 {joint&&<JointPanel report={joint}/>}
 <div className="nativeExport">
 <button className="primary" disabled={busy||(!!protectedDraft&&!!ti&&!ti.some(t=>t.result.passed))||(!!joint&&!joint.selected)||!!pending||!!result.candidates[idx].errors.length||!!result.candidates[idx].warnings.length||Number(fields.minV)<9||Number(fields.maxV)>16} onClick={create}>{exporting?"正在落图并重开校验…":protectedDraft?"生成限流稿 .eprj3 + BOM":joint?"导出联合仿真稿":"生成 .eprj3 工程"}</button>
 <span role="status">{file?file+" 已生成，完整解压后打开同名工程。":exporting?"请保持页面打开，完成后自动下载 ZIP。":"仅限 9–16 V 模板。新建本地草稿并下载完整工程包，不覆盖旧图。"}</span>
 </div>
 <Circuit key={protectedDraft?.ticket??result.candidates[idx].id} c={protectedDraft?.candidate??result.candidates[idx]}/>
 </>:<><h3>5 V 母线与两条支路</h3><p>确认左侧电压与负载，计算母线预算，比较并联及级联供电。也可单独回放 TB2 的启动和负载阶跃波形。</p></>}
 </div></div>
 </Dialog.Content></Dialog.Portal></Dialog.Root>
}
