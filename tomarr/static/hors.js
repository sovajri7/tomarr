import { S, h, api, annoncer, majuscule, icone, image, cadre, couleur, aller, afficher, retour, pluriel, taille, tirages, num, moi, lire as ouvrirLivre, mesure, fenetre, oublierEcrans, delai, admin } from "./outils.js";

/* ---------- lire sans réseau : ce qui est gardé sur cet appareil ---------- */
const INDEX = "tomarr-hors", AILLEURS = "tomarr-ici-", BOUT = 2 << 20, cache = id => "tomarr-livre-" + id;
/* un navigateur ne garde rien pour une adresse en http : il faut l'adresse en https */
export const possible = () => isSecureContext && "caches" in window && !!navigator.serviceWorker;
const sure = () => S.etat?.sure ? S.etat.sure.replace(/\/$/, "") + "/" + location.hash : "";
const POURQUOI = "Tu as ouvert Tomarr à une adresse qui commence par http. Un navigateur ne garde des livres que pour une adresse sécurisée, en https.";
const versSure = () => sure() ? h("a", { class: "bouton", href: sure() }, "Ouvrir l'adresse sécurisée") : admin() && h("button", { type: "button", class: "bouton", onclick: () => { document.querySelector("dialog[open]")?.close(); aller({ vue: "reglages" }); } }, "Ouvrir les réglages");
const suite = () => sure() ? "Tu devras peut-être t'y connecter une fois." : admin() ? "Donne à Tomarr une adresse en https, puis indique-la dans les réglages." : "Demande-la à la personne qui t'a invité.";
function expliquer() {
  const d = fenetre("Télécharger dans Tomarr", { class: "etroite" });
  d.append(h("header", {}, h("h2", {}, "Il faut l'adresse sécurisée")), h("div", { class: "corps" }, h("p", {}, POURQUOI), h("p", { class: "dit" }, suite())), h("footer", {}, versSure() || null, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer")));
  d.showModal();
}
const lireIndex = () => { try { const j = JSON.parse(localStorage.getItem(INDEX)); return j?.livres ? j : { qui: null, livres: {} }; } catch { return { qui: null, livres: {} }; } };
let T = lireIndex();
/* relu juste avant d'écrire : deux onglets ouverts ne s'effacent pas l'un l'autre */
function noter(f) { T = lireIndex(); f(T.livres); T.qui = moi().id ?? T.qui; try { localStorage.setItem(INDEX, JSON.stringify(T)); } catch { /* navigation privée */ } prevenir(); }
addEventListener("storage", e => { if (e.key === INDEX) { T = lireIndex(); prevenir(); } });
const suiveurs = new Set(), prevenir = () => { compter(); suiveurs.forEach(f => f()); };
/* dans le menu : combien de livres sont en chemin vers cet appareil */
export function compter() { const n = Object.values(T.livres).filter(x => !x.complet && !x.erreur).length; for (const b of document.querySelectorAll(".en-chemin")) { b.hidden = !n; b.textContent = n; b.title = "En chemin vers cet appareil"; } }
/* `noeud` se met à jour tant qu'il est dans la page */
export function suivreHors(noeud, f) { const g = () => noeud.isConnected ? f() : pose && suiveurs.delete(g); let pose = false; setTimeout(() => { pose = true; }, 5000); suiveurs.add(g); }

export const gardes = () => Object.values(T.livres);
export const etatHors = id => T.livres[id] || null;
export const garde = id => !!T.livres[id]?.complet;
/* l'adresse que le programme du navigateur sait servir depuis l'appareil */
export const adresseHors = (id, u) => garde(id) ? u + (u.includes("?") ? "&" : "?") + "hors=1" : u;
export const iciHors = id => T.livres[id]?.ici || null;
export function poserIci(id, position, part) { if (T.livres[id]) noter(l => { if (l[id]) l[id].ici = { position, part, quand: Date.now() / 1000 }; }); }

/* ---------- garder ---------- */
const file = []; let cours = null, veille = null;
const pause = ms => new Promise(r => setTimeout(r, ms)), fini = x => x.name === "AbortError", pleine = x => x.name === "QuotaExceededError" || /quota/i.test(x.message || "");
/* `l` : [{ id, titre, serie, cle, dessin, numero, genre, image }] */
export async function garder(l) {
  l = l.filter(x => !garde(x.id)); if (!l.length) return;
  navigator.storage?.persist?.().catch(() => {});  // demande au navigateur de ne pas faire le ménage là-dedans
  noter(t => { for (const x of l) t[x.id] = { faits: 0, total: 0, octets: 0, complet: false, quand: Date.now() / 1000, ...(t[x.id] || {}), ...x, erreur: "" }; });
  for (const x of l) if (cours?.id !== x.id && !file.includes(x.id)) file.push(x.id);
  tourner();
}
export async function retirer(ids) {
  for (const id of ids) { const k = file.indexOf(id); if (k >= 0) file.splice(k, 1); if (cours?.id === id) cours.stop.abort(); }
  noter(t => { for (const id of ids) delete t[id]; });
  for (const id of ids) await caches.delete(cache(id));
}
async function tourner() {
  if (cours || !file.length) return;
  const garderEveille = async () => { try { if (document.visibilityState === "visible" && (!veille || veille.released)) veille = await navigator.wakeLock?.request("screen"); } catch { /* l'écran s'éteindra comme d'habitude */ } };
  garderEveille(); document.addEventListener("visibilitychange", garderEveille);
  while (file.length) {
    const id = file.shift(); if (!T.livres[id]) continue;
    cours = { id, stop: new AbortController() }; prevenir();
    try { await prendre(id, cours.stop.signal); } catch (x) {
      if (T.livres[id] && !fini(x)) {
        const coupe = x.coupe || S.hors || !navigator.onLine, dit = pleine(x) ? "Il n'y a plus assez de place sur cet appareil." : coupe ? "" : majuscule(x.message);
        noter(t => { if (t[id]) t[id].erreur = dit; });
        if (pleine(x)) { file.length = 0; annoncer(dit, true); }
        else if (coupe) { file.length = 0; perdu(); setTimeout(reprendreHors, 30000); }  // tout reprendra quand la connexion reviendra, là où c'en était
      }
      if (!T.livres[id]) await caches.delete(cache(id));
    }
    cours = null;
  }
  document.removeEventListener("visibilitychange", garderEveille); veille?.release?.().catch(() => {}); veille = null; prevenir();
}
async function chercher(u, signal, tete) {
  for (let k = 0; ; k++) {
    const w = delai(signal, 60000);
    try {
      const x = await fetch(u, { signal: w.signal, ...(tete ? { headers: tete } : {}) });
      if (x.ok) return new Response(await x.blob(), { headers: x.headers }); if (x.status === 401) { S.demarrer(); throw new DOMException("", "AbortError"); }
      if (x.status < 500 && x.status !== 429) throw Object.assign(new Error((await x.json().catch(() => ({}))).detail || "Une page manque."), { net: true });
      throw new Error("Le serveur ne répond pas.");
    } catch (y) {
      const x = fini(y) && w.tard() ? new Error("La connexion est trop lente.") : y; if (fini(x) || x.net || k >= 5) throw x.net || fini(x) ? x : Object.assign(new Error("La connexion est coupée."), { coupe: true }); await pause(400 * 2 ** k); if (signal.aborted) throw new DOMException("", "AbortError");
    } finally { w.fin(); }
  }
}
async function prendre(id, signal) {
  const d = await (await chercher(`/api/livre/${id}/pages`, signal)).json(), avant = T.livres[id];
  if (avant.v && avant.v !== d.v) await caches.delete(cache(id));  // le fichier a été remplacé : on repart de zéro
  const c = await caches.open(cache(id)), base = `/api/livre/${id}`;
  let octets = 0, faits = 0, total = 0, vu = 0, manque = 0; const pieces = new Set();
  const poser = async (cle, corps, type) => { if (signal.aborted) throw new DOMException("", "AbortError"); await c.put(cle, new Response(corps, { headers: { "Content-Type": type || "application/octet-stream", "X-V": d.v } })); };
  const compte = force => { if (!force && performance.now() - vu < 700) return; vu = performance.now(); noter(t => { if (t[id]) Object.assign(t[id], { faits, total, octets, v: d.v }); }); };
  const image_ = async (cle, u) => {
    let x = await c.match(cle), b;
    if (x) b = await x.blob(); else {
      try { x = await chercher(u, signal); } catch (y) { if (!y.net) throw y; manque++; faits++; return; }  // une page abîmée dans le livre le reste ici
      b = await x.blob(); await poser(cle, b, x.headers.get("Content-Type"));
    }
    octets += b.size; faits++; compte();
  };
  const large = Math.min(screen.width, screen.height) * Math.min(devicePixelRatio || 1, 3) <= 1250 && Math.max(screen.width, screen.height) < 1000 ? 1200 : 1600;
  const l = [];
  if (d.genre === "son") {
    for (const k of d.son.pistes.keys()) {
      const p = `${base}/son/${k}`; let t = await (await c.match(p + "/taille"))?.json();
      if (!t) { const x = await chercher(p, signal, { Range: "bytes=0-1" }), n = +(/\/(\d+)$/.exec(x.headers.get("Content-Range") || "") || [])[1]; await x.arrayBuffer(); if (!n) throw new Error("Ce livre audio ne se garde pas."); t = { total: n, type: x.headers.get("Content-Type"), bout: BOUT }; await poser(p + "/taille", JSON.stringify(t), "application/json"); }
      for (let n = 0; n * t.bout < t.total; n++) l.push(async () => {
        const cle = `${p}/bout/${n}`, a = n * t.bout, z = Math.min(t.total, a + t.bout) - 1;
        if (!await c.match(cle)) { const b = await (await chercher(p, signal, { Range: `bytes=${a}-${z}` })).blob(); if (b.size !== z - a + 1) throw new Error("Un morceau est arrivé incomplet."); await poser(cle, b, t.type); }
        octets += z - a + 1; faits++; compte();
      });
    }
  } else if (d.genre === "texte") {
    for (let k = 0; k < d.texte.chapitres; k++) l.push(async () => {
      const cle = `${base}/texte/${k}`; let j = await (await c.match(cle))?.json();
      if (!j) { j = await (await chercher(cle, signal)).json(); j.html = j.html.replace(/(src="\/api\/livre\/\d+\/piece\/[^"?]+)"/g, '$1?hors=1"'); await poser(cle, JSON.stringify(j), "application/json"); }
      octets += j.html.length; faits++; for (const m of j.html.matchAll(/src="(\/api\/livre\/\d+\/piece\/[^"?]+)/g)) { const u = m[1].replaceAll("&amp;", "&"); if (!pieces.has(u)) { pieces.add(u); total++; l.push(() => image_(new URL(u, location.origin).pathname, u)); } } compte();
    });
  } else for (let k = 1; k <= d.pages; k++) l.push(() => image_(`${base}/page/${k}`, `${base}/page/${k}?l=${large}&v=${d.v}`));
  total = l.length; compte(true);
  /* quatre à la fois ; la première qui échoue pour de bon arrête les autres */
  let k = 0, rate = null;
  await Promise.all([0, 1, 2, 3].map(async () => { while (k < l.length && !rate) { try { await l[k++](); } catch (x) { rate ||= x; } } }));
  if (rate) throw rate;
  if (manque > 2 && manque > total / 20) throw new Error("Trop de pages manquent dans ce livre.");
  if (d.image) try { const u = new URL(d.image, location.origin), x = await chercher(u.pathname + u.search, signal); await poser(u.pathname, await x.blob(), x.headers.get("Content-Type")); } catch (x) { if (fini(x)) throw x; }
  await poser(base + "/pages", JSON.stringify(d), "application/json");
  noter(t => { if (t[id]) Object.assign(t[id], { faits, total, octets, v: d.v, complet: true, erreur: "", image: d.image, titre: d.titre, serie: d.serie, numero: d.numero, genre: d.categorie, auteur: d.auteur, ici: d.ici || t[id].ici || null }); });
}
/* certains navigateurs refusent un son servi par morceaux : on le leur rend d'un seul tenant, sans le charger en mémoire */
export async function sonHors(id, piste) {
  if (!garde(id)) return null; const c = await caches.open(cache(id)), p = `/api/livre/${id}/son/${piste}`, t = await (await c.match(p + "/taille"))?.json(), l = []; if (!t) return null;
  for (let n = 0; n * t.bout < t.total; n++) { const x = await c.match(`${p}/bout/${n}`); if (!x) return null; l.push(await x.blob()); }
  return URL.createObjectURL(new Blob(l, { type: t.type }));
}
/* un livre remplacé ou corrigé depuis : la copie se refait toute seule */
export function rafraichirHors(d) { const x = T.livres[d.id]; if (x?.complet && x.v !== d.v && !S.hors) { noter(t => { if (t[d.id]) t[d.id].complet = false; }); garder([{ id: d.id }]); } }

/* ---------- la connexion s'en va, puis revient ---------- */
let essai = null, voulu = null;
const direct = async ms => { const a = new AbortController(), t = setTimeout(() => a.abort(), ms); try { const x = await fetch("/api/etat?direct=1", { signal: a.signal, cache: "no-store" }); return x.ok ? await x.json() : null; } catch { return null; } finally { clearTimeout(t); } };
function bandeau() {
  const la = document.getElementById("sans-reseau"); if (!S.hors) return la?.remove(); if (la) return;
  const tete = document.querySelector(".toile>.tete"); if (!tete) return;
  tete.after(h("div", { id: "sans-reseau", role: "status" }, icone("nuage"), h("span", {}, "Pas de connexion"), S.ecran?.vue !== "hors" && gardes().some(x => x.complet) && h("button", { type: "button", class: "lien", onclick: () => aller({ vue: "hors" }) }, "Lire mes téléchargements")));
}
export function horsLigne(oui) {
  requestAnimationFrame(compter);
  if (!!S.hors === oui) return bandeau();
  S.hors = oui; bandeau(); prevenir(); clearInterval(essai); if (oui) essai = setInterval(revenir, 15000);
}
async function revenir() {
  if (!S.hors) return; const j = await direct(6000); if (!j || !S.hors) return;
  horsLigne(false); if (!j.connecte) return S.demarrer();
  S.etat = j; oublierEcrans(); rendre(); reprendreHors();
  if (S.ecran?.vue === "hors" && voulu && !document.querySelector(".liseuse")) { const e = voulu; voulu = null; afficher(e); }
}
let doute = null;
export async function perdu() { if (S.hors || doute || !S.etat?.connecte) return; doute = direct(5000); const j = await doute; doute = null; if (!j) horsLigne(true); }
S.perdu = perdu;
addEventListener("offline", () => S.etat?.connecte && horsLigne(true)); addEventListener("online", revenir);
/* sans réseau, seules deux pages ont quelque chose à montrer */
S.sansReseau = e => { if (["hors", "lire"].includes(e.vue)) return e; voulu = e; return { vue: "hors", cle: e.cle }; };

/* où l'on s'est arrêté sans réseau : rendu au serveur avec l'heure, la lecture la plus récente l'emporte */
export async function rendre() {
  for (const cle of Object.keys(localStorage).filter(k => k.startsWith(AILLEURS))) {
    let v; try { v = JSON.parse(localStorage.getItem(cle)); } catch { localStorage.removeItem(cle); continue; }
    if (v?.qui !== moi().id) continue;
    const { position, part, genre, quand } = v; try { await api(`livre/${cle.slice(AILLEURS.length)}/position`, "PUT", { position, part, genre, quand }); localStorage.removeItem(cle); } catch (x) { if (x.code === 404) localStorage.removeItem(cle); else return; }
  }
}
export function reprendreHors() { if (!possible() || S.hors) return; const l = gardes().filter(x => !x.complet && !x.erreur); if (l.length) garder(l.map(x => ({ id: x.id }))); }
/* se déconnecter, ou laisser la place à quelqu'un d'autre : rien ne reste sur l'appareil */
export async function toutOublier() {
  file.length = 0; cours?.stop.abort(); T = { qui: null, livres: {} }; try { localStorage.removeItem(INDEX); for (const k of Object.keys(localStorage)) if (k.startsWith(AILLEURS)) localStorage.removeItem(k); } catch { /* navigation privée */ }
  if ("caches" in window) for (const n of await caches.keys()) if (n.startsWith("tomarr-livre-") || n === "tomarr-memoire") await caches.delete(n); prevenir();
}
/* au démarrage : à qui sont ces livres, et sont-ils toujours là ? */
export async function verifierHors() {
  if (!possible()) return;
  navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" }).catch(() => {});
  T = lireIndex(); if (T.qui !== null && T.qui !== moi().id) await toutOublier();
  /* à la première visite, « qui suis-je » a été demandé avant que le programme soit là pour l'entendre */
  if (!S.hors) caches.open("tomarr-memoire").then(c => c.put("/api/etat", new Response(JSON.stringify(S.etat), { headers: { "Content-Type": "application/json", "X-Hors": "1" } }))).catch(() => {});
  const la = new Set(await caches.keys()), partis = gardes().filter(x => x.complet && !la.has(cache(x.id)));
  if (partis.length) noter(t => { for (const x of partis) delete t[x.id]; });  // le navigateur a fait de la place sans prévenir
  for (const n of la) if (n.startsWith("tomarr-livre-") && !T.livres[n.slice(13)]) caches.delete(n);
  if (!S.hors) { rendre(); reprendreHors(); }
}

/* ---------- les boutons ---------- */
const iphone = () => /iP(hone|ad|od)/.test(navigator.userAgent) || navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1, posee = () => navigator.standalone || matchMedia("(display-mode: standalone)").matches;
const part = x => x.total ? Math.floor(100 * x.faits / x.total) : 0;
export function boutonHors(x) {
  const b = h("button", { type: "button", class: "bouton doux", onclick: async () => {
    if (!possible()) return expliquer();
    const e = etatHors(x.id); if (e?.complet) { await retirer([x.id]); return annoncer("Retiré de tes téléchargements", false, ["Remettre", () => garder([x])]); }
    if (e && !e.erreur) { await retirer([x.id]); return annoncer("Téléchargement arrêté"); } garder([x]); annoncer("Téléchargement lancé", false, ["Voir", () => aller({ vue: "hors" })]); conseil();
  } });
  const peindre = () => { const e = etatHors(x.id); b.classList.toggle("oui", !!e?.complet); b.title = e?.complet ? "Le retirer de cet appareil" : e && !e.erreur ? "Arrêter" : "Le garder dans Tomarr, pour le lire sans réseau"; b.replaceChildren(icone(e?.complet ? "coche" : "telecharger"), h("span", {}, ...(e?.complet ? ["Téléchargé"] : e?.erreur ? ["Reprendre", h("i", { class: "long" }, " le téléchargement")] : e ? e.total ? [h("i", { class: "long" }, "Téléchargement : "), `${part(e)} %`] : [h("i", { class: "long" }, "Téléchargement "), "en attente"] : ["Télécharger"]))); };
  peindre(); suivreHors(b, peindre); return b;
}
function conseil() {
  if (!iphone() || posee() || localStorage.getItem("tomarr-conseil-hors")) return; try { localStorage.setItem("tomarr-conseil-hors", "1"); } catch { /* navigation privée */ }
  const d = fenetre("Sur iPhone et iPad", { class: "etroite" });
  d.append(h("header", {}, h("h2", {}, "Sur iPhone et iPad")), h("div", { class: "corps" }, h("p", {}, "Safari efface ce qu'un site a gardé après sept jours sans visite. Ajoute Tomarr à ton écran d'accueil pour garder tes livres : touche Partager, puis « Sur l'écran d'accueil »."), h("p", { class: "dit" }, "Ouvre ensuite Tomarr depuis cette icône et garde tes livres là : l'icône et Safari ont chacun leur propre place.")), h("footer", {}, h("button", { type: "button", class: "bouton", onclick: () => d.close() }, "Compris")));
  d.showModal();
}
/* une série : combien de tomes prendre d'avance */
export function garderSerie(s, suivant) {
  if (!possible()) return expliquer();
  const mot = mesure(s.livres[0].titre).toLowerCase(), tous = s.livres.filter(x => x.lisible), fiche = x => ({ id: x.id, titre: x.titre, serie: s.nom, cle: s.cle, dessin: s.dessin, numero: x.numero, genre: s.genre, image: x.image }), la = tous.filter(x => etatHors(x.id));
  const k = Math.max(0, tous.findIndex(x => x.id === suivant?.id)), l = tous.slice(k).filter(x => !garde(x.id)), d = fenetre("Télécharger", { class: "etroite" });
  const choix = (nom, dit, f) => h("button", { type: "button", class: "vers", onclick: () => { d.close(); f(); } }, h("i", {}, icone("telecharger")), h("span", {}, h("b", {}, nom), dit && h("small", {}, dit)), icone("droite")), de = x => x.length > 1 ? `Du ${num(x[0].numero)} au ${num(x[x.length - 1].numero)}` : "";
  const prendre = x => { garder(x.map(fiche)); annoncer(`${pluriel(x.length, mot)} à télécharger`, false, ["Voir", () => aller({ vue: "hors" })]); conseil(); };
  d.append(h("header", {}, h("h2", {}, "Télécharger"), h("p", { class: "dit" }, s.nom)), h("div", { class: "corps" }, h("div", { class: "groupe" }, [1, 3, 5, 10].filter(n => n < l.length || n === 1 && l.length === 1).map(n => choix(n > 1 ? `Les ${n} prochains ${mot}s` : `Le ${mot} ${num(l[0].numero)}`, de(l.slice(0, n)), () => prendre(l.slice(0, n)))),
    l.length > 1 && choix(k ? "Tout ce qui me reste à lire" : "Toute la série", `${pluriel(l.length, mot)}, ${de(l).toLowerCase()}`, () => prendre(l)),
    la.length > 0 && h("button", { type: "button", class: "vers", onclick: async () => { d.close(); await retirer(la.map(x => x.id)); annoncer(`${s.nom} : retiré de cet appareil`); } }, h("i", {}, icone("croix")), h("span", {}, h("b", {}, "Tout retirer de cet appareil"), h("small", {}, tirages(la.map(x => x.numero), mot === "tome" ? "T" : "Ch. "))), icone("droite")))),
    h("footer", {}, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer")));
  d.showModal(); if (matchMedia("(hover:none)").matches) document.activeElement?.blur();  // pas de cadre blanc autour du premier choix sur un téléphone
}

/* ---------- la page « Téléchargements » ---------- */
function vueHors() {
  const zone = h("div", {}), dit = h("p", { class: "dit" }), j = cadre("hors", h("div", { class: "page" }, h("div", { class: "titre" }, h("div", {}, h("h1", {}, "Téléchargements"), dit)), zone)); couleur(null); bandeau();
  const enSerie = x => x.serie && !["livre", "audio"].includes(x.genre);
  const carte = (x, seule) => {
    const tome = enSerie(x) ? `${mesure(x.titre)} ${num(x.numero)}` : "", nom = tome && seule !== true ? tome : tome ? x.serie : x.titre, avance = x.ici?.part || 0, e = h("div", { class: "livre garde" + (x.genre === "audio" ? " carre" : "") + (x.complet ? "" : " attend") });
    e.append(h("button", { type: "button", class: "ouvrir", disabled: !x.complet, title: x.complet ? `${x.genre === "audio" ? "Écouter" : "Lire"} ${nom}` : "", onclick: () => ouvrirLivre(x.id, x.genre) }, h("span", { class: "dos" }, image(x.image && x.complet ? adresseHors(x.id, x.image) : x.image, nom, false, "petite", x.auteur), x.complet ? avance > 0 && avance < 99.5 && h("span", { class: "avance" }, h("i", { style: `width:${avance}%` })) : h("span", { class: "avance" }, h("i", { style: `width:${part(x)}%` })), avance >= 99.5 && h("i", { class: "lu", title: "Lu" }, icone("coche"))),
      h("span", { class: "nom" }, nom), h("span", { class: "qui" + (x.erreur ? " ko" : "") }, x.erreur || (tome && seule === true ? tome : x.complet ? taille(x.octets) : x.total ? `${part(x)} %` : "En attente"))), h("button", { type: "button", class: "rond oter", title: "Retirer de cet appareil", "aria-label": `Retirer ${nom} de cet appareil`, onclick: () => { retirer([x.id]); annoncer("Retiré de tes téléchargements", false, S.hors ? null : ["Remettre", () => garder([x])]); } }, icone("croix"))); return e;
  };
  let vu = "";
  async function peindre() {
    if (j !== S.jeton) return; const l = gardes(), prets = l.filter(x => x.complet), routes = l.filter(x => !x.complet).sort((a, b) => (a.serie || a.titre).localeCompare(b.serie || b.titre, "fr") || (a.numero ?? 0) - (b.numero ?? 0)), lus = prets.filter(x => (x.ici?.part || 0) >= 99.5), signe = !!S.hors + JSON.stringify(l.map(x => [x.id, x.complet, x.erreur, part(x), x.total > 0])); if (signe === vu) return; vu = signe;
    dit.textContent = !possible() ? "" : prets.length ? `${pluriel(prets.length, "livre")} sur cet appareil, ${taille(prets.reduce((s, x) => s + x.octets, 0))}` : "";
    if (!l.length) return zone.replaceChildren(h("div", { class: "rien" }, h("p", {}, !possible() ? POURQUOI : S.hors ? "Rien n'est téléchargé sur cet appareil. Quand la connexion reviendra, ouvre un livre et touche « Télécharger »." : "Ouvre un livre ou une série et touche « Télécharger ». Il reste dans Tomarr, et tu le lis ou l'écoutes ici, même sans réseau."), !possible() && h("p", { class: "dit" }, suite()), !possible() && versSure(), possible() && !S.hors && h("button", { type: "button", class: "bouton", onclick: () => aller({ vue: "collection" }) }, "Choisir dans la bibliothèque")));
    /* une rangée par série dont on a plusieurs tomes ; le reste ensemble, ce que l'on lit en premier */
    const par = new Map(), quand = l_ => Math.max(...l_.map(x => x.ici?.quand || x.quand || 0)); for (const x of prets) if (enSerie(x)) { if (!par.has(x.serie)) par.set(x.serie, []); par.get(x.serie).push(x); }
    const seuls = prets.filter(x => !enSerie(x) || par.get(x.serie).length < 2).sort((a, b) => quand([b]) - quand([a])); for (const [k, v] of [...par]) if (v.length < 2) par.delete(k);
    const bloc = (titre, l_, outil, seul) => h("section", { class: "bloc" }, h("div", { class: "bloc-tete" }, titre && h("h2", {}, titre), outil), h("div", { class: "mur serre" + (l_.every(x => x.genre === "audio") ? " carres" : "") }, l_.map(x => carte(x, seul))));
    zone.replaceChildren(...[routes.length && bloc("En chemin", routes, h("span", { class: "dit" }, S.hors ? "La suite quand la connexion reviendra" : "Garde Tomarr ouvert jusqu'à la fin"), true),
      seuls.length && bloc(par.size || routes.length ? "Livres" : "", seuls, null, true),
      ...[...par].sort((a, b) => quand(b[1]) - quand(a[1])).map(([c, l_]) => bloc(c, l_.sort((a, b) => (a.numero ?? 0) - (b.numero ?? 0)), deuxTemps("Retirer la série", `Retirer les ${l_.length} ?`, () => retirer(l_.map(x => x.id))))),
      lus.length > 0 && h("p", { class: "pied" }, deuxTemps(lus.length > 1 ? `Retirer les ${lus.length} livres déjà lus` : "Retirer le livre déjà lu", `Libérer ${taille(lus.reduce((s, x) => s + x.octets, 0))} ?`, () => retirer(lus.map(x => x.id))))].filter(Boolean));
  }
  peindre(); suivreHors(zone, peindre); S.ecran.revenir = () => { vu = ""; peindre(); };
}
function deuxTemps(texte, sur, f) { let arme = 0; const b = h("button", { type: "button", class: "lien", onclick: () => { if (!arme) { arme = 1; b.textContent = sur; b.classList.add("ko"); setTimeout(() => { arme = 0; b.textContent = texte; b.classList.remove("ko"); }, 4000); return; } f(); } }, texte); return b; }
S.vues.hors = vueHors;
