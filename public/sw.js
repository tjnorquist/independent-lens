const SHELL='independent-lens-shell-v6';
const DATA='independent-lens-edition-v1';
const local=path=>new URL(path,self.registration.scope).href;
const scopePath=new URL(self.registration.scope).pathname;
const files=['./','./index.html','./style.css?v=20261223c','./app.mjs?v=20261223c','./core.mjs','./manifest.webmanifest','./icons/lens.svg','./icons/cover.svg','./icons/lens-192.png','./icons/lens-512.png','./icons/lens-maskable.png','./art/shared-table.svg','./art/daily-newsman.svg?v=20261223c'].map(local);
self.addEventListener('install',e=>e.waitUntil((async()=>{
  const cache=await caches.open(SHELL);await cache.addAll(files);await self.skipWaiting();
})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{
  for(const key of await caches.keys())if(key.startsWith('independent-lens-')&&![SHELL,DATA].includes(key))await caches.delete(key);
  await self.clients.claim();
})()));
self.addEventListener('fetch',e=>{
  if(e.request.method!=='GET')return;
  const url=new URL(e.request.url);
  if(url.origin!==self.location.origin||!url.pathname.startsWith(scopePath))return;
  if(url.pathname===new URL(local('data/feed.json')).pathname || url.pathname.startsWith(new URL(local('data/interests/')).pathname)){
    e.respondWith((async()=>{
      const cache=await caches.open(DATA);const key=url.origin+url.pathname;
      try{const res=await fetch(e.request);if(!res.ok)throw Error();await cache.put(key,res.clone());return res;}
      catch{return await cache.match(key)??Response.error();}
    })());return;
  }
  if(e.request.mode==='navigate'){
    e.respondWith((async()=>{
      try{return await fetch(e.request);}catch{return await caches.match(local('index.html'))??Response.error();}
    })());return;
  }
  if(files.includes(url.href))e.respondWith((async()=>{
    try{const result=await fetch(e.request);if(result.ok){const cache=await caches.open(SHELL);await cache.put(e.request,result.clone());return result;}throw Error();}
    catch{return await caches.match(e.request)??Response.error();}
  })());
});
