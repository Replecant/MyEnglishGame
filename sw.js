// Cache only this app shell. Auth and progress requests must always bypass this cache.
const cacheName='myenglish-shell-v1'
const root=new URL('./',self.registration.scope).href
self.addEventListener('install',event=>event.waitUntil(
 caches.open(cacheName).then(cache=>cache.add(new URL('index.html',root).href))
))
self.addEventListener('activate',event=>event.waitUntil(self.clients.claim()))
self.addEventListener('fetch',event=>{
 const url=new URL(event.request.url)
 url.search=''
 if(event.request.mode!=='navigate'||![root,root+'index.html'].includes(url.href))return
 event.respondWith((async()=>{
  const cache=await caches.open(cacheName)
  try{
   const response=await fetch(event.request)
   if(response.ok&&response.headers.get('content-type')?.includes('text/html')){
    try{await cache.put(root+'index.html',response.clone())}catch{}
   }
   return response
  }catch{
   return (await cache.match(root+'index.html'))||Response.error()
  }
 })())
})
