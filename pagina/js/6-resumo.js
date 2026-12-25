/* ---------- resumo do periodo e calendario */
let P={k:'mes',de:'',ate:''},CAL=(()=>{const d=new Date();return{y:d.getFullYear(),m:d.getMonth(),sel:hojeISO()}})();
const mesNome=(y,m)=>new Date(y,m,1).toLocaleDateString('pt-BR',{month:'long',year:'numeric'});
function preset(k){
  const d=new Date(),y=d.getFullYear(),m=d.getMonth(),mes=n=>{const a=new Date(y,n,1),z=new Date(y,n+1,0);return{de:iso(a.getFullYear(),a.getMonth(),1),ate:iso(a.getFullYear(),a.getMonth(),z.getDate())}};
  P=k==='mes'?mes(m):k==='ant'?mes(m-1):k==='ano'?{de:iso(y,0,1),ate:iso(y,11,31)}:k==='tudo'?{de:'',ate:''}:{de:P.de||iso(y,m,1),ate:P.ate||hojeISO()};
  P.k=k;$('#de').value=P.de;$('#ate').value=P.ate;$('#datas').hidden=k!=='datas';resumo()}
const noPeriodo=it=>!P.de&&!P.ate||!!it.fim&&(!P.de||it.fim>=P.de)&&(!P.ate||it.fim<=P.ate);
function tabela(cab,linhas){return el('table',{},el('thead',{},el('tr',{},cab.map(c=>el('th',{scope:'col'},c||el('span',{class:'so-leitor'},'Tipo'))))),el('tbody',{},linhas.map(l=>el('tr',{class:l.total?'total':null},l.map(c=>el('td',{class:c==='–'?'zero':null},c))))))}
function linhaExp(nome,a){
  const c=a.filter(i=>i.nota>0),m=c.length?c.reduce((s,i)=>s+i.nota,0)/c.length:0;
  return[nome,a.filter(i=>!i.revisto).length||'–',a.filter(i=>i.revisto>0).length||'–',m?m.toFixed(1).replace('.',','):'–']}
function resumo(){
  if($('#s-resumo').hidden)return;
  const ok=ITENS.filter(i=>i.status==='terminado'&&noPeriodo(i)),ab=ITENS.filter(i=>i.status==='abandonado'&&noPeriodo(i));
  $('#per-nome').textContent=P.k==='mes'||P.k==='ant'?mesNome(+P.de.slice(0,4),P.de.slice(5,7)-1).replace(/^./,c=>c.toUpperCase()):P.k==='ano'?P.de.slice(0,4):P.k==='tudo'?'Desde o começo':P.de&&P.ate&&P.ate<P.de?'O fim está antes do início':periodo(P.de,P.ate)||'Desde o começo';
  $('#n1').textContent=ok.length;$('#n2').textContent=ab.length;$('#n3').textContent=ITENS.filter(i=>i.status==='andamento').length;
  $('#n1').nextSibling.textContent=ok.length===1?'terminado':'terminados';$('#n2').nextSibling.textContent=ab.length===1?'abandonado':'abandonados';
  const cs=ok.slice().sort((a,b)=>(b.fim||'')<(a.fim||'')?-1:(b.fim||'')>(a.fim||'')?1:b.id-a.id).slice(0,40);
  $('#estante').hidden=!cs.length;$('#estante').replaceChildren(...cs.map(it=>el('button',{class:'gi','aria-label':nomeIt(it),onclick:e=>abreFicha(it.id,e.currentTarget)},capa(it))));
  const lin=[],lin2=[],lin3=[];let H=0;
  for(const[id,,pl]of TIPOS){
    const a=ok.filter(i=>i.tipo===id),b=ab.filter(i=>i.tipo===id);if(!a.length&&!b.length)continue;       // so o que aconteceu no periodo
    const min=a.reduce((s,i)=>s+(id==='livro'?i.kavita||0:i.minutos||0),0),nome=()=>el('span',{},ic(id),pl);H+=min;
    lin.push([nome(),a.length||'–',b.length||'–',min?fmtMin(min):'–']);
    if(!a.length)continue;
    lin2.push([nome(),...TAMS.map(t=>a.filter(i=>i.tamanho===t).length||'–'),a.filter(i=>!i.tamanho).length||'–']);lin3.push(linhaExp(nome(),a))}
  const tot=l=>Object.assign(l,{total:1});
  if(lin.length)lin.push(tot(['Total',ok.length||'–',ab.length||'–',H?fmtMin(H):'–']));
  if(lin3.length)lin3.push(tot(linhaExp('Total',ok)));
  const nada=t=>el('p',{class:'dica',style:'padding:.9rem 0'},t);
  $('#t1').replaceChildren(lin.length?tabela(['','Terminou','Abandonou','Horas'],lin):nada('Nada terminado nem abandonado neste período.'));
  $('#t2').replaceChildren(lin2.length?tabela(['',...TAMS,'?'],lin2):nada('Nada terminado neste período.'));
  $('#t3').replaceChildren(lin3.length?tabela(['','Novos','De novo','Nota média'],lin3):nada('Nada terminado neste período.'));
  calendario()}
