/* ---------- o que todas as telas usam: elementos, icones, nomes, servidor, avisos */
const $=(s,e=document)=>e.querySelector(s),$$=(s,e=document)=>[...e.querySelectorAll(s)];
function el(tag,props,...kids){const e=document.createElement(tag);for(const[k,v]of Object.entries(props||{})){if(k==='class')e.className=v;else if(k.startsWith('on'))e.addEventListener(k.slice(2),v);else if(v!==false&&v!=null)e.setAttribute(k,v===true?'':v)}for(const c of kids.flat()){if(c==null||c===false)continue;e.append(typeof c==='object'?c:String(c))}return e}
const ICO={
  filme:'<rect x="3.500" y="5" width="17" height="14" rx="2.600"/><path d="M8 5v14M16 5v14M3.500 9.700H8M3.500 14.300H8M16 9.700h4.500M16 14.300h4.500"/>',
  serie:'<rect x="3.500" y="4.800" width="17" height="11.700" rx="2.600"/><path d="M8.300 20h7.400"/>',
  jogo:'<path d="M8.200 7h7.600a4.700 4.700 0 0 1 4.600 3.800l.9 4.500a2.500 2.500 0 0 1-4.400 2.100L15 15.200H9l-1.900 2.200a2.500 2.500 0 0 1-4.400-2.100l.9-4.500A4.700 4.700 0 0 1 8.200 7z"/><path d="M8.300 9.600v3M6.800 11.100h3"/><path d="M15.200 10h.01M17 12.200h.01" stroke-width="2.400"/>',
  album:'<circle cx="12" cy="12" r="8.500"/><circle cx="12" cy="12" r="2.600"/><path d="M12 6.500a5.500 5.500 0 0 1 5.500 5.500"/>',
  livro:'<path d="M12 6.900C10.200 5.700 7.500 5 3.800 5v13c3.700 0 6.400.7 8.200 1.900 1.800-1.200 4.500-1.900 8.200-1.900V5c-3.700 0-6.400.7-8.200 1.900zM12 6.900v13"/>',
  audiolivro:'<path d="M4 16.500V13a8 8 0 0 1 16 0v3.500"/><rect x="3.500" y="13.800" width="4.200" height="6.200" rx="1.800"/><rect x="16.300" y="13.800" width="4.200" height="6.200" rx="1.800"/>',
  podcast:'<rect x="9" y="3.500" width="6" height="11" rx="3"/><path d="M5.500 11.500a6.500 6.500 0 0 0 13 0M12 18v2.800"/>',
  fila:'<path d="M7 4.300h10v15.200l-5-4-5 4z"/>',andamento:'<path d="M8 5.500v13l10.500-6.500z"/>',pausado:'<path d="M9 6v12M15 6v12"/>',terminado:'<path d="M5 12.500l4.500 4.500L19 7.500"/>',abandonado:'<path d="M6.500 6.500l11 11M17.500 6.500l-11 11"/>',
  x:'<path d="M6.500 6.500l11 11M17.500 6.500l-11 11"/>',mais:'<path d="M12 5v14M5 12h14"/>',certo:'<path d="M5 12.500l4.500 4.500L19 7.500"/>',esq:'<path d="M14.500 5.500L8 12l6.500 6.500"/>',dir:'<path d="M9.500 5.500L16 12l-6.500 6.500"/>',
  busca:'<circle cx="10.500" cy="10.500" r="6.200"/><path d="M15.200 15.200L20 20"/>',filtro:'<path d="M4 7h16M7 12h10M10 17h4"/>',ordem:'<path d="M8 5v14M4.800 15.800L8 19l3.200-3.200M16 19V5M12.800 8.200L16 5l3.200 3.200"/>',
  lista:'<path d="M9 6.500h11M9 12h11M9 17.500h11"/><path d="M4.500 6.500h.01M4.500 12h.01M4.500 17.500h.01" stroke-width="2.600"/>',galeria:'<rect x="4" y="4" width="6.800" height="6.800" rx="1.700"/><rect x="13.200" y="4" width="6.800" height="6.800" rx="1.700"/><rect x="4" y="13.200" width="6.800" height="6.800" rx="1.700"/><rect x="13.200" y="13.200" width="6.800" height="6.800" rx="1.700"/>',
  estrela:'<path d="M12 3.800l2.500 5.200 5.700.8-4.100 4 1 5.700-5.100-2.700-5.100 2.700 1-5.700-4.100-4 5.700-.8z"/>',repete:'<path d="M19.500 12a7.500 7.500 0 1 1-2.400-5.500M17.600 3v4.200h-4.200"/>',
  resumo:'<path d="M5.500 19v-6M12 19V5M18.500 19v-9"/>',ajustes:'<path d="M4 7.500h9M18 7.500h2M4 16.500h2M11 16.500h9"/><circle cx="15.500" cy="7.500" r="2.500"/><circle cx="8.500" cy="16.500" r="2.500"/>',
  camera:'<path d="M4 8.700A1.700 1.700 0 0 1 5.700 7h2.200l1.300-2h5.600l1.300 2h2.200A1.700 1.700 0 0 1 20 8.700v8.600a1.700 1.700 0 0 1-1.700 1.700H5.700A1.700 1.700 0 0 1 4 17.300z"/><circle cx="12" cy="12.800" r="3.400"/>',
  lixeira:'<path d="M4.500 7h15M9.500 7V4.500h5V7M6.500 7l.8 12.500h9.400L17.500 7M10.300 10.500v5.500M13.700 10.500v5.500"/>',plat:'<rect x="3.500" y="8" width="17" height="12" rx="2.600"/><path d="M6.500 4.800h11M10.500 11.500v5l4-2.500z"/>',regua:'<rect x="3" y="8.500" width="18" height="7.500" rx="1.800"/><path d="M7 8.500v3M11 8.500v4M15 8.500v3M19 8.500"/>',
  caixa:'<path d="M4.500 8.500h15v9.800a1.700 1.700 0 0 1-1.700 1.700H6.200a1.700 1.700 0 0 1-1.700-1.700zM3.500 4.500h17v4h-17zM10 12.300h4"/>',planilha:'<rect x="4" y="4" width="16" height="16" rx="2.600"/><path d="M4 9.500h16M4 14.700h16M10 9.500V20"/>',baixa:'<path d="M12 4.500v11M7.500 11.300l4.500 4.500 4.500-4.500M5 19.500h14"/>',celular:'<rect x="7" y="3" width="10" height="18" rx="2.600"/><path d="M11 18h2"/>',volta:'<path d="M8.500 4.500L4.500 8.500l4 4M4.500 8.500h9.300a5.500 5.500 0 0 1 0 11H9"/>'};
