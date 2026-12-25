/* ---------- ajustes: aparencia, plataformas, regua, lixeira, app */
const claroEscuro=matchMedia('(prefers-color-scheme: dark)');
const TEMAS={branco:'#ffffff',preto:'#000000'};
let TEMA=ler('midias.tema','auto',['auto','branco','preto']);
function tema(t){if(t)TEMA=t;const r=TEMA==='auto'?(claroEscuro.matches?'preto':'branco'):TEMA;document.documentElement.dataset.tema=r;$('meta[name=theme-color]').content=TEMAS[r]}
claroEscuro.addEventListener('change',()=>tema());
seg($('#tema'),[['auto','Automático'],['branco','Branco'],['preto','Preto']],TEMA,t=>{tema(t);gravar('midias.tema',t)});
function calma(){CALMO=$('#calmo').checked;const c=document.documentElement.classList;c.toggle('calmo',reduz());c.toggle('sem-vidro',$('#semvidro').checked)}
$('#calmo').checked=ler('midias.calmo','0')==='1';$('#semvidro').checked=ler('midias.semvidro','0')==='1';
for(const i of['calmo','semvidro'])$('#'+i).onchange=e=>{gravar('midias.'+i,e.target.checked?'1':'0');calma()};
poucoMovimento.addEventListener('change',calma);calma();

/* plataformas */
const fPlat=new Folha('#dp'),fNome=new Folha('#dn');let RENOMEIA=null;
function listaPlat(){
  $('#dpl').hidden=!PLATS.length;
  $('#dpl').replaceChildren(...PLATS.map(p=>el('div',{class:'linha pr'},el('span',{},p.nome,el('small',{},p.usos?plural(p.usos,'registro','registros'):'Sem uso')),
    el('button',{type:'button',class:'txt ren','aria-label':'Renomear '+p.nome,onclick:e=>{RENOMEIA=p;$('#dnn').value=p.nome;$('#dne').textContent='';fNome.abrir(e.currentTarget);$('#dnn').select()}},'Renomear'),
    !p.usos&&el('button',{type:'button',class:'redondo del','aria-label':'Apagar '+p.nome,onclick:()=>platAcao(async()=>{await api('/api/plataformas/'+p.id,{method:'DELETE'});aviso('Apaguei “'+p.nome+'”','Desfazer',()=>platAcao(()=>env('/api/plataformas','POST',{nome:p.nome})))})},ic('lixeira')))))}
async function platAcao(fn){$('#dpe').textContent='';try{const r=await fn();await carrega();return r||true}catch(e){$('#dpe').textContent=e.message}}
function abrePlat(o){$('#dpe').textContent='';$('#dpn').value='';$('#dpa').disabled=true;listaPlat();fPlat.abrir(o)}
$('#dpn').oninput=e=>{$('#dpa').disabled=!e.target.value.trim()};
$('#dpf').onsubmit=async e=>{e.preventDefault();const nome=$('#dpn').value;if(!nome.trim())return;
  const p=await platAcao(()=>env('/api/plataformas','POST',{nome}));if(!p)return;
  $('#dpn').value='';$('#dpa').disabled=true;if(fForm.aberta)$('#fpla').value=p.nome};
$('#dnf').onsubmit=async e=>{e.preventDefault();const nome=$('#dnn').value.trim();if(!nome||nome===RENOMEIA.nome){fNome.fechar();return}
  try{await env('/api/plataformas/'+RENOMEIA.id,'PUT',{nome});fNome.fechar();await carrega()}catch(x){$('#dne').textContent=x.message}};
$('#plat').onclick=e=>abrePlat(e.currentTarget);

