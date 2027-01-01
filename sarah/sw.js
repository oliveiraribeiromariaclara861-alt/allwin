const C='sarah-v1',F=['./','sarah.jpg','manifest.webmanifest','icon-192.png','icon-512.png'];
addEventListener('install',e=>{skipWaiting();e.waitUntil(caches.open(C).then(c=>c.addAll(F)))});
addEventListener('activate',e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x.startsWith('sarah-')&&x!=C).map(x=>caches.delete(x)))).then(()=>clients.claim())));
// Rede primeiro, para receber novidades; sem internet, usa o que ficou guardado
addEventListener('fetch',e=>{if(e.request.method!='GET'||!e.request.url.startsWith('http'))return;e.respondWith(fetch(e.request).then(r=>{if(r.ok||r.type=='opaque'){const k=r.clone();e.waitUntil(caches.open(C).then(c=>c.put(e.request,k)))}return r}).catch(async()=>await caches.match(e.request)||(e.request.mode=='navigate'?caches.match('./'):Response.error())))});