function ic(n){const s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('viewBox','0 0 24 24');s.setAttribute('class','ic');s.setAttribute('aria-hidden','true');s.innerHTML=ICO[n];return s}   // so desenhos daqui, nunca texto de fora
for(const i of $$('[data-ic]')){const s=ic(i.dataset.ic);if(i.className)s.classList.add(...i.classList);i.replaceWith(s)}

const TIPOS=[['filme','Filme','Filmes','Direção'],['serie','Série','Séries','Criação'],['jogo','Jogo','Jogos','Estúdio'],['album','Álbum','Álbuns','Artista'],['livro','Livro','Livros','Autor(a)'],['audiolivro','Audiolivro','Audiolivros','Autor(a)'],['podcast','Podcast','Podcasts','Apresentação']];
const T={};for(const[id,s,p,c]of TIPOS)T[id]={s,p,c};
const ANDA={filme:'Assistindo',serie:'Assistindo',jogo:'Jogando',album:'Ouvindo',livro:'Lendo',audiolivro:'Ouvindo',podcast:'Ouvindo'};
const ST=['andamento','fila','pausado','terminado','abandonado'];
const STN={andamento:'Em andamento',fila:'Na fila',pausado:'Pausado',terminado:'Terminado',abandonado:'Abandonado'};
const rst=(tipo,s)=>s==='andamento'?ANDA[tipo]:STN[s];
const quadrada=t=>t==='album'||t==='podcast';

