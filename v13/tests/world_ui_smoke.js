// Lightweight DOM mock for pure client interaction regression. No browser render/layout claim.
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const root=path.resolve(__dirname,'..'),result=JSON.parse(fs.readFileSync(path.join(root,'research_runs/v13/results.json')));
class E{constructor(tag){this.tag=tag;this.children=[];this.style={};this.value='';this.textContent='';this.hidden=false;this.clientWidth=1000;}append(...c){this.children.push(...c)}replaceChildren(...c){this.children=c}setAttribute(k,v){this[k]=v}getContext(){return {scale(){},beginPath(){},moveTo(){},lineTo(){},stroke(){},fillText(){}}}}
const ids=['content','status','stats','horizon','capital','cost','netdate','bars','heat','alloc','curve','legend','scenarioArea','weights','cashInfo','scenarioMetrics','folds','audit'];const els=Object.fromEntries(ids.map(x=>[x,new E(x)]));els.horizon.value='20';els.capital.value='10000';els.cost.value='base';
const ctx={document:{getElementById:k=>els[k],createElement:t=>new E(t)},window:{addEventListener(){}},devicePixelRatio:1,fetch:async()=>({json:async()=>({available:true,result})}),console};
const src=fs.readFileSync(path.join(root,'web/world.html'),'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
vm.runInNewContext(src,ctx);
function dump(e){return JSON.stringify(e,(k,v)=>typeof v==='function'?undefined:v)}
setTimeout(()=>{
 assert.equal(els.stats.children.length,4);assert.equal(els.alloc.children.length,7);assert.equal(els.bars.children.length,6);assert.equal(els.heat.children.length,169);
 let v=dump(els.bars);els.horizon.value='60';els.horizon.onchange();assert.notEqual(dump(els.bars),v);
 v=dump(els.alloc);els.capital.value='5000';els.cost.value='stress';els.cost.onchange();assert.notEqual(dump(els.alloc),v);
 v=dump(els.heat);els.netdate.value='10';els.netdate.onchange();assert.notEqual(dump(els.heat),v);
 v=dump(els.scenarioMetrics);let input=els.weights.children[0].children[1];input.value='0';input.oninput();assert.notEqual(dump(els.scenarioMetrics),v);
 input.value='100';input.oninput();assert.equal(input.value,20);assert(els.cashInfo.textContent.includes('0.00%'));
 console.log('UI logic smoke PASS: saved JSON, 6 model rows, 7 allocation rows, network selection, scenario inputs, weight normalization. DOM mock only; no visual rendering.');
},30);
