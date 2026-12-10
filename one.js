const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1100,height:1200}});await p.goto('file:///tmp/doodles.html');await p.waitForTimeout(400);
const els=await p.$$('figure');for(const e of els){const t=await e.textContent();if(t.trim()==='us'){const bx=await e.boundingBox();await p.setViewportSize({width:1100,height:1200});}}
await p.evaluate(()=>{document.querySelectorAll('figure').forEach(f=>{if(f.textContent.trim()!=='us')f.remove()});document.querySelectorAll('svg').forEach(s=>{if(s.closest('figure')){s.style.width='220px';s.style.height='220px'}})});
await p.screenshot({path:'us.png',clip:{x:0,y:0,width:1100,height:300}});await b.close()})();
