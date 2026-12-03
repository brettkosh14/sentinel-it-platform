'use strict';
(() => {
 const by = id => document.getElementById(id);
 const theme = by('theme-toggle');
 const setTheme = value => { document.documentElement.dataset.theme = value; if(theme) theme.textContent = value === 'dark' ? 'Light theme' : 'Dark theme'; };
 try { setTheme(localStorage.getItem('sentinel-theme') === 'light' ? 'light' : 'dark'); } catch (_) { setTheme('dark'); }
 theme?.addEventListener('click', () => { const value = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; setTheme(value); try { localStorage.setItem('sentinel-theme',value); } catch (_) {} });
 const search = by('nav-search');
 search?.addEventListener('input', () => { let count = 0; document.querySelectorAll('.nav-item').forEach(a => { a.hidden = !a.textContent.toLowerCase().includes(search.value.trim().toLowerCase()); if(!a.hidden) count++; }); by('no-modules').hidden = count !== 0; });
 const menu=by('menu-toggle');
 function openMenu(open){ by('sidebar')?.classList.toggle('open',open); menu?.setAttribute('aria-expanded',String(open)); }
 menu?.addEventListener('click',()=>openMenu(!by('sidebar').classList.contains('open')));
 document.addEventListener('keydown', e=>{ if(e.key==='/'&&!e.ctrlKey&&!e.altKey&&!e.metaKey&&!e.target.matches('input,textarea,select,[contenteditable]')&&search){e.preventDefault();openMenu(true);search.focus();} if(e.key==='Escape')openMenu(false); });
 by('ticket-filter')?.addEventListener('input', e=>{ document.querySelectorAll('#ticket-table tbody tr').forEach(row=>{row.hidden=!row.textContent.toLowerCase().includes(e.target.value.toLowerCase());}); });
 if(!by('overview-live')) return;
 const cpus=[], rams=[];
 const draw=(id,values)=>by(id).setAttribute('points',values.map((v,i)=>`${i*600/39},${150-Math.max(0,Math.min(100,v))*1.5}`).join(' '));
 async function update(){ try { if(document.hidden)return; const response=await fetch('/api/metrics',{cache:'no-store',signal:AbortSignal.timeout(4000)}); if(!response.ok)throw Error('unavailable');const m=await response.json(); const cpu=Number(m.cpu.percent),ram=Number(m.memory.percent),disk=Number(m.disk.percent);if(![cpu,ram,disk].every(Number.isFinite))throw Error('invalid');by('live-cpu').textContent=cpu.toFixed(1)+'%';by('live-ram').textContent=ram.toFixed(1)+'%';by('live-disk').textContent=disk.toFixed(1)+'%';cpus.push(cpu);rams.push(ram);if(cpus.length>40){cpus.shift();rams.shift();}draw('overview-cpu',cpus);draw('overview-ram',rams);by('live-state').textContent='Updated '+new Date().toLocaleTimeString(); }catch(_){by('live-state').textContent='Live readings unavailable · last successful readings may be stale';}finally{setTimeout(update,5000);} } update();
})();
