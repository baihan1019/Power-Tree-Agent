import {Symbols,type Layout} from "./Symbols";
import {Bench,type PadData,type BenchData} from "./Bench";
import {useState} from "react";
import {Dialog} from "radix-ui";
import {AgGridReact} from "ag-grid-react";
import {AllCommunityModule,ModuleRegistry,type ColDef} from "ag-grid-community";
import type {components} from "./generated/api";
import "./bom.css";
ModuleRegistry.registerModules([AllCommunityModule]);
type Q=components["schemas"]["Q"];
type Row={role:string;refdes:string;manufacturer:string;mpn:string;lcscId:string;package:string;nominal:Q|null;tolerance:string|null;stock:string;mapping:string;source:string;tiers:{minQty:number;unitPrice:string}[];expiresAt:string|null;total:number};
type Audit={series:boolean;dcVerdict:string;worst:string;limit:string;lowV:string;highV:string;remainingV:string;symmetricRippleCeilingVpp:string;banks:Record<string,{strictMinF:string;retentionMin:string}>};
type Projection={selectionId:string;instances:{refdes:string;mpn:string;role:string}[];nets:{name:string;scope:string;class:string;endpoints:string[]}[];nc:string[]};
type Report={layoutStudy:Layout|null;connectivity:{projection:Projection|null;error:string|null};bench:BenchData;padAudit:PadData;landPattern:{dimensions:{rowSpacing:{actual:string[];reference:string}}};audit?:Audit;rows:Row[];bom:{selectionId:string;electrical:string;issues:{code:string}[]};rejections:{selectionId?:string;codes?:string[];feedback?:Record<string,string>;reasons?:string[];fbError?:string;lcscId?:string;reason?:string}[];csv:string;capturedAt:string};
export default function Bom({design,show}:{design:components["schemas"]["DesignInput"];show:(x:Q|null)=>string}){
 const [tab,switchTab]=useState<"bom"|"bench"|"net">("bom");
 const bench=tab==="bench";
 const [report,setReport]=useState<Report>(),[error,setError]=useState(""),[active,pick]=useState<Row>();
 async function load(){
 setError("");
 try{
 const token=(await (await fetch("/api/v1/session")).json()).token;
 const r=await fetch("/api/v1/buck/bom",{method:"POST",headers:{"content-type":"application/json","x-pt-token":token,"idempotency-key":crypto.randomUUID()},body:JSON.stringify(design)});
 const x=await r.json();
 if(!r.ok)throw Error(x.message);
 setReport(x);pick(x.rows[0]);
 }catch(e){setError(String(e))}
 }
 const columns:ColDef<Row>[]=[
 {field:"refdes",headerName:"位号",width:82,pinned:"left"},{field:"role",headerName:"用途",width:92},
 {field:"nominal",headerName:"标称",width:110,valueFormatter:p=>show(p.value)},{field:"tolerance",headerName:"公差",width:82,valueFormatter:p=>p.value?show({value:p.value,unit:"1"}):"—"},
 {field:"lcscId",headerName:"立创编号",width:119,cellStyle:{color:"#174db1",fontFamily:"Consolas"}},
 {field:"manufacturer",headerName:"品牌",width:122},{field:"mpn",headerName:"订货型号",minWidth:185,flex:1},
 {field:"package",headerName:"封装",width:100},{field:"total",headerName:"同料总数",width:105},
 {field:"stock",headerName:"库存",width:90,valueFormatter:p=>p.value==="UNKNOWN"?"未知":p.value},
 {field:"mapping",headerName:"库匹配",width:100,valueFormatter:p=>p.value==="VERIFIED"?"唯一":"待核对"}];
 function download(x:Report){
 const a=document.createElement("a");
 a.href=URL.createObjectURL(new Blob([x.csv],{type:"text/csv;charset=utf-8"}));
 a.download="DRAFT-"+x.bom.selectionId+".csv";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
 }
 return <Dialog.Root onOpenChange={v=>{if(v&&!report)void load()}}>
 <Dialog.Trigger className="bomTrigger">查看物料复算</Dialog.Trigger>
 <Dialog.Portal><Dialog.Overlay className="overlay"/><Dialog.Content className="bomView">
 <Dialog.Close style={{float:"right"}}>关闭</Dialog.Close>
 <Dialog.Title>候选物料 · BOM 草稿</Dialog.Title>
 <Dialog.Description>只读校核 · 不可采购或落图。库记录唯一匹配仍需核对原厂封装尺寸。</Dialog.Description>
 {error?<p role="alert">当前快照无法组成完整候选组，未自动换料。{error}</p>:!report?<p>正在逐项复算…</p>:<>
 <div className="bomStrip"><strong>{report.bom.electrical==="FAIL"?"电气未通过":"待补证据"}</strong><span>{report.rows.length} 个位号</span><span>离线快照 {report.capturedAt.slice(0,10)}</span><button onClick={()=>switchTab(bench?"bom":"bench")}>{bench?"返回物料表":"封装与工况核验"}</button><button style={{marginLeft:0}} onClick={()=>switchTab(tab==="net"?"bom":"net")}>{tab==="net"?"返回物料表":"引脚与网络"}</button><button style={{marginLeft:0}} onClick={()=>download(report)}>导出草稿 CSV</button></div>
 {tab==="net"?<Network report={report} selected={active} select={ref=>pick(report.rows.find(x=>x.refdes===ref))}/>:bench?<Bench initial={report.bench} pads={report.padAudit} design={design}/>:<>
 {report.audit&&<div className="review">
 <div><strong>静态反馈 · {report.audit.dcVerdict==="PASS"?"算式通过":"超限"}</strong>　{show({value:report.audit.worst,unit:"1"})} / {show({value:report.audit.limit,unit:"1"})}　·　{show({value:report.audit.lowV,unit:"V"})} – {show({value:report.audit.highV,unit:"V"})}　·　基准测试条件 12 V</div>
 {report.audit.series&&<div>R1 与 R3 串联为上臂，R2 为下臂。C2、C5 并联，C4、C6 跨接整个上臂。</div>}
 <div>U1 焊盘排距　库内 {Number(report.landPattern.dimensions.rowSpacing.actual[0]).toFixed(3)} mm　·　TI 示例 {report.landPattern.dimensions.rowSpacing.reference} mm　·　需复核</div>
 <div>有效容量待核实　{Object.entries(report.audit.banks).map(([k,v])=><span key={k}>{k} &gt; {show({value:v.strictMinF,unit:"F"})}　</span>)}　线性调整率、轻载与环路待验证</div>
 </div>}
 <div style={{height:410}}><AgGridReact<Row> rowData={report.rows} columnDefs={columns} rowHeight={32} headerHeight={42} onRowClicked={e=>pick(e.data)} defaultColDef={{sortable:true,resizable:true,filter:true}} /></div>
 {active&&<p><strong>{active.refdes} · {active.mpn}</strong>　{active.tiers.map(t=>t.minQty+" 件起 "+t.unitPrice).join(" / ")||"无授权报价"}　{active.expiresAt||"库存时效未知"}　<a target="_blank" rel="noreferrer" href={active.source}>资料链接 ↗</a></p>}
 <h4>候选组合与反馈误差</h4>
 {report.rejections.filter(x=>x.codes).map(x=><details key={x.selectionId}><summary>{report.bom.selectionId===x.selectionId?"当前诊断组":"备选组"}　{[x.feedback?.Rtop,x.feedback?.Rtrim,x.feedback?.Rbottom].filter(Boolean).join(" / ")}　{show(x.fbError?{unit:"1",value:x.fbError}:null)}</summary><p>{x.reasons?.join(" · ")}</p></details>)}
 <p>系列表未列出 K 档，暂不采用 C54157512。库未命中　{report.rejections.filter(x=>x.reason==="UNMATCHED").map(x=>x.lcscId).join(" · ")||"无"}</p>
 </>}
 </>}
 </Dialog.Content></Dialog.Portal></Dialog.Root>
}