/* regua */
function rotulo(l,i,pag){const f=pag?String:fmtMin;if(i===0)return'até '+f(l[0]);if(i===l.length)return'mais de '+f(l[l.length-1]);return f(l[i-1])+' a '+f(l[i])}
const fRegua=new Folha('#dr');
$('#regua').onclick=e=>{if(!REGUA)return;
  const nomes=[['filme','Filmes'],['serie','Séries, por temporada'],['jogo','Jogos'],['album','Álbuns'],['livro_kavita','Livros, tempo no Kavita'],['livro_pag','Livros, páginas',1],['audiolivro','Audiolivros']];
  $('#drt').replaceChildren(...nomes.map(([k,n,pg])=>el('div',{class:'rgc'},el('h3',{},n),el('dl',{class:'grupo'},TAMS.map((t,i)=>el('div',{},el('dt',{},t),el('dd',{},rotulo(REGUA[k],i,pg))))))));
  fRegua.abrir(e.currentTarget)};

/* lixeira */
const fLixo=new Folha('#dx');let LIXO=[],DIAS=30;
async function buscaLixo(){const r=await api('/api/lixeira');LIXO=r.itens;DIAS=r.dias;NLIXO=LIXO.length;$('#nlixo').textContent=NLIXO||'Vazia'}
function listaLixo(){
  $('#dxl').hidden=!LIXO.length;$('#esvaziar').disabled=!LIXO.length;
  $('#dxd').textContent=LIXO.length?'O que você apaga fica aqui por '+DIAS+' dias, com a foto, e depois sai de vez.':'A lixeira está vazia. O que você apagar fica aqui por '+DIAS+' dias.';
  const resta=it=>{const d=Math.max(0,Math.ceil(DIAS-(Date.now()-new Date(it.excluido.replace(' ','T')).getTime())/864e5));return d<1?'sai hoje':'sai em '+plural(d,'dia','dias')};
  $('#dxl').replaceChildren(...LIXO.map(it=>el('div',{class:'linha mini lx','data-id':it.id},capa(it,'lixo'),el('span',{},nomeIt(it),el('small',{},T[it.tipo].s+', '+resta(it))),
    el('button',{type:'button',class:'txt volta','aria-label':'Restaurar '+it.titulo,onclick:async()=>{if(await restaura(it.id)){await buscaLixo();listaLixo();aviso('“'+it.titulo+'” voltou')}}},'Restaurar'))))}
$('#lixeira').onclick=async e=>{const o=e.currentTarget;try{await buscaLixo();listaLixo();fLixo.abrir(o)}catch(x){aviso('Não consegui abrir a lixeira: '+x.message)}};
$('#esvaziar').onclick=async()=>{
  if(!await confirma({titulo:'Esvaziar a lixeira?',texto:plural(LIXO.length,'registro será apagado','registros serão apagados')+' de vez, com as fotos. Isso não tem volta.',acao:'Apagar de vez'}))return;
  try{await api('/api/lixeira',{method:'DELETE'});await buscaLixo();listaLixo()}catch(x){aviso('Não consegui esvaziar: '+x.message)}};

/* app no celular */
let CONVITE=null;
function app(){
  const dentro=matchMedia('(display-mode: standalone)').matches||navigator.standalone;
  $('#app').hidden=$('#app-tit').hidden=!!dentro;$('#instalar').hidden=!CONVITE;$('#app-dica').hidden=!!CONVITE;
  $('#app-dica').textContent=isSecureContext?'Para ter o ícone na tela inicial, abra o menu do navegador e escolha “Instalar app” ou “Adicionar à tela inicial”.':'Para instalar como app no celular, abra o Mídias pelo endereço https. Por este endereço o navegador só cria um atalho.'}
addEventListener('beforeinstallprompt',e=>{e.preventDefault();CONVITE=e;app()});
addEventListener('appinstalled',()=>{CONVITE=null;app()});
$('#instalar').onclick=async()=>{if(!CONVITE)return;CONVITE.prompt();await CONVITE.userChoice;CONVITE=null;app()};
if('serviceWorker'in navigator&&isSecureContext)navigator.serviceWorker.register('/sw.js').catch(()=>{});
app();
