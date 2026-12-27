import {useState} from "react";
import type {components} from "./generated/api";
import "./bench.css";

type Pad={pin:string;actual:string[];example:string[];toeExtensionMm:string;sideExtensionMm:string};
type Point={source:string;case:string;mode:string;status:string;vin:string;ambient:string;current:string;failed:string[];missing:string[];metrics:Record<string,string|null>};
export type BenchData={selectionId:string;template:string;rows:Point[];counts:Record<string,number>;evidenceDigest:string|null};
export type PadData={pads:Pad[]};

function save(content:string,name:string){
 const a=document.createElement("a");
 a.href=URL.createObjectURL(new Blob([content],{type:"text/plain;charset=utf-8"}));
 a.download=name;
 a.click();
 setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}

function Footprint({pads}:{pads:Pad[]}){
 return <div className="landCheck">
 <h4>U1 · 焊盘叠图</h4>
 <svg viewBox="-2 -2.35 4 4.7" role="img" aria-label="库内焊盘与 TI 示例对照">
 {pads.map(p=><g key={p.pin}>
 {(["actual","example"] as const).map(kind=>{
 const [x,y,w,h]=p[kind].map(Number);
 return <rect key={kind} x={x-w/2} y={-y-h/2} width={w} height={h} rx=".04" fill={kind==="actual"?"#f8bc8c":"none"} stroke={kind==="actual"?"#ad4814":"#174db1"} strokeWidth=".025" strokeDasharray={kind==="actual"?undefined:".09 .04"}/>})}
 <text x={Number(p.actual[0])} y={-Number(p.actual[1])} dominantBaseline="middle" textAnchor="middle" fontSize=".23">{p.pin}</text>
 </g>)}
 </svg>
 <div className="legend"><b>实线 · 库内</b><b>虚线 · TI 示例</b></div>
 <p>假定器件居中，在最大引脚宽度下，1 脚单侧铜面余量约 {Number(pads[0].sideExtensionMm).toFixed(3)} mm。尚未计入贴装偏移与引脚位置公差。</p>
 <a href="https://www.ti.com/lit/ds/symlink/tps54202.pdf#page=29" target="_blank" rel="noreferrer">查看 TI 封装图</a>
 </div>
}

export function Bench({initial,pads,design}:{initial:BenchData;pads:PadData;design:components["schemas"]["DesignInput"]}){
 const [result,setResult]=useState(initial),[busy,setBusy]=useState(false),[error,setError]=useState(""),[filter,setFilter]=useState("ALL");
 const [hashes,setHashes]=useState<string[]>([]);
 const required=Array.from(new Set(result.rows.map(p=>p.source).filter(Boolean)));
 const verified=required.filter(h=>hashes.includes(h)).length;
 async function compare(files:File[]){
 setBusy(true);setError("");
 try{
 const incoming:string[]=[];
 for(const f of files){
 if(f.size>64*1024*1024)throw Error("单个原始记录须小于等于 64 MiB");
 if(!f.size)throw Error("原始文件为空");
 const buf=await crypto.subtle.digest("SHA-256",await f.arrayBuffer());
 const hex=Array.from(new Uint8Array(buf),v=>v.toString(16).padStart(2,"0")).join("");
 if(!required.includes(hex))throw Error("原始文件摘要与本次记录不匹配");
 incoming.push(hex);
 }
 setHashes(prev=>Array.from(new Set([...prev,...incoming])));
 }catch(e){setError(String(e))}finally{setBusy(false)}
 }
 async function check(file:File){
 setBusy(true);setError("");setResult(initial);setFilter("ALL");setHashes([]);
 try{
 if(file.size>131072)throw Error("文件超过 128 KiB");
 const token=(await (await fetch("/api/v1/session")).json()).token;
 const r=await fetch("/api/v1/buck/measurements",{method:"POST",headers:{"content-type":"application/json","x-pt-token":token,"idempotency-key":crypto.randomUUID()},body:JSON.stringify({design,readings:await file.text()})});
 const data=await r.json();
 if(!r.ok)throw Error(data.message);
 if(data.selectionId!==initial.selectionId)throw Error("物料版本已改变，请重算");
 setResult(data);
 }catch(e){setError(String(e))}finally{setBusy(false)}
 }
 return <div className="qualification">
 <Footprint pads={pads.pads}/>
 <div className="benchMain">
 <h4>工况核验 · {initial.rows.length} 个测试点</h4>
 <p>按模板填写实测值和原始记录的 SHA-256。空值保留为待测。仅在本地核算，结果不会解锁采购或写图。</p>
 <div className="benchActions">
 <button disabled={!initial.rows.length} onClick={()=>save(initial.template,"measurements-"+initial.selectionId+".csv")}>下载测量模板</button>
 <label className="upload">{busy?"正在校验":"导入实测 CSV"}<input aria-label="导入实测 CSV" type="file" accept=".csv" disabled={busy||!initial.rows.length} onChange={e=>{const f=e.target.files?.[0];if(f)void check(f);e.target.value=""}}/></label>
 <button disabled={!result.evidenceDigest||busy} onClick={()=>save(JSON.stringify({...result,matchedSourceHashes:hashes,unmatchedSourceHashes:required.filter(h=>!hashes.includes(h))},null,2),"review-"+result.selectionId+".json")}>导出核验结果</button>
 </div>
 {!!required.length&&<div className="benchActions"><label className="upload">核对原始文件<input type="file" multiple disabled={busy} aria-label="核对原始文件" onChange={e=>{if(e.target.files)void compare(Array.from(e.target.files));e.target.value=""}}/></label>摘要已匹配 {verified} / {required.length} · 原文件只在浏览器内读取</div>}
 {error&&<p role="alert">核验失败 · {error}</p>}
 {!initial.rows.length&&<p>请先指定环境温度范围。</p>}
 <div className="benchActions" role="group" aria-label="工况筛选">
 {Object.entries({ALL:"全部",PASS:"符合",UNKNOWN:"待测",FAIL:"超限"}).map(([k,title])=><button aria-pressed={filter===k} key={k} onClick={()=>setFilter(k)}>{title} {k==="ALL"?result.rows.length:result.counts[k]}</button>)}
 </div>
 <div className="benchRows"><table><thead><tr>{["测试点","输入","环境","工况","负载","结论","详情"].map(x=><th key={x}>{x}</th>)}</tr></thead>
 <tbody>{result.rows.filter(p=>filter==="ALL"||filter===p.status).map(p=><tr key={p.case}>
 <td>{p.case}</td><td>{p.vin} V</td><td>{p.ambient} °C</td><td>{p.mode}</td><td>{p.current} A</td>
 <td><span className={p.status}>{p.status==="FAIL"?"超限":p.status==="PASS"?"符合":"待测"}</span></td>
 <td>{p.failed.length?p.failed.join(" · "):p.missing.length?<details><summary>缺 {p.missing.length} 项</summary>{p.missing.join(" · ")}</details>:p.metrics.efficiency?"效率 "+(Number(p.metrics.efficiency)*100).toFixed(2)+"%":"已核算"}</td>
 </tr>)}</tbody></table></div>
 </div>
 </div>
}
