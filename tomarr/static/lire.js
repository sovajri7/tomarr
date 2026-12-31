import { S, h, api, annoncer, majuscule, icone, image, fenetre, aller, num, moi, mesure } from "./outils.js";
import { TEXTE, POLICES, PAPIERS, INTER, papierDe, faconDe } from "./personnel.js";
import { poserEtat, biblio } from "./biblio.js";
import { segments } from "./compte.js";
import { adresseHors, garde as surAppareil, iciHors, poserIci, rafraichirHors } from "./hors.js";

/* un tome de manga s'appelle par sa série, un roman par son titre */
export const nomDe = d => d.serie && !["livre", "audio"].includes(d.categorie) ? `${d.serie}, ${mesure(d.titre).toLowerCase()} ${num(d.numero)}` : d.titre;
/* ---------- la page où l'on est : retenue ici, envoyée dès qu'on s'arrête, gardée si le réseau manque ---------- */
const AILLEURS = "tomarr-ici-";
export function memoire(d) {
  let attente = null, dernier = null, envoye = "";
  const partir = async () => {
    clearTimeout(attente); attente = null; if (!dernier) return; const c = JSON.stringify(dernier); if (c === envoye) return; envoye = c; poserIci(d.id, dernier.position, dernier.part);
    poserEtat([d.id], { part: dernier.part, statut: dernier.part >= 99.5 ? "lu" : "encours", quand: Date.now() / 1000 });
    try { const r = await fetch(`/api/livre/${d.id}/position`, { method: "PUT", keepalive: true, headers: { "X-Tomarr": "1", "Content-Type": "application/json" }, body: c }); if (!r.ok) throw 0; localStorage.removeItem(AILLEURS + d.id); }
    catch (x) { envoye = ""; if (x !== 0) S.perdu?.(); try { localStorage.setItem(AILLEURS + d.id, JSON.stringify({ ...dernier, quand: Date.now() / 1000, qui: moi().id })); } catch { /* navigation privée */ } }
  };
  return { poser(position, part) { dernier = { position, part: Math.round(Math.min(100, part) * 10) / 10, genre: d.genre }; if (!attente) attente = setTimeout(partir, 1500); }, partir };
}
export function reprise(d) {
  let l = null; try { l = JSON.parse(localStorage.getItem(AILLEURS + d.id)); } catch { /* rien de gardé */ }
  return [d.ici, iciHors(d.id), l?.qui === moi().id ? l : null].filter(Boolean).sort((a, b) => (b.quand || 0) - (a.quand || 0))[0] || null;  // la plus récente des trois
}

