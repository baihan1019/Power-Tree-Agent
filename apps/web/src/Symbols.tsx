import { useState } from "react";

type Pin = {
  endpoint:string; name:string; net:string; side:"left"|"right";
  x:number; y:number; endX:number|null;
};
type Part = {
  ref:string; cx:number; cy:number; pins:Pin[];
  body:{x:number; y:number; width:number; height:number};
};
export type Layout = {selectionId:string; parts:Part[]};
const colors:Record<string,string> = {
  VIN:"#946100", VOUT:"#00635a", GND:"#455565", N_BUCK_SW:"#b33f11",
  N_BUCK_BOOT:"#174db1", N_BUCK_FB:"#81305d", N_BUCK_FB_MID:"#653d99", NC:"#59636d"
};
const short=(net:string)=>net.replace("N_BUCK_","");

export function Symbols({layout}:{layout:Layout}){
  const [net,focus]=useState("");
  const pins=layout.parts.flatMap(part=>part.pins);
  const active=pins.filter(p=>p.net===net);
  return <div className="symbols">
    <div className="pinFilter" role="group" aria-label="按网络追踪">
      {["",...Object.keys(colors)].map(n=><button key={n} aria-pressed={net===n}
        style={{borderBottomColor:colors[n]}} onClick={()=>focus(n)}>{short(n)||"全部网络"}</button>)}
      <span aria-live="polite">{net?active.map(p=>p.endpoint).join(" · "):"8 种符号 · 26 个引脚"}</span>
    </div>
    <svg viewBox="0 0 810 345" role="img" aria-label="库符号本体包围盒与引脚引出示意">
      <path d="M270 0V345 M540 0V345" stroke="#dddcd3" strokeDasharray="2 3"/>
      {layout.parts.map(({ref,cx,cy,body,pins})=>{
        const selected=!net||pins.some(p=>p.net===net);
        return <g key={ref} opacity={selected?1:0.35}>
          <text x={cx} y={cy-(ref==="U1"?28:17)} textAnchor="middle" fontWeight="bold">{ref}</text>
          <rect {...body} rx={1} fill="#e7effd" stroke="#455565" strokeWidth={0.7}/>
          {pins.map(p=>{
            const left=p.side==="left", dir=left?-1:1;
            const color=colors[p.net], end=p.endX??p.x;
            return <g key={p.endpoint} stroke={color} fill={color} opacity={net&&net!==p.net?0.35:1}>
              <title>{p.endpoint} · {p.name} · {p.net}</title>
              <line x1={left?body.x:body.x+body.width} x2={end} y1={p.y} y2={p.y}/>
              {p.endX===null?<path d={`M${end-2} ${p.y-2}l4 4m-4 0l4 -4`}/>:<circle cx={p.x} cy={p.y} r={1.65}/>}
              <text stroke="none" x={end+dir*4} y={p.y+2.4} textAnchor={left?"end":"start"}>{short(p.net)}</text>
              <text stroke="none" fontSize={6} x={p.x-dir*5} y={p.y-2} textAnchor="middle">{p.endpoint.split(".")[1]}</text>
            </g>
          })}
        </g>
      })}
    </svg>
    <p>浅蓝框为库符号本体范围，圆点为接线端，叉号为留空。相同标签表示预期同网。采用库内相对坐标，未标定原理图单位或验证实际布线。</p>
  </div>
}
