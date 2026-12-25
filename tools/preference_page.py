"""Static blind review with a stable positional answer format."""

import html


def render_page(study, filenames):
    cards = []
    for i, file in enumerate(filenames, 1):
        cards.append(f"""<article>
          <button type="button" class="photo" aria-label="Vergroot foto {i}">
            <img loading="lazy" src="thumbnails/{html.escape(file)}" alt="Foto {i}">
            <b>{i}</b>
          </button>
          <div class="controls">
            <div class="line"><div class="stars" role="group"
              aria-label="Beoordeel foto {i}"></div><strong></strong></div>
            <div class="events" role="group" aria-label="Gebeurtenis"></div>
          </div>
        </article>""")
    return PAGE.replace("@ID@", study).replace("@CARDS@", "".join(cards))


PAGE = """<!doctype html><html lang="nl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Jouw fotoselectie</title>
<style>
*{box-sizing:border-box}
body{font:15px/1.45 system-ui;background:#f3f5f1;color:#19352f;margin:0 auto;
max-width:1700px;padding:0 3vw 6rem}
h1{letter-spacing:-.04em;margin-bottom:0}
p{margin:.5rem 0;color:#435951;max-width:84ch}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(345px,100%),1fr));
gap:20px}
article{background:white;border-radius:16px;box-shadow:0 2px 6px #14342d12;
scroll-margin-top:130px}
article.current{outline:2px solid #22806b;outline-offset:3px}
.controls{padding:6px 14px 16px}
.photo{display:block;width:100%;position:relative;cursor:zoom-in;padding:0;
border-radius:16px 16px 0 0;background:#142522}
img{display:block;width:100%;height:280px;object-fit:contain}
b{position:absolute;top:10px;left:10px;color:white;background:#142522cc;
padding:3px 10px;border-radius:20px;font-size:13px}
header,.line,.stars,.events{display:flex;align-items:center}
header,.line{justify-content:space-between}
header,.events{gap:6px;flex-wrap:wrap}
header{position:sticky;top:0;background:#f3f5f1;z-index:2;padding:14px 0}
progress{display:block;accent-color:#147461;width:100%;height:7px}
button,input{font:inherit;border:0;border-radius:9px;padding:9px 13px}
button{color:white;background:#12675d;cursor:pointer}
button:focus-visible{outline:3px solid #358ad4;outline-offset:2px}
.stars button{font-size:clamp(28px,6vw,36px);line-height:48px;
width:clamp(36px,9vw,44px);
color:#c6cecb;background:none;padding:0}
.stars button.on{color:#e6970a}
strong{font-size:13px;color:#577068;text-align:right}
.events{border-top:1px solid #e8edea;padding-top:10px;margin-top:4px}
.events button,#next{background:#edf3f0;color:#26564b}
.events button{border-radius:20px;padding:7px 12px;font-size:14px}
.events button[aria-pressed=true]{background:#12675d;color:white}
@media(hover:hover){
.events button:hover,#next:hover{box-shadow:inset 0 0 0 1px #12675d}}
dialog{border:none;border-radius:12px;padding:0;background:#142522}
dialog::backdrop{background:#000c}
dialog img{width:90vw;height:85vh;cursor:zoom-out}
</style>
<h1>Jouw fotoselectie</h1>
<p>Klik op een ster. Met de toetsen 1–5 ga je meteen door naar de volgende foto.
Klik op de foto om te vergroten. Eén ster is afwijzen, vijf is een hoogtepunt.</p>
<p>Gebeurtenis is optioneel. Kies dezelfde knop voor hetzelfde moment.
Gebruik + voor een tweede gebeurtenis. Klik opnieuw om de keuze te wissen.</p>
<header><div><output></output><progress></progress></div>
<button id="next">Volgende zonder sterren</button>
<button id="download">Download beoordelingen</button></header>
<main>@CARDS@</main>
<dialog aria-label="Vergrote foto"><img alt="Klik om te sluiten"></dialog>
<script>
const study="@ID@", key="blind-"+study;
const cards=[...document.querySelectorAll("article")];
const labels=["Onbeoordeeld","Afwijzen","Liever niet","Neutraal",
  "Bewaren","Hoogtepunt"];
const types=["Feest","Uitje","Thuis","Sport","Reis","Etentje"];
const modal=document.querySelector("dialog");
let saved=true, prior=[], active=0;
try {prior=JSON.parse(localStorage.getItem(key)||"[]")} catch {saved=false}
const ratings=cards.map((_,i)=>({score:Number(prior[i]?.score)||0,
  event:prior[i]?.event||""}));
function button(text,action){
  const el=document.createElement("button");
  el.type="button"; el.textContent=text; el.onclick=action;
  return el;
}
function status(save){
  if(save){
    try {localStorage.setItem(key,JSON.stringify(ratings));saved=true}
    catch {saved=false}
  }
  const done=ratings.filter(r=>r.score).length;
  document.querySelector("output").textContent=done+" / "+cards.length+
    " beoordeeld"+(saved?"":" · Automatisch opslaan niet beschikbaar");
  const progress=document.querySelector("progress");
  progress.max=cards.length; progress.value=done;
}
function focusCard(i,scroll=false){
  cards[active].classList.remove("current");
  active=i;
  cards[i].classList.add("current");
  if(scroll) cards[i].scrollIntoView({block:"center"});
}
function next(start){
  for(let offset=0;offset<cards.length;offset++){
    const i=(start+offset)%cards.length;
    if(!ratings[i].score){focusCard(i,true);return}
  }
  document.querySelector("#download").focus();
}
function stars(i,n){
  const row=cards[i].querySelector(".stars");
  [...row.children].forEach((el,k)=>{
    el.classList.toggle("on",k<n);
    el.setAttribute("aria-pressed",k+1===ratings[i].score);
  });
  cards[i].querySelector("strong").textContent=labels[n];
}
function rate(i,n){
  focusCard(i); ratings[i].score=n; stars(i,n); status(true);
}
const eventNames=new Set([...types,...ratings.map(r=>r.event).filter(Boolean)]);
function events(i){
  const row=cards[i].querySelector(".events"), current=ratings[i].event;
  const choose=value=>{
    focusCard(i);
    ratings[i].event=current===value?"":value;
    status(true);
    if(value && !options.has(value)){
      options.add(value);
      cards.forEach((_,j)=>events(j));
    }
    else events(i);
  };
  row.replaceChildren();
  const options=eventNames;
  for(const name of options){
    const chip=button(name,()=>choose(name));
    chip.setAttribute("aria-pressed",current===name);
    row.append(chip);
  }
  if(current){
    const base=types.find(t=>current===t||current.startsWith(t+" "))||current;
    let n=2;
    while(options.has(base+" "+n)) n++;
    row.append(button("+ "+base+" "+n,()=>choose(base+" "+n)));
  }
  row.append(button("Eigen code",()=>{
    const value=prompt("Korte code voor deze gebeurtenis",current)?.trim();
    if(value && value!==current) choose(value.slice(0,40));
  }));
}
cards.forEach((card,i)=>{
  const row=card.querySelector(".stars");
  for(let n=1;n<=5;n++){
    const star=button("★",()=>rate(i,n));
    star.title=n+" · "+labels[n];
    star.setAttribute("aria-label",star.title);
    star.onpointerenter=e=>{if(e.pointerType==="mouse")stars(i,n)};
    row.append(star);
  }
  row.onpointerleave=()=>stars(i,ratings[i].score);
  card.querySelector(".photo").onclick=()=>{
    focusCard(i);
    modal.querySelector("img").src=card.querySelector("img").src;
    modal.showModal();
  };
  stars(i,ratings[i].score); events(i);
});
modal.onclick=()=>modal.close();
document.querySelector("#next").onclick=()=>next(active);
document.onkeydown=e=>{
  if(e.ctrlKey||e.altKey||e.metaKey||e.repeat||!["1","2","3","4","5"].includes(e.key))return;
  e.preventDefault();
  if(modal.open)modal.close();
  rate(active,Number(e.key)); next(active+1);
};
document.querySelector("#download").onclick=()=>{
  if(ratings.some(r=>!r.score)){next(0);return}
  const link=document.createElement("a");
  const blob=new Blob([JSON.stringify({study,ratings})],{type:"application/json"});
  link.href=URL.createObjectURL(blob);
  link.download="ratings-"+study+".json";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
status(false);
focusCard(Math.max(0,ratings.findIndex(r=>!r.score)));
</script></html>"""