/* ---------- la liseuse : elle se pose par-dessus la page, et la page est toujours là quand on la ferme ---------- */
let ouverte = null;
S.fermerLecture = () => { ouverte?.fermer(); ouverte = null; };
async function vueLire(e) {
  const boite = h("div", { class: "liseuse", tabIndex: -1, role: "dialog", "aria-label": "Lecture" }, h("p", { class: "liseuse-dit" }, "Ouverture…")), direct = !S.ecran?.noeud.isConnected;
  const quitter = () => direct || !(history.length > 1) ? aller({ vue: "livre", id: e.id }, true) : history.back();
  document.body.append(boite); document.body.classList.add("lit"); boite.focus();
  const fins = []; let veille = null;
  const l = ouverte = { fermer() { fins.forEach(f => f()); veille?.release?.().catch(() => {}); if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); boite.remove(); document.body.classList.remove("lit"); } };
  const quand = (cible, nom, f, o) => { cible.addEventListener(nom, f, o); fins.push(() => cible.removeEventListener(nom, f, o)); };
  let d; try { d = await api(adresseHors(e.id, `livre/${e.id}/pages`)); } catch (x) {
    if (ouverte === l) boite.replaceChildren(h("div", { class: "liseuse-dit" }, h("p", {}, majuscule(x.message)), h("div", { class: "pied" }, x.code === 415 && h("a", { class: "bouton", href: `/api/livre/${e.id}/fichier`, download: "" }, "Télécharger"), h("button", { type: "button", class: "bouton doux", onclick: quitter }, "Fermer"))));
    return;
  }
  if (ouverte !== l) return;
  if (S.hors && d.suivant && !surAppareil(d.suivant.id)) d.suivant = null; if (!S.hors) rafraichirHors(d);
  if (d.genre === "son") { l.fermer(); ouverte = null; quitter(); return S.ecouter(e.id); }
  const garde = async () => { try { veille = await navigator.wakeLock?.request("screen"); } catch { /* l'écran s'éteindra comme d'habitude */ } }; garde();
  const m = memoire(d); fins.push(m.partir); quand(document, "visibilitychange", () => document.visibilityState === "hidden" ? m.partir() : garde()); quand(window, "pagehide", m.partir);
  /* les barres : là au début, puis d'un geste au milieu */
  const nom = nomDe(d), outils = h("div", { class: "liseuse-outils" }), bas = h("footer", {}), plein = document.fullscreenEnabled && h("button", { type: "button", class: "rond", title: "Plein écran (F)", "aria-label": "Plein écran", onclick: () => basculer() }, icone("pleinecran"));
  const basculer = () => document.fullscreenElement ? document.exitFullscreen() : boite.requestFullscreen?.().catch(() => {});
  const haut = h("header", {}, h("button", { type: "button", class: "rond", title: "Fermer (Échap)", "aria-label": "Fermer le livre", onclick: quitter }, icone("gauche")), h("b", {}, nom), outils, plein), scene = h("div", { class: "scene" });
  boite.replaceChildren(scene, haut, bas);
  let cache = null; const barres = (oui, temps) => { clearTimeout(cache); boite.classList.toggle("nue", !oui); if (oui && temps) cache = setTimeout(() => !boite.contains(document.activeElement?.closest?.("header,footer")) && barres(false), temps); };
  barres(true, 2600); quand(boite, "pointermove", v => { if (v.pointerType === "mouse" && (v.clientY < 64 || v.clientY > innerHeight - 72)) barres(true, 1800); });
  const suivant = d.suivant && (() => aller({ vue: "lire", id: d.suivant.id }, true));
  /* la dernière page tournée : la suite de la série est à un geste */
  const fin = () => {
    m.partir(); if (boite.querySelector(".fin")) return; barres(true);
    const p = d.suivant && biblio()?.par.get(d.suivant.id), f = h("div", { class: "fin" }, h("div", {}, h("h2", {}, d.serie ? `${mesure(d.titre)} ${num(d.numero)} terminé` : "Terminé"), suivant && h("button", { type: "button", class: "suite-tome", onclick: suivant }, h("span", { class: "vignette" }, image(p?.image, num(d.suivant.numero), true, "petite")), h("span", {}, h("small", {}, "Continuer avec le"), h("b", {}, `tome ${num(d.suivant.numero)}`)), icone("droite")),
      h("div", { class: "pied" }, h("button", { type: "button", class: "bouton" + (suivant ? " doux" : ""), onclick: quitter }, "Fermer le livre"), h("button", { type: "button", class: "lien", onclick: () => f.remove() }, "Revenir à la dernière page"))));
    boite.append(f); (f.querySelector(".suite-tome") || f.querySelector(".bouton")).focus();
  };
  const x = { d, boite, scene, outils, bas, m, quand, fins, barres, fin, ici: reprise(d) };
  const v = d.genre === "texte" ? roman(x) : planches(x);
  quand(document, "keydown", k => {
    if (document.querySelector("dialog[open]") || k.ctrlKey || k.metaKey || k.altKey) return;
    if (k.key === "Escape") { k.preventDefault(); const f = boite.querySelector(".fin"); return f ? f.remove() : quitter(); }
    if (boite.querySelector(".fin") || k.target.closest("input")) return;
    if (k.key === "f") return basculer(); if (k.key === "m") return barres(boite.classList.contains("nue"));
    v.touche(k);
  });
}
/* un doigt qui glisse, ou un clic à gauche, à droite, au milieu */
function gestes({ quand, scene, boite, barres }, { gauche, droite, bouge, libre }) {
  let x0 = null, y0 = 0, glisse = false;
  const zoome = () => (visualViewport?.scale || 1) > 1.04;
  quand(scene, "pointerdown", v => { if (v.pointerType === "mouse" || !v.isPrimary || zoome() || libre?.()) { x0 = null; return; } x0 = v.clientX; y0 = v.clientY; glisse = false; });
  quand(scene, "pointermove", v => { if (x0 === null) return; const dx = v.clientX - x0; if (!glisse && Math.abs(dx) > 12 && Math.abs(dx) > 1.4 * Math.abs(v.clientY - y0)) glisse = true; if (glisse) bouge?.(dx); });
  const lacher = v => { if (x0 === null) return; const dx = v.clientX - x0; x0 = null; if (!glisse) return; bouge?.(0, true); if (v.type === "pointerup" && Math.abs(dx) > Math.min(70, innerWidth * .16)) dx < 0 ? droite() : gauche(); setTimeout(() => { glisse = false; }, 30); };
  quand(scene, "pointerup", lacher); quand(scene, "pointercancel", lacher);
  quand(scene, "click", v => {
    if (glisse || v.composedPath().some(n => n.matches?.("a,button")) || String(getSelection() || "").trim()) return;
    const r = v.clientX / innerWidth; if (libre?.() || r > .3 && r < .7 || zoome()) return barres(boite.classList.contains("nue"));
    r < .5 ? gauche() : droite();
  });
}
const outil = (signe, nom, f) => h("button", { type: "button", class: "rond", title: nom, "aria-label": nom, onclick: f }, icone(signe));
function reglette(max, dire, f) {
  const i = h("input", { type: "range", min: "0", max: String(max), step: "1", "aria-label": "Aller à" }); let t = null;
  i.addEventListener("input", () => { dire(+i.value); clearTimeout(t); t = setTimeout(() => f(+i.value), 140); }); i.addEventListener("change", () => i.blur()); return i;
}
const reglages = (titre, ...l) => { const d = fenetre(titre, { class: "etroite" }); d.append(h("header", {}, h("h2", {}, titre)), h("div", { class: "corps" }, l), h("footer", {}, h("button", { type: "button", class: "bouton", onclick: () => d.close() }, "Terminé"))); d.showModal(); return d; };
const rang = (nom, c) => h("div", { class: "bascule haute" }, h("span", {}, nom), c);

