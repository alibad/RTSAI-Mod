import fs from 'fs'; import path from 'path'; import { fileURLToPath } from 'url'; import { createRequire } from 'module';
// ESM imports ignore NODE_PATH, so resolve Playwright through require (which honours it).
const { chromium } = createRequire(import.meta.url)('playwright');
// Subtitle cards for tools/voice-candidates.py films. Usage: node tools/voice-candidate-cards.mjs <out folder>
// Needs Playwright's Chromium (resolvable from this folder, e.g. NODE_PATH pointing at RTSAI-WebGame/node_modules).
const ROOT=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
// RTSAI_VOICE_SCRIPTS picks another script folder, e.g. docs/voice-scripts/classic for the classic countries.
const SCRIPTS=process.env.RTSAI_VOICE_SCRIPTS?path.resolve(ROOT,process.env.RTSAI_VOICE_SCRIPTS):`${ROOT}/docs/voice-scripts`, ICONS=`${ROOT}/mods/rtsai/modern-factions/icons`, MF=`${ROOT}/mods/rtsai/modern-factions`;
const OUT=process.argv[2]||'cards';
const cat=JSON.parse(fs.readFileSync(`${ROOT}/catalog/factions.json`,'utf8'));
const fac=Object.fromEntries(cat.factions.map(f=>[f.id,f]));
// The classic RA2 countries are not in the catalog: their RA2 country name and a neutral accent.
const facOf=id=>fac[id]||{name:id.charAt(0).toUpperCase()+id.slice(1),title:'Classic',accent:'#c9a227'};
const css='';const _unused=['inter/400.css','inter/700.css','inter/800.css','noto-sans-arabic/400.css','noto-sans-arabic/700.css','noto-sans-hebrew/400.css','noto-sans-hebrew/700.css','noto-sans-sc/400.css','noto-sans-sc/700.css'];
const names={};
for(const x of fs.readdirSync(MF).filter(x=>x.endsWith('messages.ftl'))){
  for(const m of fs.readFileSync(`${MF}/`+x,'utf8').matchAll(/^[a-z0-9]+-(r2[a-z0-9]+)-name = (.+)$/gm)) names[m[1]]=m[2].trim();
}
// The classic sets list RA2 actor ids (e1, zep): their RA2 names from the rules' English messages.
for(const m of fs.readFileSync(`${ROOT}/mods/rtsai/languages/rules/en.ftl`,'utf8').matchAll(/^actor-([a-z0-9]+)-name = (.+)$/gm)) names[m[1]]??=m[2].trim();
const uri=u=>'data:image/png;base64,'+fs.readFileSync(`${ICONS}/${u}.png`).toString('base64');
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const SLOT={select:'Select',move:'Move',attack:'Attack',ability:'Ability',feedback:'Under fire',flavour:'Keeps clicking'};
function page(f,s,body){
  const icons=s.units.filter(u=>fs.existsSync(`${ICONS}/${u}.png`)).slice(0,6).map(u=>`<img src="${uri(u)}">`).join('');
  return `<!doctype html><html><head><meta charset="utf-8">${css}<style>
  *{margin:0;box-sizing:border-box} body{width:1280px;height:720px;font-family:'Segoe UI',Inter,'Noto Sans Arabic','Noto Sans Hebrew','Microsoft YaHei','Noto Sans SC',sans-serif;
  background:radial-gradient(circle at 80% 0%, ${f.accent}33, transparent 55%), #0e1114; color:#eef0f2; overflow:hidden; position:relative}
  .bar{position:absolute;left:0;top:0;bottom:0;width:14px;background:${f.accent}}
  .top{position:absolute;left:56px;right:48px;top:40px;display:flex;justify-content:space-between;align-items:flex-start}
  .fac{font-size:22px;letter-spacing:.14em;text-transform:uppercase;color:${f.accent};font-weight:700}
  .per{font-size:34px;font-weight:800;margin-top:6px}
  .icons img{height:72px;image-rendering:pixelated;margin-left:8px;border-radius:6px;background:#ffffff10}
  .foot{position:absolute;left:56px;right:48px;bottom:32px;font-size:18px;color:#8a929b;display:flex;justify-content:space-between}
  .mid{position:absolute;left:56px;right:56px;top:200px}
  .chip{display:inline-block;font-size:20px;font-weight:700;padding:6px 14px;border-radius:999px;background:${f.accent};color:#111;margin-bottom:26px}
  .en{font-size:66px;font-weight:800;line-height:1.1}
  .nat{font-size:50px;margin-top:26px;line-height:1.35;color:#dfe3e6}
  .lit{font-size:22px;margin-top:18px;color:#8a929b}
  .who{font-size:34px;line-height:1.35;max-width:1100px;color:#dfe3e6}
  .units{font-size:24px;color:#8a929b;margin-top:24px}
  </style></head><body><div class="bar"></div>
  <div class="top"><div><div class="fac">${esc(f.name)} · ${esc(f.title)}</div><div class="per">${esc(s.persona.name)}</div></div><div class="icons">${icons}</div></div>
  ${body}
  <div class="foot"><span>Candidate voice · synthetic · not in the game</span><span>${esc(s.voiceSet)}</span></div></body></html>`;
}
const b=await chromium.launch(); const p=await b.newPage({viewport:{width:1280,height:720}});
let n=0;
// Optional third argument: a job list (tools/voice-bakeoff.py jobs), one card per line and model with the model's name on it.
const JOBS=process.argv[3];
if(JOBS){
  const scripts=Object.fromEntries(fs.readdirSync(SCRIPTS).filter(x=>x.endsWith('.json')).map(x=>{const d=JSON.parse(fs.readFileSync(`${SCRIPTS}/${x}`,'utf8'));return [d.faction,d];}));
  for(const j of JSON.parse(fs.readFileSync(JOBS,'utf8'))){
    const d=scripts[j.faction], f=facOf(j.faction), s=d.sets.find(x=>x.voiceSet===j.voiceSet);
    const dest=`${OUT}/${j.file}`; fs.mkdirSync(path.dirname(dest),{recursive:true});
    const model=`<div class="model">${esc(j.label)}</div>`;
    const body=j.title
      ?`<div class="mid"><div class="chip">Voice models</div><div class="who">${esc(j.label)}</div><div class="units">${esc(d.nativeLanguage)} · ${esc(s.persona.name)}</div></div>`
      :(l=>`<div class="mid"><div class="chip">${SLOT[l.slot]||l.slot}</div><div class="nat" dir="auto" style="font-size:64px;margin-top:0">${esc(l.native)}</div><div class="lit">${esc(l.translit)}</div><div class="lit">“${esc(l.en)}”</div></div>${model}`)(s.lines.find(x=>x.id===j.lineId));
    await p.setContent(page(f,s,body).replace('</style>','.model{position:absolute;left:56px;bottom:84px;font-size:40px;font-weight:800;padding:10px 22px;border-radius:12px;background:#ffffff14;border:2px solid '+f.accent+'}</style>'),{waitUntil:'load'});
    await p.evaluate(()=>document.fonts.ready); await p.screenshot({path:dest,type:'jpeg',quality:90}); n++;
  }
  await b.close(); console.log(n,'cards'); process.exit(0);
}
for(const file of fs.readdirSync(SCRIPTS).filter(x=>x.endsWith('.json'))){
  const d=JSON.parse(fs.readFileSync(`${SCRIPTS}/${file}`,'utf8')); const f=facOf(d.faction);
  for(const s of d.sets){
    const dir=`${OUT}/${d.faction}/${s.voiceSet}`; fs.mkdirSync(dir,{recursive:true});
    const unitNames=s.units.map(u=>names[u]||u).join(' · ');
    await p.setContent(page(f,s,`<div class="mid"><div class="chip">New voice</div><div class="who">${esc(s.persona.who)}</div><div class="units">${esc(unitNames)}</div></div>`),{waitUntil:'load'});
    await p.evaluate(()=>document.fonts.ready); await p.screenshot({path:`${dir}/title.jpg`,type:'jpeg',quality:90}); n++;
    for(const l of s.lines){
      await p.setContent(page(f,s,`<div class="mid"><div class="chip">${SLOT[l.slot]||l.slot}</div><div class="en">“${esc(l.en)}”</div><div class="nat" dir="auto">${esc(l.native)}</div><div class="lit">${esc(l.translit)}</div></div>`),{waitUntil:'load'});
      await p.evaluate(()=>document.fonts.ready); await p.screenshot({path:`${dir}/${l.id}.jpg`,type:'jpeg',quality:90}); n++;
    }
  }
}
await b.close(); console.log(n,'cards');
