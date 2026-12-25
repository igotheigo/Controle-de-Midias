/* ---------- telas e partida */
const ROLOU={};
function vaiPara(t,primeira){
  if(!primeira)ROLOU[TELA]=scrollY;
  TELA=t;for(const s of ['midias','resumo','ajustes'])$('#s-'+s).hidden=s!==t;
  for(const a of $$('#barra .abas a'))if(a.dataset.tela===t)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
  $('#topo b').textContent=document.title=$('#s-'+t+' h1').textContent;if(t!=='midias')document.title+=' · Mídias';
  chips();if(t==='resumo')resumo();
  scrollTo(0,ROLOU[t]||0);borda();if(!primeira)$('#s-'+t+' h1').focus({preventScroll:true})}
function rota(primeira){
  const h=location.hash.slice(1);
  if(h==='novo'){history.replaceState(null,'','#midias');vaiPara('midias',primeira===true);abreForm(null);return}
  vaiPara(['resumo','ajustes'].includes(h)?h:'midias',primeira===true)}
addEventListener('hashchange',rota);
/* tocar na aba em que ja se esta volta ao topo */
for(const a of $$('#barra .abas a'))a.addEventListener('click',e=>{if(a.dataset.tela===TELA){e.preventDefault();scrollTo({top:0,behavior:reduz()?'auto':'smooth'})}});
const borda=()=>document.documentElement.style.setProperty('--rolou',Math.min(1,Math.max(0,(scrollY-14)/38)).toFixed(3));
addEventListener('scroll',borda,{passive:true});
document.addEventListener('touchstart',()=>{},{passive:true});   // liga o :active no Safari

let PEDIDO=0;
async function carrega(){
  const n=++PEDIDO;
  try{const[a,pl,b]=await Promise.all([api('/api/midias',{},9000),api('/api/plataformas',{},9000),REGUA?null:api('/api/regua',{},9000)]);
    if(n!==PEDIDO)return;                                        // chegou uma resposta mais nova
    ITENS=a.itens;PLATS=pl.plataformas;if(b){REGUA=b.regua;TAMS=b.tamanhos}
    const primeira=!CARREGOU;CARREGOU=true;falhou('');$('#nplat').textContent=PLATS.length||'';tudo(!primeira);if(fPlat.aberta)listaPlat();
    buscaLixo().catch(()=>{})}
  catch(e){if(n!==PEDIDO)return;falhou('Não consegui falar com o servidor: '+e.message+'.');if(!CARREGOU)$('#lista').replaceChildren();else render()}}
$('#denovo').onclick=carrega;
/* voltou para o app: busca o que mudou em outro aparelho, sem mexer no que esta aberto */
let DIA=hojeISO();
document.addEventListener('visibilitychange',()=>{if(document.hidden)return;
  if(DIA!==hojeISO()){const d=new Date();if(CAL.sel===DIA)CAL={y:d.getFullYear(),m:d.getMonth(),sel:hojeISO()};DIA=hojeISO();if(P.k!=='datas')preset(P.k)}   // app aberto desde ontem
  if(CARREGOU&&!PILHA.length)carrega()});
$('#fs').replaceChildren(el('option',{value:''},'Todos os status'),...ST.map(s=>el('option',{value:s},STN[s])));
window.calc=calc;window.carrega=carrega;
tema();opcoes();rota(true);preset('mes');
setTimeout(()=>{if(!CARREGOU&&$('#msg').hidden)$('#lista').replaceChildren(...Array.from({length:5},()=>el('div',{class:'osso'})))},300);
carrega();
