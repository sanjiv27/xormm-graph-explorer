"use strict";
const $ = id => document.getElementById(id);
const paths = {
  moon:"M20 14a8.5 8.5 0 0 1-10-10 9 9 0 1 0 10 10Z",
  sun:"M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5",
  tick:"M4 12l5 5L20 6",
  upRight:"M6 18 18 6M6 6h12v12",
  network:"M4 6h16M4 12h16M4 18h16",
  layers:"m2 7 10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5",
  repeat:"M20 11a8 8 0 0 0-14-5L3 9m0-6v6h6 M4 13a8 8 0 0 0 14 5l3-3m0 6v-6h-6",
  down:"m6 9 6 6 6-6",
  expand:"M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6",
  focus:"M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5 M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  plus:"M5 12h14M12 5v14",minus:"M5 12h14",close:"M6 6l12 12M6 18 18 6",
  send:"M2 10 22 2 14 22 10 14zM10 14 22 2",
  bytes:"M3 15v5h18v-5M12 3v12m-5-5 5 5 5-5",
};
function icon(key) {
  return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+paths[key]+'"/></svg>';
}
document.querySelectorAll('i[data-icon]').forEach(i=>i.innerHTML=icon(i.dataset.icon));
const num=n=>n.toLocaleString("en-US");
const item=(label,value,key)=>'<div class="item"><i>'+icon(key)+'</i>'+label+'<strong>'+value+'</strong></div>';
let network, run, comparing=false, request=0;
let zoom=1, tx=0, ty=0, drag;
const source=()=>$("source").value;
const padded=()=>$("pad").checked;
function changeGraph() {
  network=data.networks[$("network").value];
  $("graphName").textContent=network.title;
  const nodes=Object.keys(network.layout).sort();
  const previous=source();
  $("source").replaceChildren(...nodes.map(v=>new Option(v,v)));
  $("source").value=nodes.includes(previous)?previous:"D";
  $("scale").textContent=nodes.length+" nodes · "+network.edges.length+" edges";
  resetView();
  load();
}
function selectNode(v){
  $("source").value=v;
  load();
}
async function load(){
  const seq=++request, name=$("network").value, v=source(), pad=Number(padded());
  comparing=false;
  $("failure").hidden=true;
  $("verified").hidden=true;
  $("compare").disabled=true;
  try {
    let result;
    if(data.replay) result=network.runs[v+pad];
    else {
      const resp=await fetch("/query?"+new URLSearchParams({graph:name,source:v,padded:pad}));
      if(!resp.ok) throw Error("Query failed");
      result=await resp.json();
    }
    if(seq!==request) return;
    run=result;
    drawGraph();
    renderResults();
    renderTrace();
    highlight();
    $("verified").hidden=false;
    $("compare").disabled=false;
  } catch(err) {
    if(seq!==request) return;
    ["sets","cost","graph","rows","hint","explain","padNote","route"].forEach(id=>$(id).replaceChildren());
    $("failure").textContent="Could not load this query. Check the Python app and select a source again.";
    $("failure").hidden=false;
    console.error(err);
  }
}
function drawGraph(){
  const {direct,answer}=run.first, pos=network.layout;
  const role=v=>v===source()?"origin":direct.includes(v)?"direct":answer.includes(v)?"second":"other";
  const edges=network.edges.map(([a,b])=>{
    const roles=[role(a),role(b)];
    const cls=roles.includes("origin")?"first":roles.includes("direct")&&roles.includes("second")?"next":"";
    return '<line data-edge="'+a+b+'" class="edge '+cls+'" x1="'+pos[a][0]+'" y1="'+pos[a][1]+'" x2="'+pos[b][0]+'" y2="'+pos[b][1]+'"/>';
  });
  const nodes=Object.entries(pos).map(([v,[x,y]])=>{
    const active=v===source();
    return '<g class="node '+role(v)+'" data-v="'+v+'" role="button" tabindex="0" aria-label="Use '+v+' as source" aria-pressed="'+active+'" transform="translate('+x+' '+y+')">'+
      (active?'<circle class="halo" r="38"/>':'')+'<circle class="core" r="'+(active?28:23)+'"/><text y="1">'+v+'</text></g>';
  });
  $("graph").innerHTML='<g id="map">'+edges.join("")+nodes.join("")+'</g>';
  transform();
}
function transform(){
  tx=Math.max(-370*zoom,Math.min(370*zoom,tx));
  ty=Math.max(-195*zoom,Math.min(195*zoom,ty));
  $("map")?.setAttribute("transform","translate("+(378+tx)+" "+(209+ty)+") scale("+zoom+") translate(-378 -209)");
  $("minus").disabled=zoom<=.6;
  $("plus").disabled=zoom>=2.6;
  $("graph").style.touchAction=zoom>1?"none":"pan-y";
}
function resetView(){zoom=1;tx=ty=0;transform()}
$("plus").onclick=()=>{zoom=Math.min(2.6,zoom*1.25);transform()};
$("minus").onclick=()=>{zoom=Math.max(.6,zoom/1.25);transform()};
$("fit").onclick=resetView;
const svg=$("graph");
svg.onpointerdown=e=>{
  if(e.button!==0) return;
  drag={x:e.clientX,y:e.clientY,tx,ty,v:e.target.closest(".node")?.dataset.v};
  svg.setPointerCapture(e.pointerId);
};
svg.onpointermove=e=>{
  if(!drag) return;
  const dx=e.clientX-drag.x, dy=e.clientY-drag.y;
  if(!drag.moved&&Math.hypot(dx,dy)<5) return;
  drag.moved=true;
  const scale=svg.getScreenCTM().a;
  tx=drag.tx+dx/scale; ty=drag.ty+dy/scale; transform();
};
svg.onpointerup=()=>{if(drag?.v&&!drag.moved)selectNode(drag.v);drag=null};
svg.onpointercancel=()=>drag=null;
svg.onkeydown=e=>{
  if(["Enter"," "].includes(e.key)&&e.target.dataset.v){
    e.preventDefault();
    const v=e.target.dataset.v;
    selectNode(v);
    $("source").focus();
  }
};
// Highlight one shortest route in the client's graph without issuing another query.
function highlight(v){
  if(!run) return;
  const start=source();
  const connected=(a,b)=>network.edges.includes(a+b)||network.edges.includes(b+a);
  let route=[], caption="Hover over a node to see its path";
  if(v===start){
    caption=start+" is the starting point";
  }else if(v){
    if(connected(start,v)) route=[start,v];
    else if(run.first.answer.includes(v)){
      const via=run.first.direct.find(b=>connected(b,v));
      route=[start,via,v];
    }
    caption=route.length?route.join(" → "):v+" is more than two hops away";
  }
  $("route").textContent=caption;
  $("route").classList.toggle("active",!!v);
  document.querySelectorAll(".node,.tag").forEach(node=>{
    const active=route.includes(node.dataset.v);
    node.classList.toggle("lit",node.dataset.v===v);
    node.classList.toggle("dim",route.length>0&&!active);
  });
  document.querySelectorAll(".edge").forEach(edge=>{
    const [a,b]=edge.dataset.edge;
    const onPath=route.some((from,i)=>from===a&&route[i+1]===b||from===b&&route[i+1]===a);
    edge.classList.toggle("dim",route.length>0&&!onPath);
    edge.classList.toggle("lit",onPath);
  });
}
for(const root of [svg,$("sets")]){
  for(const event of ["pointerover","focusin"]){
    root.addEventListener(event,e=>{
      const v=e.target.closest("[data-v]")?.dataset.v;
      if(v&&!drag) highlight(v);
    });
  }
  for(const event of ["pointerout","focusout"]){
    root.addEventListener(event,e=>{
      if(e.target.closest("[data-v]")) highlight();
    });
  }
}
function expand(){
  const large=$("panel").classList.toggle("large");
  $("expand").innerHTML="<i>"+icon(large?"close":"expand")+"</i>";
  $("expand").title=large?"Close expanded graph":"Expand graph";
  $("expand").setAttribute("aria-label",$("expand").title);
}
$("expand").onclick=expand;
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&$("panel").classList.contains("large"))expand()});
function renderResults(){
  const {direct,answer,rounds}=run.first;
  function group(label,values,cls){
    return '<div><div class="setTitle">'+label+' <small>'+values.length+'</small></div><div class="tags">'+
      (values.map(v=>'<button title="Use '+v+' as source" class="tag '+cls+'" data-v="'+v+'">'+v+'</button>').join("")||'<span class="empty">No matches</span>')+'</div></div>';
  }
  $("sets").innerHTML=group("Direct neighbors",direct,"direct")+group("Exactly two hops away",answer,"second");
  const extra=rounds[1].tokens.length-direct.length;
  $("padNote").textContent=!padded()?"One token goes out for each friend.":extra?
    extra+" random "+(extra===1?"token brings":"tokens bring")+" the second round to "+network.limit+" tokens.":
    source()+" already has "+network.limit+" friends. No extra tokens are needed.";
  const blocks=rounds[0].blocks+rounds[1].blocks;
  $("cost").innerHTML=item("Tokens sent",rounds[0].tokens.length+rounds[1].tokens.length,"send")+
    item("Blocks returned",blocks,"layers")+item("Response size",num(blocks*data.width)+" B","bytes");
}
$("sets").onclick=e=>{if(e.target.dataset.v)selectNode(e.target.dataset.v)};
function renderTrace(){
  const {first,repeat,common,overlap}=run;
  const row=(name,r,indices=[])=>'<tr><td>'+name+'</td><td>'+
    r.tokens.map((t,i)=>'<code class="'+(indices.includes(i)?"shared":"")+'">'+t+'</code>').join("")+
    '</td><td>'+r.reads+'</td><td>'+r.blocks+'</td><td>'+num(r.blocks*data.width)+' B</td></tr>';
  $("rows").innerHTML=comparing?
    row("Run 1 · Round 2",first.rounds[1],common[0])+row("Run 2 · Round 2",repeat.rounds[1],common[1]):
    row("Round 1",first.rounds[0])+row("Round 2",first.rounds[1]);
  $("compare").querySelector("span").textContent=comparing?"Back to rounds":"Compare runs";
  $("compare").setAttribute("aria-pressed",comparing);
  $("traceMode").textContent=comparing?"Second round only":"Maximum degree "+network.limit;
  $("explain").hidden=!comparing;
  $("hint").hidden=comparing;
  const count=overlap===1?"1 token repeats.":overlap+" tokens repeat.";
  $("explain").innerHTML="<strong>"+count+"</strong> "+(padded()?
    "The server can count "+source()+"’s friends by matching the tokens that appear in both second rounds.":
    "With padding off, the second round already gives away the number of friends.");
  $("hint").textContent="Each block is "+data.width+" bytes. The server reads three cells to produce it.";
}
function compare(){
  comparing=!comparing;
  renderTrace();
  const target=$("trace");
  target.scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth",block:"nearest"});
}
$("compare").onclick=compare;
$("network").onchange=changeGraph;
$("source").onchange=$("pad").onchange=load;
function renderBench(){
  const b=data.benchmark, fraction=b.table_bytes/b.padded_bytes;
  const bar=(label,n,cls)=>'<div class="line">'+label+'<strong>'+(n/1e6).toFixed(2)+' MB</strong></div><div><span class="'+cls+'" style="width:'+100*n/b.padded_bytes+'%"></span></div>';
  const card=(title,body)=>'<section class="card"><div class="head"><h2>'+title+'</h2></div>'+body+'</section>';
  const storage='<div class="body"><p>'+num(b.m)+' vertices · '+num(b.n/2)+' edges · Max degree '+num(b.limit)+'</p><div class="bars">'+
    bar("XorMM",b.table_bytes,"second")+bar("Padded lists",b.padded_bytes,"origin")+'</div><p>The index uses '+((1-fraction)*100).toFixed(2)+'% less space than the calculated padded baseline at '+data.width+' bytes per block.</p></div>';
  const times='<div class="body">'+item("Index setup",(b.setup/1000).toFixed(2)+" s","layers")+item("One hop",b.one.toFixed(2)+" ms","network")+
    item("Padded two hops",(b.two/1000).toFixed(2)+" s","network")+'<p>'+num(b.checks[0])+' one-hop checks and '+b.checks[1]+' sampled two-hop checks. '+b.mismatches+' mismatches. Timing excludes the network.</p></div>';
  const table='<div class="scroll"><table><thead><tr><th>Max degree</th><th>One hop</th><th>Two hops</th><th>Two-hop response</th></tr></thead><tbody>'+
    data.costs.map(([d,a,b])=>'<tr><td>'+d+'</td><td>'+a.toFixed(3)+' ms</td><td>'+b.toFixed(3)+' ms</td><td>'+num(d*(1+d)*data.width)+' B</td></tr>').join("")+
    '</tbody></table></div><div class="foot">Median of 25 queries per size on synthetic graphs with 128 edges and 256 vertices. Padded responses contain ℓ + ℓ² blocks for maximum degree ℓ.</div>';
  $("benchContent").innerHTML='<div class="columns">'+card("Facebook storage",storage)+card("Facebook median times",times)+'</div>'+card("Query cost by maximum degree",table);
}
function view(bench){
  $("explore").setAttribute("aria-pressed",!bench);
  $("metrics").setAttribute("aria-pressed",bench);
  $("bench").hidden=!bench;
  $("explorer").hidden=bench;
  document.title="XorMM · "+(bench?"Benchmarks":"Graph explorer");
}
$("explore").onclick=()=>view(false);
$("metrics").onclick=()=>view(true);
$("help").onclick=()=>$("guide").showModal();
$("close").onclick=()=>$("guide").close();
function syncTheme(){
  const dark=document.documentElement.dataset.theme==="dark";
  $("theme").innerHTML="<i>"+icon(dark?"sun":"moon")+"</i>";
  $("theme").setAttribute("aria-pressed",dark);
  $("theme").title=dark?"Switch to light mode":"Switch to dark mode";
}
$("theme").onclick=()=>{
  const root=document.documentElement;
  root.dataset.theme=root.dataset.theme==="dark"?"light":"dark";
  try { localStorage.setItem("xormm-theme",root.dataset.theme); } catch {}
  syncTheme();
};
syncTheme();
$("sourceInfo").textContent=data.replay?
  "This file replays paired Python searches for each graph, source and padding setting. Use python3 app.py for fresh queries.":
  "Each selection runs two fresh searches in Python. Compare runs shows the second round from each search.";
for(const [key,n] of Object.entries(data.networks)) $("network").add(new Option(key==="swap"?"Swap A and D":n.title,key));
renderBench();
changeGraph();
