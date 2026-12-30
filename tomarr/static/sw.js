/* Tomarr sans réseau. Ce programme reste dans le navigateur : il garde l'application, et sert les livres que l'on a choisi de garder.
   Il ne touche qu'à quatre choses : la page, ses fichiers, « qui suis-je », et les adresses marquées « hors=1 ». Tout le reste passe sans lui. */
const EDITION = "__EDITION__", FICHIERS = __FICHIERS__, COQUILLE = "tomarr-coquille-" + EDITION, MEMOIRE = "tomarr-memoire", PREFIXE = `/v/${EDITION}/`;

self.addEventListener("install", e => e.waitUntil((async () => {
  const c = await caches.open(COQUILLE);
  await c.addAll([new Request("/", { cache: "reload" }), ...FICHIERS.map(f => PREFIXE + f)]);
  await self.skipWaiting();
})()));
self.addEventListener("activate", e => e.waitUntil((async () => {
  for (const n of await caches.keys()) if (n.startsWith("tomarr-coquille-") && n !== COQUILLE) await caches.delete(n);
  await self.clients.claim();
})()));

/* le réseau d'abord, mais pas indéfiniment : une réponse du serveur en panne vaut une absence */
async function reseau(r, ms) {
  const a = new AbortController(), t = setTimeout(() => a.abort(), ms);
  try { const x = await fetch(r, { signal: a.signal }); if (x.status >= 500) throw new Error("panne"); return x; } finally { clearTimeout(t); }
}
async function page(r) {
  const la = await (await caches.open(COQUILLE)).match("/");
  if (!la) return fetch(r);
  try { return await reseau(r, 5000); } catch { return la; }
}
async function fichier(r, p) { return await (await caches.open(COQUILLE)).match(p) || fetch(r); }
/* le nom, la teinte, les droits : de quoi ouvrir Tomarr sans réseau. Oublié dès que l'on se déconnecte */
async function etat(r) {
  const c = await caches.open(MEMOIRE), la = await c.match("/api/etat");
  let x; try { x = la ? await reseau(r, 7000) : await fetch(r); } catch (y) { if (la) return la; throw y; }
  if (x.ok) try {
    const j = await x.clone().json();
    if (j.connecte) await c.put("/api/etat", new Response(JSON.stringify(j), { headers: { "Content-Type": "application/json", "X-Hors": "1" } })); else await c.delete("/api/etat");
  } catch { /* plus de place : on fera sans */ }
  return x;
}
async function duLivre(r, u, id) {
  const p = u.pathname, c = await caches.open("tomarr-livre-" + id);
  if (/\/son\/\d+$/.test(p)) return son(r, c, p);
  const la = await c.match(p);
  if (/^\/api\/livre\/\d+(\/pages)?$/.test(p)) { if (!la) return fetch(r); try { return await reseau(r, 5000); } catch { return la; } }  // sa fiche peut avoir changé
  if (!la) return fetch(r);
  const v = u.searchParams.get("v"), sienne = la.headers.get("X-V");
  if (v && sienne && v !== sienne) try { return await reseau(r, 8000); } catch { /* mieux vaut la page d'avant que rien */ }
  return la;
}
/* un livre audio est gardé par morceaux : on n'en lit jamais plus de deux mégas à la fois, même sur un téléphone */
async function son(r, c, p) {
  const t = await (await c.match(p + "/taille"))?.json(); if (!t) return fetch(r);
  const m = /bytes=(\d*)-(\d*)/.exec(r.headers.get("range") || ""); let a = 0, z = t.total - 1;
  if (m && m[1]) { a = +m[1]; if (m[2]) z = Math.min(z, +m[2]); } else if (m && m[2]) a = Math.max(0, t.total - +m[2]);
  if (a > z) return new Response(null, { status: 416, headers: { "Content-Range": `bytes */${t.total}` } });
  let ou = a;
  const flux = new ReadableStream({ async pull(s) {
    const n = Math.floor(ou / t.bout), x = await c.match(`${p}/bout/${n}`); if (!x) return s.error(new Error("morceau absent"));
    const b = new Uint8Array(await x.arrayBuffer()), d = n * t.bout, q = b.subarray(ou - d, Math.min(b.length, z + 1 - d));
    if (!q.length) return s.error(new Error("morceau vide")); s.enqueue(q); ou += q.length; if (ou > z) s.close();
  } });
  return new Response(flux, { status: m ? 206 : 200, headers: { "Content-Type": t.type, "Accept-Ranges": "bytes", "Content-Length": String(z - a + 1), ...(m ? { "Content-Range": `bytes ${a}-${z}/${t.total}` } : {}) } });
}
self.addEventListener("fetch", e => {
  const r = e.request; if (r.method !== "GET") return;
  const u = new URL(r.url); if (u.origin !== location.origin) return;
  if (r.mode === "navigate") { if (u.pathname === "/") e.respondWith(page(r)); return; }
  if (u.pathname.startsWith(PREFIXE)) return e.respondWith(fichier(r, u.pathname));
  if (u.pathname === "/api/etat") { if (!u.search) e.respondWith(etat(r)); return; }
  const m = u.searchParams.get("hors") === "1" && /^\/api\/(?:livre|couverture)\/(\d+)(?:\/|$)/.exec(u.pathname);
  if (m) e.respondWith(duLivre(r, u, m[1]));
});