function Network({report,selected,select}:{report:Report;selected?:Row;select:(ref:string)=>void}){
 const [drawing,draw]=useState(false);
 const {projection:data,error}=report.connectivity;
 if(!data||data.selectionId!==report.bom.selectionId)return <p role="alert">当前物料组缺少匹配的网络基准，已停止展开。{error}</p>;
 function save(data:Projection){
   const link=document.createElement("a");
   link.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
   link.download="DIAGNOSTIC-"+data.selectionId+".json";
   link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
 }
 const rows=[...data.nets,{name:"NC",class:"NC",scope:"NC",endpoints:data.nc}];
 const descriptions:Record<string,string>={VIN:"输入",VOUT:"输出",GND:"共地",N_BUCK_SW:"开关节点",N_BUCK_BOOT:"自举",N_BUCK_FB:"反馈采样",N_BUCK_FB_MID:"上臂串联点",NC:"EN 留空"};
 return <div role="region" className="netAudit" aria-label="引脚网络诊断">
 <button style={{float:"right"}} onClick={()=>save(data)}>导出诊断 JSON</button>
 <button style={{float:"right",marginRight:10}} onClick={()=>draw(!drawing)}>{drawing?"返回网络表":"符号布局"}</button>
 <h4>模板连通性 · {data.instances.length} 个器件 / {data.nets.length} 条网络</h4>
 {drawing?(report.layoutStudy?.selectionId===data.selectionId?<Symbols layout={report.layoutStudy}/>:<p role="alert">符号快照或几何检查未通过，已阻止预览。</p>):<>
 <p>基于离线库与候选模板，未回读实际原理图。点击任意引脚，定位同一器件的全部引脚。</p>
 <div className="netChoice"><strong>{selected?.refdes}　{selected?.role}</strong>　{selected?.mpn}　·　{selected?.lcscId}</div>
 {rows.map(row=><div className="netRow" key={row.name}>
 <strong data-kind={row.class}>{row.name}</strong><span>{descriptions[row.name]}</span>
 <div>{row.endpoints.map(pin=>{
 const ref=pin.split(".")[0];
 return <button key={pin} aria-pressed={selected?.refdes===ref} onClick={()=>select(ref)}>{pin}</button>
 })}</div></div>)}
 </>}
 </div>
}
