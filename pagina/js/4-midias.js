/* ---------- tela Midias: busca, filtros, ordem, lista e galeria */
const ORDENS=[['rec','Última atividade','Mais recente','Mais antiga'],['ini','Data inicial','Mais recente','Mais antiga'],['fim','Data final','Mais recente','Mais antiga'],['tit','Título','A a Z','Z a A'],['nota','Nota','Maior','Menor'],['ano','Ano','Mais novo','Mais antigo'],['tam','Tamanho','Maior','Menor']];
let F={tipo:'',st:'',pl:'',r:'',n:'',a:'',q:'',o:ler('midias.ordem','rec',ORDENS.map(o=>o[0])),d:ler('midias.sentido','1',['1','-1'])};
let V=ler('midias.vista','l',['l','g']),GT=ler('midias.gtam','m',['p','m','g']);
const NF={com:n=>n>0,sem:n=>!n,'10':n=>n>=10,'9':n=>n>=9,'8':n=>n>=8,'7':n=>n>=7,'6':n=>n>=6,'5-':n=>n>0&&n<=5};
const VAL={rec:i=>i.fim||i.inicio,ini:i=>i.inicio,fim:i=>i.fim,nota:i=>i.nota,ano:i=>i.ano,tam:i=>i.tamanho?TAMS.indexOf(i.tamanho)+1:0};
const ALFA=new Intl.Collator('pt');
const porTitulo=(a,b)=>ALFA.compare(a.titulo,b.titulo)||(a.temporada||0)-(b.temporada||0);
/* texto de busca de cada item, preparado uma vez so */
const BUSCA=new WeakMap();
function textoBusca(it){let t=BUSCA.get(it);if(t===undefined)BUSCA.set(it,t=norm([it.titulo,it.criador,it.plataforma,it.ano,it.notas].join(' ')));return t}
/* quem nao tem o valor (sem data, sem nota) vai sempre para o fim, nos dois sentidos */
function filtrados(){
  const q=norm(F.q.trim()),s=+F.d,v=VAL[F.o];
  const l=ITENS.filter(it=>(!F.tipo||it.tipo===F.tipo)&&(!F.st||it.status===F.st)&&(!F.r||(F.r==='r')==!!it.revisto)&&(!F.n||NF[F.n](it.nota))&&(!F.a||(F.a==='sem'?!it.ano:String(it.ano)===F.a))&&(!F.pl||(F.pl==='sem'?!it.plataforma:'n:'+it.plataforma===F.pl))&&(!q||textoBusca(it).includes(q)));
  if(!v)return l.sort((a,b)=>porTitulo(a,b)*s);
  return l.sort((a,b)=>{const x=v(a)||0,y=v(b)||0;if(!x!==!y)return x?-1:1;return(x<y?1:x>y?-1:0)*s||(F.o==='rec'?b.id-a.id:porTitulo(a,b)||a.id-b.id)})}

function capa(it,extra){const img=it.foto&&el('img',{src:(extra==='lixo'?'/lixeira/':'/foto/')+it.foto,alt:'',loading:'lazy',decoding:'async',draggable:'false'});
  return el('span',{class:'capa'+(quadrada(it.tipo)?' sq':'')},img||ic(it.tipo))}
function dur(it){
  if(it.tipo==='livro')return[it.paginas&&it.paginas+' págs',it.kavita&&fmtMin(it.kavita)+' no Kavita'].filter(Boolean).join(', ');
  return it.minutos?fmtMin(it.minutos):''}
const selo=it=>el('span',{class:'st st-'+it.status},ic(it.status),rst(it.tipo,it.status));
const estrela=n=>el('span',{class:'nota','aria-label':'Nota '+n},ic('estrela'),n);
function corpo(it){
  const datas=periodo(it.inicio,it.fim),d=dur(it);
  return el('span',{class:'tx'},
    el('span',{class:'t'},nomeIt(it)),
    el('span',{class:'s'},[T[it.tipo].s,it.ano,it.criador,it.plataforma].filter(Boolean).join(' · ')),
    el('span',{class:'m'},selo(it),it.nota>0&&estrela(it.nota),it.tamanho&&el('span',{class:'tam'},it.tamanho),it.revisto>0&&el('span',{class:'rep',title:'Já consumi antes'},ic('repete'),el('span',{},'De novo')),datas&&el('span',{class:'det'},datas),d&&el('span',{class:'det'},d)))}
const linha=it=>el('button',{class:'it','data-id':it.id,onclick:e=>abreFicha(it.id,e.currentTarget)},capa(it),corpo(it));
const cartao=it=>el('button',{class:'gi','data-id':it.id,onclick:e=>abreFicha(it.id,e.currentTarget)},el('span',{class:'pe-capa'},capa(it)),corpo(it));