function eventos(y,m){
  const ini=iso(y,m,1),f=iso(y,m,new Date(y,m+1,0).getDate()),hoje=hojeISO(),ev={};
  const add=(d,k,it)=>{(ev[d]=ev[d]||{ini:[],fim:[],ab:[],at:[]})[k].push(it)};
  for(const it of ITENS){
    if(it.status==='fila')continue;
    if(it.inicio&&it.inicio>=ini&&it.inicio<=f)add(it.inicio,'ini',it);
    if(it.fim&&it.fim>=ini&&it.fim<=f)add(it.fim,it.status==='terminado'?'fim':'ab',it);
    const a=it.inicio,b=it.fim||(it.status==='andamento'||it.status==='pausado'?hoje:null);
    if(a&&b&&a<=b&&a<=f&&b>=ini){const d0=a<ini?1:+a.slice(8),d1=b>f?+f.slice(8):+b.slice(8);for(let d=d0;d<=d1;d++)add(iso(y,m,d),'at',it)}}
  return ev}
/* tres meses lado a lado: o vizinho ja esta la quando o dedo puxa */
function umMes(k){
  const b=new Date(CAL.y,CAL.m+k,1),y=b.getFullYear(),m=b.getMonth(),ev=eventos(y,m),hoje=hojeISO(),off=b.getDay(),n=new Date(y,m+1,0).getDate(),g=el('div',{class:'mes'+(k?'':' atual'),inert:k!==0});
  for(let i=0;i<42;i++){
    const d=i-off+1;if(d<1||d>n){g.append(el('button',{class:'dia fora',disabled:true,tabindex:-1}));continue}
    const id=iso(y,m,d),e=ev[id]||{ini:[],fim:[],ab:[],at:[]},c=e.fim.find(x=>x.foto)||e.fim[0];
    const diz=[e.fim.length&&plural(e.fim.length,'terminado','terminados'),e.ab.length&&plural(e.ab.length,'abandonado','abandonados'),e.ini.length&&plural(e.ini.length,'começou','começaram'),e.at.length&&e.at.length+' em andamento'].filter(Boolean).join(', ');
    g.append(el('button',{class:'dia'+(e.at.length?' at':'')+(id===hoje?' hj':'')+(id===CAL.sel?' escolhido':'')+(c&&c.foto?' img':''),'data-dia':id,'aria-label':fmtD(id)+(diz?': '+diz:''),'aria-pressed':String(id===CAL.sel),onclick:()=>{if(ARRASTOU)return;CAL.sel=id;calendario();const b=$('.mes.atual [data-dia="'+id+'"]');if(b)b.focus({preventScroll:true})}},
      c&&(c.foto?el('img',{src:'/foto/'+c.foto,alt:'',draggable:'false'}):ic(c.tipo)),el('span',{},d),e.ini.length>0&&!e.fim.length&&el('i',{}),e.fim.length>1&&el('b',{},e.fim.length)))}
  return g}
