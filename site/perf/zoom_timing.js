// Zoom timing harness (owner 2026-12-03 15:25: rerender on zoom should not be noticeable). Paste-able / injected by
// zoom_timing.sh into the live map in a real Firefox. For each wheel step: ms until every tile of both drawn levels
// exists (the moment the view is sharp), and the longest gap between frames (stutter). Results in window.__lqz.
(function(){
  const BASE = 1048576, TEX = 512, ZMAX = 15, m = window.landqMap, cv = document.querySelector('canvas');
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const raf = () => new Promise(r => requestAnimationFrame(r));
  async function origin(){ const d = window.LQ_DATA || 'data/'; return (await fetch(d + 'meta.json?v=' + encodeURIComponent(window.LQ_BUILD||'')).then(r=>r.json())).origin; }
  function missing(OX, OY){ const r = cv.getBoundingClientRect(), W = r.width, H = r.height, dpr = Math.min(2, devicePixelRatio||1), v = m.view;
    const zf = Math.max(0, Math.min(ZMAX, Math.log2(BASE*v.s*dpr/TEX))), za = Math.min(ZMAX-1, Math.floor(zf)), zb = za+1;
    const x0 = v.cx-W/2/v.s, x1 = v.cx+W/2/v.s, y0 = v.cy-H/2/v.s, y1 = v.cy+H/2/v.s; let n = 0;
    for(const z of [za, zb]){ const T = BASE/2**z;
      for(let j=Math.floor((y0-OY)/T); j<=Math.floor((y1-OY)/T); j++) for(let i=Math.floor((x0-OX)/T); i<=Math.floor((x1-OX)/T); i++) if(!m.tiles.has(z+'/'+i+'/'+j)) n++; }
    return n; }
  window.__lqzRun = async function(opts){
    const {cx, cy, s0, steps=10, dy=-300, dwell=1500, gapEvery=0, fast=0} = opts; const [OX, OY] = await origin();
    const out = {steps: [], start: performance.now()}; window.__lqz = out;
    m.view.cx = cx; m.view.cy = cy; m.view.s = s0; cv.dispatchEvent(new WheelEvent('wheel', {deltaY: 0, clientX: 0, clientY: 0, bubbles: true, cancelable: true}));
    const r = cv.getBoundingClientRect(), px = r.left + r.width/2, py = r.top + r.height/2;
    for(let k=0; k<200 && missing(OX, OY); k++) await sleep(50);   // first view settles
    await sleep(dwell);
    for(let k=0; k<steps; k++){
      cv.dispatchEvent(new WheelEvent('wheel', {deltaY: dy, clientX: px, clientY: py, bubbles: true, cancelable: true}));
      const t0 = performance.now(); let last = t0, gap = 0, miss0 = missing(OX, OY);
      if(fast && k < steps-1){ await sleep(fast); out.steps.push({z: +Math.log2(BASE*m.view.s*Math.min(2,devicePixelRatio||1)/TEX).toFixed(2), miss0, missAfter: missing(OX, OY)}); continue; }
      while(missing(OX, OY) && performance.now() - t0 < 15000){ await raf(); const t = performance.now(); gap = Math.max(gap, t-last); last = t; }
      const wait = performance.now() - t0;
      for(let f=0; f<10; f++){ await raf(); const t = performance.now(); gap = Math.max(gap, t-last); last = t; }
      out.steps.push({z: +Math.log2(BASE*m.view.s*Math.min(2,devicePixelRatio||1)/TEX).toFixed(2), miss0, wait: Math.round(wait), gap: Math.round(gap)});
      if(gapEvery) await sleep(gapEvery); else await sleep(dwell); }
    out.total = out.steps.reduce((a,b)=>a+(b.wait||0), 0); out.worst = Math.max(...out.steps.map(s=>s.wait||0)); out.done = true; return out; };
  return 'ok';
})();