/* o mesmo item usa o mesmo pedaco da pagina: a capa nao pisca e da para ver cada um ir para o lugar novo */
let NOS=new Map(),VOO=null;
/* desenha aos poucos: comeca com LOTE itens e completa quando a rolagem chega perto do fim */
const LOTE=90;let ATE=LOTE;
const vigia=new IntersectionObserver(v=>{if(v.some(x=>x.isIntersecting)){ATE+=LOTE;render()}},{rootMargin:'1500px'});
function refaz(anima){ATE=LOTE;render(anima)}                    // mudou filtro, busca ou ordem: volta ao primeiro lote
function render(anima){
  const box=$('#lista'),l=filtrados(),antes=new Map();
  const voa=!!anima&&!reduz()&&box.children.length<=300&&!$('#s-midias').hidden;
  if(voa)for(const e of box.children)if(e.dataset.id){const r=e.getBoundingClientRect();if(r.bottom>-300&&r.top<innerHeight+300)antes.set(e.dataset.id,r)}
  if(VOO){VOO.parar();VOO=null}
  const vistos=new Map();
  for(const it of l.slice(0,ATE)){const k=V+JSON.stringify(it),v=NOS.get(it.id);vistos.set(it.id,v&&v.k===k?v:{k,e:V==='g'?cartao(it):linha(it)})}
  NOS=vistos;const nos=[...vistos.values()].map(v=>v.e);
  for(const e of nos){e.style.transform='';e.style.transformOrigin=''}
  $('#cont').textContent=!CARREGOU?'\u00a0':l.length===ITENS.length?plural(l.length,'item','itens'):l.length+' de '+plural(ITENS.length,'item','itens');
  $('#dfn').textContent=l.length?plural(l.length,'item combina','itens combinam'):'Nenhum item combina.';
  box.className=V==='g'?'gal g'+GT+(l.length&&l.every(i=>quadrada(i.tipo))?' so-quadradas':''):'';
  box.classList.toggle('voando',voa);   // a mola manda na posicao; a transicao do toque nao pode disputar
  $('#gtam').hidden=V!=='g';
  if(!l.length&&CARREGOU)nos.push(vazio());
  box.replaceChildren(...nos);ativos();
  vigia.disconnect();$('#resto').hidden=l.length<=ATE;if(l.length>ATE)vigia.observe($('#resto'));
  if(!voa)return;
  const voos=[];
  for(const e of nos){const a=antes.get(e.dataset.id);if(!e.dataset.id)continue;
    const b=e.getBoundingClientRect();if(b.top>innerHeight+300||b.bottom<-300)continue;
    if(!a){e.animate([{opacity:0},{opacity:1}],{duration:200,easing:'ease-out'});continue}
    const s=a.width/b.width,x=a.left-b.left,y=a.top-b.top;if(Math.abs(x)+Math.abs(y)<1&&Math.abs(s-1)<.01)continue;
    e.style.transformOrigin='0 0';voos.push([e,x,y,s])}
  if(!voos.length){box.classList.remove('voando');return}
  const pinta=k=>{for(const[e,x,y,s]of voos)e.style.transform=k?'translate('+x*k+'px,'+y*k+'px) scale('+(1+(s-1)*k)+')':''};
  const v=VOO=new Mola(1,pinta);pinta(1);v.ir(0,{resposta:.38}).then(fim=>{if(fim&&VOO===v)box.classList.remove('voando')})}
function vazio(){
  if(!ITENS.length)return el('div',{class:'vazio'},ic('galeria'),el('h2',{},'Nada por aqui ainda'),el('p',{},'Registre o primeiro filme, jogo, álbum ou livro.'),el('button',{class:'bt forte',onclick:()=>abreForm(null)},'Novo registro'));
  return el('div',{class:'vazio'},ic('busca'),el('h2',{},'Nada com esse filtro'),el('p',{},'Tire um filtro ou mude a busca.'),el('button',{class:'bt',onclick:limpaFiltros},'Limpar tudo'))}

/* tipos: fila no celular, coluna na tela larga */
function chips(){
  const n={};for(const i of ITENS)n[i.tipo]=(n[i.tipo]||0)+1;
  const ops=[['','Tudo',ITENS.length],...TIPOS.map(t=>[t[0],t[2],n[t[0]]||0])],aqui=TELA==='midias';
  const vai=id=>()=>{if(TELA!=='midias')location.hash='midias';F.tipo=id;chips();refaz(true)};
  const pos=$('#chips').scrollLeft,foco=document.activeElement&&document.activeElement.dataset.tipo,onde=document.activeElement&&document.activeElement.parentNode&&document.activeElement.parentNode.id;
  $('#chips').replaceChildren(...ops.map(([id,t])=>el('button',{class:'pil','data-tipo':id||'tudo','aria-pressed':String(F.tipo===id),onclick:vai(id)},id&&ic(id),t)));$('#chips').scrollLeft=pos;
  $('#lado').replaceChildren(...ops.map(([id,t,q])=>el('button',{'data-tipo':id||'tudo','aria-current':aqui&&F.tipo===id?'true':null,onclick:vai(id)},ic(id||'galeria'),el('span',{},t),q>0&&el('small',{},q))));
  if(foco&&onde){const b=$('#'+onde+' [data-tipo="'+foco+'"]');if(b)b.focus({preventScroll:true})}}

