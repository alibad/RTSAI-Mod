import fs from 'fs'; import path from 'path'; import { fileURLToPath } from 'url'; import { createRequire } from 'module';
// ESM imports ignore NODE_PATH, so resolve Playwright through require (which honours it).
const { chromium } = createRequire(import.meta.url)('playwright');
// Subtitle cards for tools/voice-candidates.py films. Usage: node tools/voice-candidate-cards.mjs <out folder>
// Needs Playwright's Chromium (resolvable from this folder, e.g. NODE_PATH pointing at RTSAI-WebGame/node_modules).
const ROOT=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const SCRIPTS=`${ROOT}/docs/voice-scripts`, ICONS=`${ROOT}/mods/rtsai/modern-factions/icons`, MF=`${ROOT}/mods/rtsai/modern-factions`;
const OUT=process.argv[2]||'cards';
const cat=JSON.parse(fs.readFileSync(`${ROOT}/catalog/factions.json`,'utf8'));
const fac=Object.fromEntries(cat.factions.map(f=>[f.id,f]));
const css='';const _unused=['inter/400.css','inter/700.css','inter/800.css','noto-sans-arabic/400.css','noto-sans-arabic/700.css','noto-sans-hebrew/400.css','noto-sans-hebrew/700.css','noto-sans-sc/400.css','noto-sans-sc/700.css'];
const names={};
for(const x of fs.readdirSync(MF).filter(x=>x.endsWith('messages.ftl'))){
  for(const m of fs.readFileSync(`${MF}/`+x,'utf8').matchAll(/^[a-z0-9]+-(r2[a-z0-9]+)-name = (.+)$/gm)) names[m[1]]=m[2].trim();
}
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
for(const file of fs.readdirSync(SCRIPTS).filter(x=>x.endsWith('.json'))){
  const d=JSON.parse(fs.readFileSync(`${SCRIPTS}/${file}`,'utf8')); const f=fac[d.faction];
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
