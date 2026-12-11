/* SheetPlayer Service Worker：把应用外壳（player.html + pdf.js + 图标）缓存下来，离线可用。
   每次发布改动记得 bump VER，旧缓存会在 activate 时清掉。
   VER 还要跟 player.html 里的 BUILD 一起 bump（同一个号）：曲目库管理面板里那行「构建 vNN」
   是手机上唯一能看出"跑的是不是新页面"的地方，两边对不上就没法判断 */
const VER='v101';
const CACHE='sheetplayer-'+VER;
/* CMap 单独一个缓存、跨版本保留：169 个文件 1.7MB，每次发版都重下太亏。
   也不能塞进 ASSETS 预缓存——addAll 一个失败就整个 install 失败，
   而一份谱子实际只用到一两个。
   换 pdf.js / cmaps 版本时把名字里的数字加一（旧的那个会被 activate 清掉） */
const CMAPS='sheetplayer-cmaps-1';
const ASSETS=['./','./index.html','./player.html','./manifest.json',
  './lib/fflate.min.js','./lib/pdf.min.js','./lib/pdf.worker.min.js',
  './icon-192.png','./icon-512.png','./icon-512-maskable.png'];

self.addEventListener('install',e=>{
  e.waitUntil(caches.open(CACHE).then(c=>c.addAll(ASSETS)).then(()=>self.skipWaiting()));
});
self.addEventListener('activate',e=>{
  e.waitUntil((async()=>{
    for(const k of await caches.keys())
      if(k.startsWith('sheetplayer-')&&k!==CACHE&&k!==CMAPS)await caches.delete(k);
    await self.clients.claim();
    /* 新缓存就位后告诉已经开着的页面：它跑的还是旧页面。
       页面拿 ver 跟自己的 BUILD 比，相同就不提示（首次安装正是这样） */
    for(const c of await self.clients.matchAll({type:'window'}))
      c.postMessage({type:'sp-update',ver:VER});
  })());
});
/* 页面装上消息监听之前，activate 那条 sp-update 可能已经发过了——
   所以页面加载后还会主动问一次「你是哪一版」 */
self.addEventListener('message',e=>{
  if(e.data&&e.data.type==='sp-which'&&e.source)
    e.source.postMessage({type:'sp-version',ver:VER});
});

// 导航缓存按**实际网址**存（去掉 ?query）——不再一律写进 './player.html'。
// 原来那个键会把 index.html、design-preview.html 都盖到播放器头上：
// 打开过程中掉线时 index.html 被存成 player.html，而 index.html 自己又跳去
// player.html，于是一直跳（实测 3 秒 308 次）；断网打开还会显示错页面。
const bare=req=>{const u=new URL(req.url);u.search='';u.hash='';return new Request(u.href)};
// 只缓存真正能用的整页/整文件：失败页、跳转响应、206 分片一律不存
const cacheable=r=>!!r&&r.status===200&&r.type==='basic'&&!r.redirected;

function offlinePage(){
  return new Response(
    '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'+
    '<title>SheetPlayer 离线</title><body style="margin:0;background:#0e1116;color:#ddd;'+
    'font:16px/1.6 system-ui,sans-serif;padding:12vh 8vw">'+
    '<h1 style="color:#f2b04a;font-size:20px">这个页面还没有离线副本</h1>'+
    '<p>联网打开过的页面（比如播放器）断网也能直接打开；这一页还没打开过，需要先联网一次。</p>'+
    '<p><a href="./player.html" style="color:#f2b04a">打开播放器</a></p>',
    {status:503,headers:{'Content-Type':'text/html;charset=utf-8'}});
}

/* 页面导航：**缓存优先**。断网/弱网时 0.1 秒就能开——原来网络优先且没有超时，
   手机上每次启动都要先连 github.io（实测 2–10 秒），弱网时干脆卡着不返回，
   「必须联网才能访问」的观感就是这么来的。
   新版本靠两条路发现：①浏览器导航时检查 sw.js（VER 变了就换整个缓存，见 activate）
   ②下面的后台核对；两条路都会发 sp-update，由页面提示「点此刷新」。 */
async function navigation(req){
  const cache=await caches.open(CACHE);
  const key=bare(req);
  // 更新按钮带 ?_fresh=，强制走一次网络（拿到就更新缓存）；断网时仍退回缓存
  if(new URL(req.url).searchParams.has('_fresh')){
    try{const resp=await fetch(req);if(cacheable(resp))await cache.put(key,resp.clone());return resp}
    catch(err){return (await cache.match(req,{ignoreSearch:true}))||offlinePage()}
  }
  const hit=await cache.match(req,{ignoreSearch:true});
  if(hit){revalidate(cache,key,req);return hit}
  // 没有缓存（第一次访问 / 新页面）：只能联网，失败就给一张读得懂的说明页，
  // **绝不拿别的页面顶替**（那正是无限跳转的来源）
  try{const resp=await fetch(req);if(cacheable(resp))await cache.put(key,resp.clone());return resp}
  catch(err){return offlinePage()}
}

/* 后台核对一次。带上缓存里的 ETag：没改过就是一个几乎不花流量的小 304；
   改了才换缓存并通知页面（文本没变就不打扰）。
   这里不用导航的 Request 构造新请求——navigate 模式的 Request 不能拿来再构造。 */
function revalidate(cache,key,req){
  (async()=>{
    const old=await cache.match(key);
    const etag=old&&old.headers.get('etag');
    const init={cache:'no-store'};
    if(etag)init.headers={'if-none-match':etag};
    const resp=await fetch(req.url,init);
    if(resp.status===304||!cacheable(resp))return;
    const a=old?await old.text():'',b=await resp.clone().text();
    if(a===b)return;
    await cache.put(key,resp);
    for(const c of await self.clients.matchAll({type:'window'}))
      c.postMessage({type:'sp-update',ver:null});
  })().catch(()=>{});
}

self.addEventListener('fetch',e=>{
  const req=e.request;
  if(req.method!=='GET')return;
  const url=new URL(req.url);
  if(url.origin!==location.origin)return;

  if(req.mode==='navigate'){
    e.respondWith(navigation(req));
    return;
  }
  // CMap：按需取，取到就存进 CMAPS（跨版本保留）。存下来之后离线也画得出中文批注
  if(url.pathname.includes('/cmaps/')){
    e.respondWith((async()=>{
      const c=await caches.open(CMAPS);
      const hit=await c.match(req);
      if(hit)return hit;
      try{const resp=await fetch(req);if(cacheable(resp))await c.put(req,resp.clone());return resp}
      catch(err){return new Response('',{status:503})}
    })());
    return;
  }
  // 静态资源：缓存优先；没预缓存到的（比如以后新增的页面/资源）取到后就地存下
  e.respondWith((async()=>{
    const hit=await caches.match(req);
    if(hit)return hit;
    try{
      const resp=await fetch(req);
      if(cacheable(resp)){const c=await caches.open(CACHE);await c.put(req,resp.clone())}
      return resp;
    }catch(err){return new Response('',{status:503})}
  })());
});