/* filtros */
const fFiltro=new Folha('#df'),fOrdem=new Folha('#do');
const SELS=[['#fs','st'],['#fp','pl'],['#fn','n'],['#fa','a'],['#fr','r']];
function opcoes(){
  if(F.pl.startsWith('n:')&&!PLATS.some(p=>'n:'+p.nome===F.pl))F.pl='';
  $('#fp').replaceChildren(el('option',{value:''},'Toda plataforma'),el('option',{value:'sem'},'Sem plataforma'),...PLATS.map(p=>el('option',{value:'n:'+p.nome},p.nome+' ('+p.usos+')')));
  const s=$('#fpla'),v=s.value;s.replaceChildren(el('option',{value:''},'Nenhuma'),...PLATS.map(p=>el('option',{value:p.nome},p.nome)),el('option',{value:'+'},'Nova plataforma…'));s.value=v;
  const c={};for(const it of ITENS)if(it.ano)c[it.ano]=(c[it.ano]||0)+1;
  if(F.a&&F.a!=='sem'&&!c[F.a])F.a='';
  $('#fa').replaceChildren(el('option',{value:''},'Qualquer ano'),...Object.keys(c).sort((a,b)=>b-a).map(a=>el('option',{value:a},a+' ('+c[a]+')')),el('option',{value:'sem'},'Sem ano'));
  poeSels()}
function poeSels(){for(const[i,k]of SELS)$(i).value=F[k]}
function ativos(){
  const l=SELS.filter(([,k])=>F[k]),n=$('#nfil');n.hidden=!l.length;n.textContent=l.length;$('#limpar').disabled=!l.length;
  $('#filtrar').setAttribute('aria-label',l.length?'Filtrar, '+plural(l.length,'filtro ligado','filtros ligados'):'Filtrar');
  $('#ativos').replaceChildren(...l.map(([i,k])=>{const t=$(i).selectedOptions[0].textContent.replace(/ \(\d+\)$/,''),nome=k==='n'&&/^\d/.test(t)?'Nota '+t:t;
    return el('button',{class:'pil','aria-label':'Tirar o filtro '+nome,onclick:()=>{F[k]='';poeSels();refaz(true)}},nome,ic('x'))}));
  const o=ORDENS.find(o=>o[0]===F.o);$('#ordem-nome').textContent=o[1];$('#ordem').setAttribute('aria-label','Ordenar por: '+o[1]+', '+o[F.d==='1'?2:3])}
function limpaFiltros(){for(const[,k]of SELS)F[k]='';F.tipo='';F.q='';$('#q').value='';poeSels();chips();refaz(true)}
for(const[i,k]of SELS)$(i).onchange=e=>{F[k]=e.target.value;refaz(true)};
$('#filtrar').onclick=e=>fFiltro.abrir(e.currentTarget);
$('#limpar').onclick=()=>{for(const[,k]of SELS)F[k]='';poeSels();refaz(true)};
$('#q').oninput=e=>{F.q=e.target.value;refaz()};
$('#q').onkeydown=e=>{if(e.key==='Enter')e.target.blur()};

/* ordem e vista */
function poeOrdem(){
  const o=ORDENS.find(o=>o[0]===F.o);
  $('#fo').replaceChildren(...ORDENS.map(([v,t])=>el('button',{type:'button',class:'linha',role:'radio','data-v':v,'aria-checked':String(F.o===v),onclick:()=>{F.o=v;gravar('midias.ordem',v);poeOrdem();$('#fo [data-v='+v+']').focus({preventScroll:true});refaz(true)}},el('span',{},t),F.o===v&&ic('certo'))));
  seg($('#fd'),[['1',o[2]],['-1',o[3]]],F.d,v=>{F.d=v;gravar('midias.sentido',v);refaz(true)})}
$('#ordem').onclick=e=>{poeOrdem();fOrdem.abrir(e.currentTarget)};
seg($('#vista'),[['l',ic('lista'),'Lista'],['g',ic('galeria'),'Galeria']],V,v=>{V=v;gravar('midias.vista',v);refaz(true)});
seg($('#gtam'),[['p','P','Capas pequenas'],['m','M','Capas médias'],['g','G','Capas grandes']],GT,v=>{GT=v;gravar('midias.gtam',v);render(true)});