function calendario(){
  if($('#s-resumo').hidden)return;
  $('#mn').textContent=mesNome(CAL.y,CAL.m);$('#cal').replaceChildren(umMes(-1),umMes(0),umMes(1));poeMes(MESX.x);
  const det=$('#det'),e=eventos(CAL.y,CAL.m)[CAL.sel];det.replaceChildren();
  if(CAL.sel.slice(0,7)!==iso(CAL.y,CAL.m,1).slice(0,7))return;
  det.append(el('h4',{},fmtD(CAL.sel)));
  if(!e){det.append(el('p',{class:'dica'},'Nada registrado neste dia.'));return}
  const l=(que,x)=>x.map(i=>el('button',{class:'linha mini',onclick:ev=>abreFicha(i.id,ev.currentTarget)},capa(i),el('span',{},nomeIt(i),el('small',{},que)),ic('dir')));
  det.append(el('div',{},l('Terminou',e.fim),l('Abandonou',e.ab),l('Começou',e.ini),l('Em andamento',e.at.filter(i=>!e.ini.includes(i)&&!e.fim.includes(i)&&!e.ab.includes(i)))))}
let ARRASTOU=false,INDO=0;
const larguraMes=()=>$('.janela').offsetWidth;
const poeMes=x=>{$('#cal').style.transform='translateX(calc(-33.3333% + '+x+'px))'};
const MESX=new Mola(0,poeMes);
function assenta(){if(!INDO)return;const k=INDO;INDO=0;const d=new Date(CAL.y,CAL.m+k,1);CAL.y=d.getFullYear();CAL.m=d.getMonth();MESX.x+=k*larguraMes();calendario()}
function mudaMes(k,v){assenta();INDO=k;MESX.ir(-k*larguraMes(),{v,resposta:.36,amort:v?.9:1}).then(fim=>{if(fim){assenta();MESX.pular(0)}})}
$('#mp').onclick=()=>mudaMes(-1);$('#mx').onclick=()=>mudaMes(1);
$('.janela').addEventListener('pointerdown',e=>{
  if(e.button)return;const j=e.currentTarget,x0=e.clientX,y0=e.clientY,r=new Rastro();let pegou=false,base=0;ARRASTOU=false;r.poe(x0);
  const mover=q=>{if(q.pointerId!==e.pointerId)return;const dx=q.clientX-x0,dy=q.clientY-y0;
    if(!pegou){if(Math.abs(dx)<10||Math.abs(dx)<Math.abs(dy))return;pegou=ARRASTOU=true;j.setPointerCapture(e.pointerId);MESX.parar();assenta();base=MESX.x-dx}
    r.poe(q.clientX);MESX.x=base+dx;MESX.v=0;poeMes(MESX.x)};
  const largar=q=>{if(q.pointerId!==e.pointerId)return;for(const[n,f]of ev)j.removeEventListener(n,f);if(!pegou)return;
    const w=larguraMes(),v=r.vel(),alvo=MESX.x+projeta(v,.99),k=alvo>w*.4?-1:alvo<-w*.4?1:0;mudaMes(k,v);setTimeout(()=>{ARRASTOU=false})};
  const ev=[['pointermove',mover],['pointerup',largar],['pointercancel',largar]];for(const[n,f]of ev)j.addEventListener(n,f)});
const sPer=seg($('#periodo'),[['mes','Mês','Este mês'],['ant','Anterior','Mês passado'],['ano','Ano','Este ano'],['tudo','Tudo','Desde o começo'],['datas','Datas','Escolher as datas']],'mes',preset);
$('#de').onchange=()=>{P.de=$('#de').value;resumo()};$('#ate').onchange=()=>{P.ate=$('#ate').value;resumo()};
