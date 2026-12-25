/* Molas: animam do valor ATUAL, com a velocidade atual, e podem ser agarradas e revertidas a qualquer hora (APPLE.md 3, 4 e 5). */
let CALMO=false;
const poucoMovimento=matchMedia('(prefers-reduced-motion: reduce)');
const reduz=()=>CALMO||poucoMovimento.matches;
class Mola{
  constructor(v,fn){this.x=this.alvo=v;this.v=0;this.fn=fn||(()=>{});this.raf=0}
  /* resposta em segundos; amort 1 = sem balanco (so usar menos quando houve impulso do dedo). sempre: anima mesmo com movimento reduzido (quem chama so muda a opacidade) */
  ir(alvo,{v,resposta=.35,amort=1,sempre=false}={}){
    this.alvo=alvo;if(v!==undefined)this.v=v;
    this.w=2*Math.PI/resposta;this.z=amort;
    if(this.fim){const f=this.fim;this.fim=null;f(false)}
    if(reduz()&&!sempre){this.pular(alvo);return Promise.resolve(true)}
    const p=new Promise(r=>{this.fim=r});
    if(!this.raf){this.t=performance.now();this.raf=requestAnimationFrame(t=>this.passo(t))}
    return p}
  passo(t){
    let dt=Math.min(.064,Math.max(0,(t-this.t)/1000));this.t=t;
    while(dt>0){const h=Math.min(dt,1/240);this.v+=(-this.w*this.w*(this.x-this.alvo)-2*this.z*this.w*this.v)*h;this.x+=this.v*h;dt-=h}
    const e=Math.max(1,Math.abs(this.alvo));
    if(Math.abs(this.x-this.alvo)<.001*e&&Math.abs(this.v)<.02*e){const f=this.fim;this.fim=null;this.pular(this.alvo);if(f)f(true);return}
    this.fn(this.x);this.raf=requestAnimationFrame(q=>this.passo(q))}
  parar(){cancelAnimationFrame(this.raf);this.raf=0;const f=this.fim;this.fim=null;if(f)f(false)}
  pular(v){this.parar();this.x=this.alvo=v;this.v=0;this.fn(v)}}
const projeta=(v,d=.998)=>v/1000*d/(1-d);                                  // onde o impulso ia parar (APPLE.md 6)
const elastico=(passou,tam)=>passou*tam*.55/(tam+.55*Math.abs(passou));    // borda macia (APPLE.md 9)
class Rastro{                                                              // velocidade do dedo nos ultimos 100 ms
  constructor(){this.p=[]}
  poe(x){const t=performance.now();this.p.push([x,t]);while(this.p.length>2&&t-this.p[0][1]>100)this.p.shift()}
  vel(){const t=performance.now(),a=this.p[0],b=this.p[this.p.length-1];return!a||t-b[1]>80||b[1]===a[1]?0:(b[0]-a[0])/(b[1]-a[1])*1000}}