/* ---------- mangas, BD, comics, webtoons, et tout PDF : des planches ---------- */
function planches({ d, scene, outils, bas, m, quand, fins, barres, boite, fin, ici }) {
  const n = d.pages, cat = d.categorie; let { mode, sens, cadrage } = faconDe(d.facon, cat);
  let p = Math.max(1, Math.min(n, Math.round(ici?.position?.page || 1))), vues = [p], tour = 0, haut = null; if (ici?.part >= 99.5) p = 1;
  const double = () => mode === "deux" || mode === "auto" && innerWidth > innerHeight * 1.15 && innerWidth > 700, inverse = () => sens === "dg" && mode !== "defile";
  const largeur = () => { const l = (mode === "defile" ? Math.min(innerWidth, 1000) : cadrage === "largeur" ? innerWidth / (double() ? 2 : 1) : double() ? innerWidth / 2 : Math.min(innerWidth, innerHeight)) * Math.min(devicePixelRatio || 1, 2.5); return [800, 1200, 1600, 2400].find(x => x >= l * .92) || 2400; };
  const adresse = k => adresseHors(d.id, `/api/livre/${d.id}/page/${k}?l=${largeur()}&v=${d.v}`);
  const pretes = new Map();
  /* quelles pages se font face : le serveur l'a lu dans les marges. Tant qu'il ne l'a pas dit, elles vont par deux après la couverture */
  let paires = d.doubles ? new Set(d.doubles) : null, cherche = null;
  const lier = () => cherche ||= paires || d.genre !== "page" || S.hors ? Promise.resolve() : api(`livre/${d.id}/doubles`).then(r => { if (!r.doubles) return; paires = new Set(r.doubles); if (boite.isConnected && tour && double() && mode !== "defile" && (paires.has(p - 1) || paires.has(p) !== vues.length > 1)) montrer(p); }).catch(() => {});
  const debut = k => double() && paires?.has(k - 1) ? k - 1 : k, seule = k => k < 2 || k >= n || !!paires && !paires.has(k);
  function charger(k) {
    if (k < 1 || k > n) return Promise.resolve(null);
    if (!pretes.has(k)) pretes.set(k, new Promise(ok => { const i = new Image(); i.decoding = "async"; i.alt = `Page ${k}`; i.draggable = false; i.onload = () => ok({ i, large: i.naturalWidth > i.naturalHeight * 1.05 }); i.onerror = () => { pretes.delete(k); ok({ i: h("div", { class: "abimee" }, h("p", {}, `La page ${k} ne s'ouvre pas.`), h("button", { type: "button", class: "bouton doux", onclick: () => montrer(p) }, "Réessayer")), ko: true }); }; i.src = adresse(k); }));
    return pretes.get(k);
  }
  const rond = h("i", { class: "tourne", hidden: true }), feuille = h("div", { class: "feuille" }), dit = h("span", { class: "ou" }), barre = reglette(n - 1, v => { dit.textContent = `Page ${v + 1} sur ${n}`; }, v => montrer(v + 1));
  bas.append(barre, dit);
  const retenir = () => { const der = vues[vues.length - 1]; dit.textContent = vues.length > 1 ? `Pages ${vues[0]} et ${der} sur ${n}` : `Page ${p} sur ${n}`; barre.value = String(p - 1); m.poser({ page: p }, 100 * der / n); };
  async function montrer(k) {
    k = Math.max(1, Math.min(n, k)); if (mode === "defile") return defiler(k); if (double()) lier(); k = debut(k);
    const t = ++tour, attend = setTimeout(() => { if (t === tour) rond.hidden = false; }, 260), a = await charger(k), b = double() && !seule(k) && !a.large ? await charger(k + 1) : null;
    clearTimeout(attend); if (t !== tour || !boite.isConnected) return; rond.hidden = true;
    p = k; vues = b && !b.large && !b.ko ? [k, k + 1] : [k]; const l = vues.length > 1 ? [a.i, b.i] : [a.i]; if (inverse()) l.reverse();
    feuille.className = "feuille " + cadrage + (l.length > 1 ? " deux" : ""); feuille.replaceChildren(...l); scene.scrollTop = 0; if (cadrage === "largeur" && inverse()) scene.scrollLeft = scene.scrollWidth;
    retenir(); const apres = k + vues.length; for (const x of [apres, apres + 1, apres + 2, k - 1, k - 2]) charger(x);
    for (const x of pretes.keys()) if (x < k - 5 || x > k + 8) pretes.delete(x);
  }
  const avancer = () => { const k = p + vues.length; k > n ? fin() : montrer(k); };
  async function reculer() { let k = p - 1; if (k < 1) return barres(true, 2000); if (double() && k > 1 && !paires) { const [a, b] = await Promise.all([charger(k), k > 2 ? charger(k - 1) : null]); if (!a.large && b && !b.large && !b.ko) k--; } montrer(k); }
  /* le défilement : une seule bande, qui se remplit avant d'arriver sous les yeux */
  let bande = null, guetteur = null;
  function defiler(k) {
    if (!bande) {
      bande = h("div", { class: "bande " + cadrage }); const cases = [];
      guetteur = new IntersectionObserver(v => { for (const x of v) if (x.isIntersecting && !x.target.src) { const i = x.target; i.src = i.dataset.src; } }, { root: scene, rootMargin: "2600px 0px" });
      for (let x = 1; x <= n; x++) {
        const i = h("img", { class: "attend", alt: `Page ${x}`, "data-src": adresse(x), decoding: "async", draggable: false });
        i.addEventListener("load", () => { const avant = i.getBoundingClientRect(); i.classList.remove("attend"); const apres = i.getBoundingClientRect(); if (avant.bottom < 0) scene.scrollTop += apres.height - avant.height; });  // ce qui s'ouvre plus haut ne déplace pas ce qu'on lit
        i.addEventListener("error", () => { i.classList.add("ko"); }); cases.push(i); guetteur.observe(i);
      }
      bande.append(...cases, h("div", { class: "bout" }, h("button", { type: "button", class: "bouton", onclick: () => { m.poser({ page: n }, 100); fin(); } }, "Fin du tome")));
      scene.replaceChildren(bande); scene.classList.add("defile"); let prevu = false;
      haut = () => { if (prevu) return; prevu = true; requestAnimationFrame(() => { prevu = false; if (mode !== "defile" || !bande) return; const y = innerHeight * .5; let a = 0, b = n - 1; while (a < b) { const c = (a + b) >> 1; bande.children[c].getBoundingClientRect().bottom < y ? a = c + 1 : b = c; } p = a + 1; vues = [scene.scrollTop + innerHeight > scene.scrollHeight - 260 ? n : p]; retenir(); if (vues[0] !== p) m.poser({ page: p }, 100); }); };
      scene.addEventListener("scroll", haut, { passive: true });
    }
    p = k; vues = [k]; const cible = bande.children[k - 1]; if (!cible.src) cible.src = cible.dataset.src; scene.scrollTop += cible.getBoundingClientRect().top; retenir();
    cible.addEventListener("load", () => { if (p === k) scene.scrollTop += cible.getBoundingClientRect().top; }, { once: true });
  }
  function installer() {
    guetteur?.disconnect(); if (haut) scene.removeEventListener("scroll", haut); bande = guetteur = haut = null; scene.classList.toggle("defile", mode === "defile"); scene.classList.toggle("large", cadrage === "largeur"); barre.dir = inverse() ? "rtl" : "ltr"; pretes.clear();
    if (mode !== "defile") scene.replaceChildren(feuille, rond); montrer(p);
  }
  const garder = () => { api("moi", "PATCH", { lecteurs: { [d.cle]: [mode, sens, cadrage].join(",") } }).catch(() => {}); installer(); };
  outils.append(outil("reglages", "Affichage", () => {
    const zone = h("div"), peindre = () => zone.replaceChildren(rang("Pages", segments("Pages", [["auto", "Auto"], ["une", "Une"], ["deux", "Deux"], ["defile", "Défiler"]], mode, v => { mode = v; garder(); peindre(); })), ...(mode !== "defile" ? [rang("Sens de lecture", segments("Sens de lecture", [["gd", "Vers la droite"], ["dg", "Vers la gauche"]], sens, v => { sens = v; garder(); }))] : []), rang("Taille", segments("Taille", [["entiere", mode === "defile" ? "Confortable" : "Page entière"], ["largeur", "Toute la largeur"]], cadrage, v => { cadrage = v; garder(); })), h("p", { class: "dit" }, d.serie ? `Retenu pour toute la série ${d.serie}.` : "Retenu pour ce livre."));
    peindre(); reglages("Affichage", zone);
  }));
  const gauche = () => inverse() ? avancer() : reculer(), droite = () => inverse() ? reculer() : avancer();
  gestes({ quand, scene, boite, barres }, { gauche, droite, libre: () => mode === "defile", bouge: (dx, fini) => { feuille.style.transition = fini ? "transform .18s" : "none"; feuille.style.transform = dx ? `translateX(${dx * .6}px)` : ""; } });
  let taille = null; quand(window, "resize", () => { clearTimeout(taille); taille = setTimeout(() => { if (mode !== "defile") { pretes.clear(); montrer(p); } }, 200); }); fins.push(() => { guetteur?.disconnect(); tour++; });
  /* on reprend au milieu : les marges d'abord, sinon la page changerait de voisine sous les yeux */
  if (p > 1 && double() && !paires && d.genre === "page" && !S.hors) { scene.replaceChildren(rond); rond.hidden = false; Promise.race([lier(), new Promise(ok => setTimeout(ok, 1500))]).then(() => { if (boite.isConnected) installer(); }); } else installer();
  /* la première fois qu'un livre se lit vers la gauche, on le dit, et on peut dire non */
  if (inverse() && !d.sens_dit) {
    const dire = h("div", { class: "sens-dit", role: "status" }, icone("gauche"), h("p", {}, h("b", {}, "Un manga se lit de droite à gauche"), "La page suivante est à gauche, comme dans le livre imprimé."), h("div", {}, h("button", { type: "button", class: "bouton", onclick: () => finir() }, "Compris"), h("button", { type: "button", class: "bouton doux", onclick: () => { sens = "gd"; garder(); finir(); annoncer("Ce livre avance maintenant vers la droite"); } }, "Dans l'autre sens")));
    const finir = () => { dire.remove(); api("ecarter", "POST", { sorte: "astuce", genre: "livre", nom: "sens" }).catch(() => {}); }; boite.append(dire);
  }
  return { touche(k) {
    if (mode === "defile") { const pas = { ArrowDown: 120, ArrowUp: -120, PageDown: innerHeight * .9, PageUp: -innerHeight * .9, " ": (k.shiftKey ? -1 : 1) * innerHeight * .9 }[k.key]; if (pas) { k.preventDefault(); scene.scrollBy({ top: pas, behavior: Math.abs(pas) > 200 ? "smooth" : "auto" }); } if (k.key === "ArrowRight") montrer(p + 1); if (k.key === "ArrowLeft") montrer(p - 1); if (k.key === "Home") montrer(1); if (k.key === "End") montrer(n); return; }
    const f = { ArrowRight: droite, ArrowLeft: gauche, " ": () => k.shiftKey ? reculer() : avancer(), PageDown: avancer, PageUp: reculer, Enter: avancer, Home: () => montrer(1), End: () => montrer(n) }[k.key];
    if (f) { k.preventDefault(); return f(); }
    if (["ArrowDown", "ArrowUp"].includes(k.key)) { k.preventDefault(); cadrage === "largeur" && scene.scrollHeight > scene.clientHeight + 4 ? scene.scrollBy({ top: k.key === "ArrowDown" ? 160 : -160 }) : k.key === "ArrowDown" ? avancer() : reculer(); }
  } };
}