const p2=n=>String(n).padStart(2,'0');
const iso=(y,m,d)=>y+'-'+p2(m+1)+'-'+p2(d);
const hojeISO=()=>{const d=new Date();return iso(d.getFullYear(),d.getMonth(),d.getDate())};
const MES=['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez'];
/* '7 dez'; com o ano quando nao e o ano de hoje */
const fmtD=(s,ano=s.slice(0,4)!==hojeISO().slice(0,4))=>{const[y,m,d]=s.split('-');return+d+' '+MES[m-1]+(ano?' '+y:'')};
function periodo(a,b){
  if(a&&b){if(a===b)return fmtD(a);const x=a.split('-'),y=b.split('-');
    if(x[0]!==y[0])return fmtD(a,true)+' a '+fmtD(b,true);
    return(x[1]===y[1]?String(+x[2]):fmtD(a,false))+' a '+fmtD(b)}
  return a?'desde '+fmtD(a):b?'até '+fmtD(b):''}
const fmtMin=m=>{if(m<60)return m+' min';const h=Math.floor(m/60),r=m%60;return h+'h'+(r?p2(r):'')};
const norm=s=>(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
const plural=(n,um,mais)=>n+' '+(n===1?um:mais);
const nomeIt=it=>it.titulo+(it.temporada?' · T'+it.temporada:'');

let TELA='midias',ITENS=[],PLATS=[],REGUA=null,TAMS=['XP','P','M','G','XG','XXG'],CARREGOU=false;
const ler=(k,d,ok)=>{try{const v=localStorage.getItem(k);return!ok||ok.includes(v)?v||d:d}catch(e){return d}};
const gravar=(k,v)=>{try{localStorage.setItem(k,v)}catch(e){}};
/* com o Tailscale desligado o pedido nao falha, fica pendurado: por isso o limite de espera */
async function api(path,opt,limite=15000){
  let r,j=null;
  try{r=await fetch(path,{...opt,signal:AbortSignal.timeout(limite)})}catch(e){throw new Error(e.name==='TimeoutError'?'o servidor não respondeu. Confira o Tailscale':'sem conexão. Confira a internet e o Tailscale')}
  try{j=await r.json()}catch(e){if(r.ok)throw new Error('a resposta veio cortada')}
  if(!r.ok)throw new Error((j&&j.erro)||('erro '+r.status));return j}
const env=(p,m,b)=>api(p,{method:m,headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});
function falhou(t){const m=$('#msg');m.firstElementChild.textContent=t||'';m.hidden=!t}
const treme=p=>{try{navigator.vibrate&&navigator.vibrate(p)}catch(e){}};

/* ---------- avisos curtos, com acao opcional. Moram na folha de cima: fora dela, uma folha aberta nao deixaria tocar no botao */
let avisoT=0;
function casaAviso(){const c=$('#avisos'),onde=PILHA.length?PILHA.at(-1).d:document.body;if(c.parentNode===onde)return;onde.append(c);if(c.firstChild&&c.showPopover)c.showPopover()}
function aviso(texto,acao,fn){
  const c=$('#avisos');clearTimeout(avisoT);casaAviso();
  const some=()=>{a.classList.remove('on');setTimeout(()=>{a.remove();if(!c.firstChild&&c.matches(':popover-open'))c.hidePopover()},300)};
  const a=el('div',{class:'aviso vidro'},el('span',{},texto),acao&&el('button',{type:'button',onclick:()=>{clearTimeout(avisoT);some();fn()}},acao));
  c.replaceChildren(a);if(c.showPopover){if(c.matches(':popover-open'))c.hidePopover();c.showPopover()}
  a.offsetWidth;a.classList.add('on');avisoT=setTimeout(some,acao?7000:3600)}

/* ---------- escolha entre poucas opcoes: o fundo desliza ate a escolhida */
function seg(box,ops,val,ao){
  box.classList.add('seg');box.setAttribute('role','radiogroup');
  const th=el('i',{class:'polegar'}),mx=new Mola(0,x=>{th.style.transform='translateX('+x+'px)'}),mw=new Mola(0,w=>{th.style.width=w+'px'});
  const bs=ops.map(([v,t,nome])=>el('button',{type:'button',role:'radio','data-v':v,'aria-label':nome,onclick:()=>{const novo=v!==val;por(v);ao(v,novo)}},t));
  const arruma=anima=>{const b=bs.find(b=>b.dataset.v===val);th.hidden=!b;if(!b||!b.offsetWidth)return;
    if(anima&&mw.x>0){mx.ir(b.offsetLeft,{resposta:.3});mw.ir(b.offsetWidth,{resposta:.3})}else{mx.pular(b.offsetLeft);mw.pular(b.offsetWidth)}};
  function por(v,anima=true){val=v;for(const b of bs){const s=b.dataset.v===v;b.setAttribute('aria-checked',s);b.tabIndex=s||(!bs.some(q=>q.dataset.v===v)&&b===bs[0])?0:-1}arruma(anima)}
  box.addEventListener('keydown',e=>{const d={ArrowRight:1,ArrowDown:1,ArrowLeft:-1,ArrowUp:-1}[e.key];if(!d)return;e.preventDefault();
    const i=bs.findIndex(b=>b.dataset.v===val),b=bs[(i+d+bs.length)%bs.length];b.focus();b.click()});
  box.replaceChildren(th,...bs);por(val,false);
  let larg=0;new ResizeObserver(()=>{if(box.offsetWidth!==larg){larg=box.offsetWidth;arruma(false)}}).observe(box);
  return{por,get valor(){return val}}}

/* ---------- a cor da capa: matiz mais presente, medida em OKLab para clarear e escurecer sem perder contraste */
const CORES=new Map();
function corDaCapa(src){
  if(!CORES.has(src))CORES.set(src,new Promise(ok=>{const i=new Image();i.onerror=()=>ok(null);i.onload=()=>{try{
    const n=28,c=document.createElement('canvas');c.width=c.height=n;const x=c.getContext('2d',{willReadFrequently:true});x.drawImage(i,0,0,n,n);
    const d=x.getImageData(0,0,n,n).data,lin=v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4},faixas=Array.from({length:24},()=>[0,0,0]);
    for(let p=0;p<d.length;p+=4){const r=lin(d[p]),g=lin(d[p+1]),b=lin(d[p+2]);
      const l=Math.cbrt(.4122*r+.5363*g+.0515*b),m=Math.cbrt(.2119*r+.6807*g+.1074*b),s=Math.cbrt(.0883*r+.2817*g+.63*b);
      const A=1.978*l-2.4286*m+.4506*s,B=.0259*l+.7828*m-.8087*s,C=Math.hypot(A,B);if(C<.03)continue;
      const f=faixas[Math.floor((Math.atan2(B,A)/Math.PI+1)*12)%24];f[0]+=C;f[1]+=A*C;f[2]+=B*C}
    const f=faixas.sort((a,b)=>b[0]-a[0])[0];
    if(f[0]<1)return ok({c:0,h:0});
    const A=f[1]/f[0],B=f[2]/f[0];ok({c:Math.min(.13,Math.hypot(A,B)),h:(Math.atan2(B,A)*180/Math.PI+360)%360})}catch(e){ok(null)}};i.src=src}));
  return CORES.get(src)}
