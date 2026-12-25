/* ---------- folha: painel que sobe de baixo no celular e, na tela larga, abre a partir de quem o chamou.
   Fechar nunca trava a pagina: enquanto ela desce, o resto ja responde, e da para agarrar de volta. */
const PILHA=[];
const largo=matchMedia('(min-width:900px)');
class Folha{
  constructor(id,op={}){
    const d=this.d=$(id);this.f=$('.folha',d);this.op=op;this.aberta=false;this.pai=null;
    this.m=new Mola(1,y=>this.pinta(y));
    d.addEventListener('cancel',e=>{if(e.target===d){e.preventDefault();this.fechar()}});
    d.addEventListener('close',()=>{if(this.aberta&&!d.open){this.sai();this.m.pular(1);this.some()}});   // fechada pelo proprio navegador
    let fora=false;d.addEventListener('pointerdown',e=>{fora=e.target===d});d.addEventListener('click',e=>{if(e.target===d&&fora)this.fechar()});
    for(const b of $$('[data-fecha]',d))b.addEventListener('click',()=>this.fechar());
    for(const p of $$('.pega,.cab',d))this.puxar(p)}
  pinta(y){
    const s=this.f.style,a=Math.max(0,Math.min(1,1-y));
    if(reduz()){s.transform='';s.opacity=a}
    else if(largo.matches){s.transform='scale('+(1-.08*y)+')';s.opacity=a}
    else{s.transform=y?'translateY('+y*100+'%)':'';s.opacity=''}
    this.d.style.setProperty('--veu',a);
    if(this.pai)this.pai.f.style.setProperty('--tras',a)}
  abrir(origem){
    const d=this.d;
    if(!this.aberta){
      const voltando=d.hasAttribute('open');
      if(!voltando){this.m.pular(1);this.pai=PILHA.at(-1)||null;d.classList.toggle('sobre',!!this.pai)}
      this.aberta=true;d.dataset.aberta='1';PILHA.push(this);
      if(!d.matches(':modal')){d.removeAttribute('open');d.showModal()}
      casaAviso();
      if(!voltando){const c=$('.corpo',d);if(c)c.scrollTop=0;this.posiciona(origem)}}
    return this.m.ir(0,{resposta:.35,sempre:true})}
  posiciona(o){
    const d=this.d,s=this.f.style;s.transformOrigin='';d.classList.remove('ancorada');
    if(!largo.matches||!o||!o.isConnected)return;
    const r=o.getBoundingClientRect();
    if(d.classList.contains('ancoravel')){
      const w=22*parseFloat(getComputedStyle(document.documentElement).fontSize),x=Math.max(16,Math.min(innerWidth-w-24,r.right-w));
      d.classList.add('ancorada');d.style.setProperty('--ax',x+'px');d.style.setProperty('--ay',Math.min(r.bottom+10,innerHeight-240)+'px');
      s.transformOrigin=(r.left+r.width/2-x)+'px 0'}
    else{const w=this.f.offsetWidth,h=this.f.offsetHeight;s.transformOrigin=(r.left+r.width/2-(innerWidth-w)/2)+'px '+(r.top+r.height/2-(innerHeight-h)/2)+'px'}}
  sai(){this.aberta=false;delete this.d.dataset.aberta;const i=PILHA.indexOf(this);if(i>=0)PILHA.splice(i,1);casaAviso()}
  /* devolve false quando alguem segurou (alteracao sem salvar) */
  fechar(v,certeza){
    if(!this.aberta)return true;
    if(!certeza&&this.op.podeFechar&&!this.op.podeFechar()){this.m.ir(0,{v,resposta:.3,amort:.85,sempre:true});return false}
    this.sai();
    if(!PILHA.length&&this.d.matches(':modal')){this.d.close();this.d.setAttribute('open','')}                // solta a pagina ja
    this.m.ir(1,{v,resposta:.3,sempre:true}).then(()=>{if(!this.aberta&&this.m.x>.99)this.some()});
    if(this.op.aoFechar)this.op.aoFechar();
    return true}
  some(){if(this.d.matches(':modal'))this.d.close();this.d.removeAttribute('open');this.pai=null}
  /* segue o dedo 1 para 1, resiste para cima, decide pelo impulso e entrega a velocidade para a mola */
  puxar(alca){
    alca.addEventListener('pointerdown',e=>{
      if(largo.matches||e.button||e.target.closest('button,a,input'))return;
      const y0=e.clientY,h=this.f.offsetHeight,x0=this.m.x,r=new Rastro();r.poe(y0);alca.setPointerCapture(e.pointerId);this.m.parar();
      const mover=q=>{if(q.pointerId!==e.pointerId)return;r.poe(q.clientY);const y=x0+(q.clientY-y0)/h;this.m.x=y<0?elastico(y,.2):y;this.m.v=0;this.pinta(this.m.x)};
      const largar=q=>{if(q.pointerId!==e.pointerId)return;for(const[n,f]of ev)alca.removeEventListener(n,f);
        const v=r.vel()/h,desce=this.m.x+projeta(v)>.5;
        if(desce&&this.aberta)this.fechar(v);
        else if(desce)this.m.ir(1,{v,resposta:.3,sempre:true}).then(()=>{if(!this.aberta&&this.m.x>.99)this.some()});
        else{this.abrir();this.m.ir(0,{v,resposta:.3,amort:.82,sempre:true})}};
      const ev=[['pointermove',mover],['pointerup',largar],['pointercancel',largar]];for(const[n,f]of ev)alca.addEventListener(n,f)})}}

let responde=null;
const fConfirma=new Folha('#dc',{aoFechar:()=>{const r=responde;responde=null;if(r)r(false)}});
/* so para o que nao tem volta */
function confirma({titulo,texto,acao,nao='Cancelar'}){
  $('#dch').textContent=titulo;$('#dct').textContent=texto;$('#dcs').textContent=acao;$('#dcn').textContent=nao;
  fConfirma.abrir();return new Promise(r=>{responde=r})}
$('#dcn').onclick=()=>fConfirma.fechar();
$('#dcs').onclick=()=>{const r=responde;responde=null;fConfirma.fechar();if(r)r(true)};