/* ---------- les romans : le texte coule en pages, à la taille que l'on veut ---------- */
function roman({ d, scene, outils, bas, m, quand, boite, barres, fin, ici }) {
  const t = d.texte, N = t.chapitres, total = t.poids.reduce((a, b) => a + b, 0) || 1, avant = k => t.poids.slice(0, k).reduce((a, b) => a + b, 0), g = { ...TEXTE, ...d.texte_pref };
  const hote = h("div", { class: "hote" }), ombre = hote.attachShadow({ mode: "open" }), style = document.createElement("style"), flot = h("div", { class: "flot" }), col = h("div", { class: "col", lang: d.langue || "fr" }), dit = h("span", { class: "ou" }), pied = h("span", { class: "folio" });
  flot.append(col); ombre.append(style, flot); scene.append(hote, pied); scene.classList.add("texte");
  const barre = reglette(1000, v => { const [k] = ou(v / 1000); dit.textContent = titreDe(k); }, v => { const [k, f] = ou(v / 1000); ouvrir(k, { frac: f }); }); bas.append(barre, dit);
  let k = 0, i = 0, pages = 1, pas = 1, tour = 0, affiche = null; const lus = new Map(), pagine = () => g.mode === "pages";
  const lireC = x => { if (!lus.has(x)) { const q = api(adresseHors(d.id, `livre/${d.id}/texte/${x}`)); q.catch(() => lus.delete(x)); lus.set(x, q); if (lus.size > 8) lus.delete(lus.keys().next().value); } return lus.get(x); };
  function ou(part) { let r = part * total; for (let x = 0; x < N; x++) { if (r <= t.poids[x] || x === N - 1) return [x, t.poids[x] ? Math.min(1, r / t.poids[x]) : 0]; r -= t.poids[x]; } return [0, 0]; }
  const titreDe = x => { let r = ""; for (const s of t.sommaire) if (s.k <= x) r = s.titre; return r || d.titre; };
  function habiller() {
    const f = papierDe(g.fond), [fond, encre] = PAPIERS[f] || PAPIERS.nuit;
    boite.style.setProperty("--papier-fond", fond); boite.style.setProperty("--papier-encre", encre); boite.classList.toggle("claire", f !== "nuit");
    const L = hote.clientWidth, H = hote.clientHeight, deux = pagine() && L > 1040, G = deux ? 72 : 40, W = deux ? Math.floor((L - G) / 2) : L; pas = (W + G) * (deux ? 2 : 1);
    style.textContent = `:host{display:block}.flot{height:100%;overflow:${pagine() ? "hidden" : "hidden auto"};color:${encre};-webkit-text-size-adjust:none}.col{font-size:${g.taille * .185}px;line-height:${INTER[g.inter] || 1.6};font-family:Georgia,'Iowan Old Style',serif;hyphens:auto;-webkit-hyphens:auto;hyphenate-limit-chars:6 2 3;-webkit-hyphenate-limit-before:2;-webkit-hyphenate-limit-after:3;-webkit-hyphenate-limit-lines:3;overflow-wrap:break-word;${pagine() ? `height:${H}px;column-width:${W}px;column-gap:${G}px;column-fill:auto;` : "padding:12px 0 90px;"}}
${t.css}
.col{margin:0!important}.col img,.col svg{max-width:100%;max-height:${pagine() ? H - 6 : 2400}px;object-fit:contain;break-inside:avoid}.col :is(h1,h2,h3){line-height:1.25;break-after:avoid}.col a{color:inherit}.col p{orphans:2;widows:2}.col table{max-width:100%}.col :is(p,li,blockquote,div){line-height:inherit}${POLICES[g.police] ? `.col,.col *{font-family:${POLICES[g.police]}!important}` : ""}.passer{display:flex;gap:10px;justify-content:center;padding:40px 0}.passer button{font:600 16px Bricolage,sans-serif;padding:11px 20px;border-radius:10px;border:0;background:${encre};color:${fond};cursor:pointer}`;
  }
  const bouger = () => { col.style.transform = pagine() ? `translateX(${affiche ?? -i * pas}px)` : ""; };
  const compter = () => { pages = pagine() ? Math.max(1, Math.round((col.scrollWidth + pas * .02) / pas + .45)) : 1; affiche = pagine() && pages === 1 ? seule() : null; };
  /* une couverture : seule sur sa page, elle se tient au milieu de l'écran et non au bord de la page de gauche. Renvoie de combien la décaler */
  const seule = () => { const im = col.querySelectorAll("img,svg"); if (im.length !== 1 || col.textContent.trim().length > 60) return null; const r = im[0].getBoundingClientRect(); return r.width ? Math.round(flot.clientWidth / 2 - (r.left + r.right) / 2 + col.getBoundingClientRect().left) : null; };
  const pageDe = e => Math.max(0, Math.floor((e.getBoundingClientRect().left - col.getBoundingClientRect().left + 2) / pas)), chemin = c => { while (c) { const e = col.querySelector(`[data-c="${c}"]`); if (e) return e; c = c.replace(/\/[^/]*$/, ""); } return null; };
  const deCfi = c => { const x = /^epubcfi\(\/6\/(\d+)(?:\[[^\]]*\])?!([^:,)]*)/.exec(c || ""); return x ? { k: Math.max(0, x[1] / 2 - 1), c: x[2].replace(/\[[^\]]*\]/g, "").replace(/\/\d*[13579]$/, "") } : null; };
  /* le premier morceau visible : c'est lui qui dit où l'on est, à la bonne page sur n'importe quel écran */
  function ancre() {
    const v = flot.getBoundingClientRect(); let r = null;
    for (const e of col.querySelectorAll("[data-c]")) { const b = e.getBoundingClientRect(); if (b.width && b.right > v.left + 2 && b.left < v.right - 2 && b.bottom > v.top + 2 && b.top < v.bottom) { if (r && !r.contains(e)) break; r = e; } }
    return r?.dataset.c || "";
  }
  function retenir() {
    const f = pagine() ? i / pages : flot.scrollTop / Math.max(1, flot.scrollHeight - flot.clientHeight), fait = pagine() ? (i + 1) / pages : flot.scrollHeight <= flot.clientHeight + 4 ? 1 : f, bout = k === N - 1 && fait > .985, part = bout ? 100 : Math.min(99, 100 * (avant(k) + t.poids[k] * fait) / total), c = ancre();
    dit.textContent = titreDe(k); pied.textContent = `${Math.round(part)} %`; barre.value = String(Math.round(part * 10));
    m.poser({ k, frac: Math.round(f * 1e4) / 1e4, cfi: c ? `epubcfi(/6/${2 * (k + 1)}!${c}/1:0)` : null, href: t.hrefs[k] || null }, part);
  }
  async function ouvrir(x, but = {}) {
    x = Math.max(0, Math.min(N - 1, x)); const n = ++tour; let r; try { r = await lireC(x); } catch (y) { if (n === tour) annoncer(majuscule(y.message), true); return; }
    if (n !== tour || !boite.isConnected) return; k = x; col.innerHTML = r.html; col.style.transform = ""; habiller();
    const l = [...col.querySelectorAll("img")]; for (const e of l) e.loading = "eager";
    if (!pagine()) col.append(h("div", { class: "passer" }, k > 0 && h("button", { type: "button", onclick: () => ouvrir(k - 1, { frac: 1 }) }, "Avant"), h("button", { type: "button", onclick: () => k < N - 1 ? ouvrir(k + 1) : (m.poser({ k, frac: 1, cfi: null, href: t.hrefs[k] || null }, 100), fin()) }, k < N - 1 ? "Chapitre suivant" : "Terminer")));
    await Promise.race([Promise.all(l.map(e => e.complete ? 0 : new Promise(ok => { e.onload = e.onerror = ok; }))), new Promise(ok => setTimeout(ok, l.length ? 1200 : 0))]); if (n !== tour) return;
    const placer = () => {
      compter(); const e = but.c ? chemin(but.c) : but.a ? ombre.getElementById(but.a) : null, f = but.frac;
      if (pagine()) { const a = e ? pageDe(e) : null, b = f !== undefined ? Math.round(f * pages) : null; i = Math.max(0, Math.min(pages - 1, a !== null && (b === null || Math.abs(a - b) > 1) ? a : b ?? 0)); bouger(); }
      else flot.scrollTop = f !== undefined && !(but.c && f === undefined) ? f * (flot.scrollHeight - flot.clientHeight) : e ? e.getBoundingClientRect().top - flot.getBoundingClientRect().top + flot.scrollTop - 10 : 0;
    };
    placer(); for (const e of l) if (!e.complete) e.onload = () => { if (n === tour && !e.fait) { e.fait = true; placer(); } };
    retenir(); if (k < N - 1) lireC(k + 1).catch(() => {});
  }
  const avancer = () => { if (!pagine()) return flot.scrollBy({ top: flot.clientHeight * .9, behavior: "smooth" }); if (i < pages - 1) { i++; bouger(); retenir(); } else if (k < N - 1) ouvrir(k + 1); else fin(); };
  const reculer = () => { if (!pagine()) return flot.scrollBy({ top: -flot.clientHeight * .9, behavior: "smooth" }); if (i > 0) { i--; bouger(); retenir(); } else if (k > 0) ouvrir(k - 1, { frac: 1 }); else barres(true, 2000); };
  /* changer la taille ne fait pas perdre la ligne */
  const refaire = () => { const c = ancre(); ouvrir(k, { c, ...(c ? {} : { frac: i / pages }) }); };
  const garder = () => { api("moi", "PATCH", { texte: g }).catch(() => {}); refaire(); };
  outils.append(...[t.sommaire.length > 1 && outil("sommaire", "Sommaire", () => {
    const s = fenetre("Sommaire", { class: "etroite" }); let la = -1; t.sommaire.forEach((x, y) => { if (x.k <= k) la = y; });
    s.append(h("header", {}, h("h2", {}, "Sommaire")), h("nav", { class: "corps sommaire" }, t.sommaire.map((x, y) => h("button", { type: "button", "aria-current": y === la ? "true" : null, style: `padding-left:${12 + 16 * Math.min(3, x.niveau || 0)}px`, onclick: () => { s.close(); ouvrir(x.k, x.a ? { a: x.a } : {}); } }, x.titre))), h("footer", {}, h("button", { type: "button", class: "bouton doux", onclick: () => s.close() }, "Fermer"))); s.showModal(); s.querySelector("[aria-current]")?.scrollIntoView({ block: "center" });
  }), outil("texte", "Texte et couleurs", () => {
    const pct = h("b", {}, `${g.taille} %`), plus = v => () => { g.taille = Math.max(70, Math.min(220, g.taille + v)); pct.textContent = `${g.taille} %`; garder(); };
    reglages("Texte et couleurs", rang("Taille", h("div", { class: "pas" }, h("button", { type: "button", class: "bouton doux", "aria-label": "Plus petit", onclick: plus(-10) }, "A"), pct, h("button", { type: "button", class: "bouton doux grand", "aria-label": "Plus grand", onclick: plus(10) }, "A"))),
      rang("Fond", segments("Fond", [["auto", "Auto"], ["papier", "Papier"], ["sepia", "Sépia"], ["nuit", "Nuit"]], g.fond, v => { g.fond = v; garder(); })), rang("Police", segments("Police", [["livre", "Du livre"], ["serif", "Classique"], ["sans", "Moderne"]], g.police, v => { g.police = v; garder(); })),
      rang("Lignes", segments("Lignes", [["serre", "Serrées"], ["normal", "Normales"], ["aere", "Aérées"]], g.inter, v => { g.inter = v; garder(); })), rang("Lecture", segments("Lecture", [["pages", "Par pages"], ["defile", "En défilant"]], g.mode, v => { g.mode = v; garder(); })));
  })].filter(Boolean));
  col.addEventListener("click", v => { const a = v.target.closest?.("a[data-k]"); if (!a) return; v.preventDefault(); ouvrir(+a.dataset.k, a.dataset.a ? { a: a.dataset.a } : {}); });
  let calme = null; flot.addEventListener("scroll", () => { if (pagine()) { if (flot.scrollLeft) flot.scrollLeft = 0; return; } clearTimeout(calme); calme = setTimeout(retenir, 160); }, { passive: true });
  gestes({ quand, scene, boite, barres }, { gauche: reculer, droite: avancer, libre: () => !pagine() });
  let taille = null; quand(window, "resize", () => { clearTimeout(taille); taille = setTimeout(refaire, 220); });
  const q = ici?.part < 99.5 ? ici?.position : null, y = deCfi(q?.cfi); let depuis = q?.k ?? y?.k; if (depuis === undefined && q?.href) { const z = t.hrefs.findIndex(x => x && (q.href.endsWith(x) || x.endsWith(q.href.split("#")[0]))); if (z >= 0) depuis = z; }
  if (depuis === undefined && ici?.part && ici.part < 99.5) { const [a, f] = ou(ici.part / 100); ouvrir(a, { frac: f }); } else ouvrir(depuis || 0, q ? { ...(y ? { c: y.c } : {}), ...(q.k !== undefined && q.frac !== undefined ? { frac: q.frac } : {}) } : {});
  return { touche(x) { const f = { ArrowRight: avancer, ArrowLeft: reculer, " ": () => x.shiftKey ? reculer() : avancer(), PageDown: avancer, PageUp: reculer, Enter: avancer, ArrowDown: () => pagine() ? avancer() : flot.scrollBy({ top: 90 }), ArrowUp: () => pagine() ? reculer() : flot.scrollBy({ top: -90 }), Home: () => ouvrir(0), End: () => ouvrir(N - 1, { frac: 1 }) }[x.key]; if (f) { x.preventDefault(); f(); } } };
}
S.vues.lire = vueLire;
