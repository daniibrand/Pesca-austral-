// Pesca Austral – funciona sin señal.
// App y librerías: se guardan al instalar. Mareas y clima: primero red, si no hay señal usa lo último guardado.
const V='pa-v10';
const APP=['./','index.html','manifest.webmanifest','vendor/suncalc.js','icons/icon-192.png','icons/icon-512.png','data/mareas.json'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(V).then(c=>c.addAll(APP)).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==V).map(x=>caches.delete(x)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{
  const u=new URL(e.request.url);
  if(e.request.method!=='GET'||u.pathname.endsWith('version.json'))return;
  const red=u.pathname.endsWith('mareas.json')||u.hostname.endsWith('open-meteo.com')||u.pathname.endsWith('/')||u.pathname.endsWith('index.html');
  if(red){
    e.respondWith(fetch(e.request).then(r=>{if(r.ok){const c=r.clone();caches.open(V).then(x=>x.put(e.request,c))}return r})
      .catch(()=>caches.match(e.request,{ignoreSearch:u.pathname.endsWith('mareas.json')})));
  }else{
    e.respondWith(caches.match(e.request).then(m=>m||fetch(e.request).then(r=>{if(r.ok||r.type==='opaque'){const c=r.clone();caches.open(V).then(x=>x.put(e.request,c))}return r})));
  }
});
