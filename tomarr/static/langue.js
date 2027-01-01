/* Tomarr est écrit en français. Dans une autre langue, chaque texte affiché passe par son dictionnaire (en.json) au moment où il arrive à l'écran :
   les pages n'ont rien à savoir de la langue, et ce que le serveur répond est traduit de la même façon.
   « {} » tient la place de n'importe quoi, « {n} » celle d'un nombre. */
export const LANGUE = window.tomarrLangue || "fr", LOC = { en: "en-GB" }[LANGUE] || "fr-FR";
let mots = null, rayons = {}, debuts = new Map(), fins = new Map(), libres = [], garde = new Map();

const echapper = t => t.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&"), haut = t => t && t[0].toUpperCase() + t.slice(1), bas = t => t && t[0].toLowerCase() + t.slice(1);
const ranger = (m, k, x) => { const l = m.get(k); l ? l.push(x) : m.set(k, [x]); };
function preparer(d) {
  mots = d.mots; rayons = d.rayons;
  for (const [a, b] of Object.entries(mots)) {
    if (!/\{n?\}/.test(a)) continue;
    const l = a.split(/(\{n?\})/), x = { re: new RegExp("^" + l.map(p => p === "{}" ? "([\\s\\S]+?)" : p === "{n}" ? "(\\d[\\d., \\u202f\\u00a0]*)" : echapper(p)).join("") + "$", "i"), b, poids: a.replace(/\{n?\}/g, "").length, numero: a.includes("{n}"), deux: /: /.test(a), genre: /genre/i.test(a), faible: a.includes("{}") && !a.includes("{n}") && a.replace(/\{n?\}|[^\p{L}]/gu, "").length < 12 };
    if (l[0].length > 2) ranger(debuts, l[0].slice(0, 3).toLowerCase(), x); else if (l[l.length - 1].length > 2) ranger(fins, l[l.length - 1].slice(-3).toLowerCase(), x); else libres.push(x);
  }
  for (const l of [...debuts.values(), ...fins.values(), libres]) l.sort((x, y) => y.poids - x.poids);  // le plus précis d'abord
}
/* « 3 631 » et « 4,5 » s'écrivent « 3,631 » et « 4.5 » en anglais */
const nombre = t => t.trim().replace(/(\d)[ \u202f\u00a0](?=\d{3})/g, "$1;").replace(/(\d),(\d)/g, "$1.$2").replace(/;/g, ",");
/* un texte entier : tel quel, puis à la majuscule près, puis avec ses trous.
   `fort` : 1, ce peut être le nom d'un livre ou de quelqu'un ; 2, c'en est un, et seul son numéro de tome se traduit */
function entier(t, fort, avecRayons) {
  const d = k => fort === 2 ? null : Object.hasOwn(mots, k) ? mots[k] : avecRayons && Object.hasOwn(rayons, k) ? rayons[k] : null; let r = d(t);
  if (r !== null) return r;
  if ((r = d(bas(t))) !== null) return haut(r);
  if ((r = d(haut(t))) !== null) return bas(r);
  const p = !fort && /^([^:]{3,60}?) ?: ([\s\S]+)$/.exec(t), q = p && (d(p[1]) ?? d(bas(p[1])));  // « Ajouter aux demandes : Dune »
  if (p && (r = moule(t, fort, true)) !== null) return r;  // « À vérifier : son titre est… » se traduit d'un bloc
  if (q) return `${haut(q)}: ${phrase(p[2]) ?? tr(p[2], 2)}`;
  if ((r = moule(t, fort, false)) !== null) return r;
  const f = /^([\s\S]*?)( ?[:.…!?,])$/.exec(t); if (f && f[1] && (r = entier(f[1], fort, avecRayons)) !== null) return r + f[2].trim();
  return null;
}
/* après les deux points, une phrase entière et non un titre : quatre mots au moins, connue telle quelle ou par un moule précis */
function phrase(t) {
  const [, c, z] = /^([\s\S]*?)([.…!?]?)$/.exec(t); if (c.split(" ").length < 4) return null;
  const r = Object.hasOwn(mots, c) ? mots[c] : moule(c, 1, false); return r === null ? null : r + z;
}
/* les phrases à trous. `deux` : seulement celles qui disent elles-mêmes ce qui suit les deux points */
function moule(t, fort, deux) {
  for (const l of [debuts.get(t.slice(0, 3).toLowerCase()), fins.get(t.slice(-3).toLowerCase()), libres]) for (const x of l || []) {
    if (deux && !x.deux || fort && x.faible || fort === 2 && !x.numero) continue; const m = x.re.exec(t); if (!m) continue;
    let k = 0; const v = m.slice(1).map(y => /^[\d., \u202f\u00a0]+$/.test(y) ? nombre(y) : tr(y, fort || 1, x.genre)), s = x.b.replace(/\{(\d?)\}/g, (_, n) => v[n ? n - 1 : k++]);
    return /^\p{Lu}/u.test(t) ? haut(s) : s;
  }
  return null;
}
/* « 3 janvier 2027 », « samedi 3 janvier », « janvier 2027 » : les dates que le serveur écrit en toutes lettres */
const noms = (o, n, l) => Array.from({ length: n }, (_, i) => new Date(2023, o === "month" ? i : 0, o === "month" ? 1 : i + 1).toLocaleDateString(l, { [o]: "long" }));
const MOIS = noms("month", 12, "fr-FR"), JOURS = noms("weekday", 7, "fr-FR");
function date(t) {
  const m = /^(?:(\p{L}+) )?(?:(\d{1,2}|1er) )?(\p{L}+)(?: (\d{4}))?$/u.exec(t); if (!m || !MOIS.includes(m[3]) || (m[1] && !JOURS.includes(m[1])) || !(m[2] || m[4])) return null;
  return [m[1] && noms("weekday", 7, LOC)[JOURS.indexOf(m[1])], m[2] && parseInt(m[2]), noms("month", 12, LOC)[MOIS.indexOf(m[3])], m[4]].filter(Boolean).join(" ");
}
/* plusieurs morceaux à la suite : des phrases, ou une liste séparée par des virgules */
function morceaux(t, fort) {
  if (t.length > 400) return null;
  for (const [coupe, joint] of [[/(?<=[.?!…]) /, " "], [", ", ", "]]) {
    const l = t.split(coupe); if (l.length < 2) continue;
    const r = l.map(x => /^[\d., \u202f\u00a0]+$/.test(x) ? nombre(x) : entier(x, fort, false)), tous = l.map((x, i) => r[i] ?? entier(x, fort, true));
    if (tous.every(x => x !== null)) return tous.join(joint);
    if (r.some(x => x !== null)) return l.map((x, i) => r[i] ?? (joint === " " ? morceaux(x, fort) : null) ?? x).join(joint);
  }
  return null;
}
export function tr(t, fort = 0, avecRayons = true) {
  if (!mots || !t || typeof t !== "string" || !/[\p{L}\d]/u.test(t)) return t;
  const cle = fort + (avecRayons ? "1" : "0") + t; let r = garde.get(cle); if (r !== undefined) return r;
  const [, a, c, z] = /^(\s*)([\s\S]*?)(\s*)$/.exec(t.replace(/\u00a0/g, " "));
  r = a + (/^\d[\d., \u202f\u00a0]*$/.test(c) ? /^\d+(,\d)?$|^\d{1,3}([ \u202f\u00a0]\d{3})+$/.test(c) ? nombre(c) : c : entier(c, fort, avecRayons) ?? date(c) ?? morceaux(c, fort) ?? c) + z; if (r === t.replace(/\u00a0/g, " ")) r = t;
  if (garde.size > 6000) garde.clear(); garde.set(cle, r); return r;
}

/* ce qui porte un titre de livre ou un nom de personne : on n'y traduit que ce qui ne peut pas en être un */
const LONG = 600, TITRES = ".nom,h1,b,.qui,strong", JAMAIS = "[translate=no],.resume,style,script,pre,code,textarea", ATTRIBUTS = ["placeholder", "title", "aria-label", "alt"];
const faits = new WeakMap();  // ce qui sort d'ici n'y repasse pas : « To check » n'est pas un tome « o check »
function texte(n) {
  const v = n.data; if (!v.trim() || v.length > LONG || faits.get(n) === v) return; const p = n.parentElement; if (!p || p.closest(JAMAIS)) return;
  const t = p.closest(TITRES), r = tr(v, !t ? 0 : t.matches(".nom") ? 2 : 1, !t || !t.matches(".nom,.qui"));
  if (r !== v) { faits.set(n, r); n.data = r; }
}
function attributs(e) { const deja = faits.get(e); for (const a of ATTRIBUTS) { const v = e.getAttribute(a); if (v && v.length <= LONG && deja?.[a] !== v) { const r = tr(v); if (r !== v && !e.closest("[translate=no]")) { faits.set(e, { ...faits.get(e), [a]: r }); e.setAttribute(a, r); } } } }
function branche(n) {
  if (n.nodeType === 3) return texte(n); if (n.nodeType !== 1) return;
  attributs(n); const w = document.createTreeWalker(n, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT); for (let x; x = w.nextNode();) x.nodeType === 3 ? texte(x) : attributs(x);
}
function regarder() {
  document.documentElement.lang = LANGUE;
  new MutationObserver(l => { for (const m of l) if (m.type === "childList") m.addedNodes.forEach(branche); else if (m.type === "attributes") attributs(m.target); else texte(m.target); })
    .observe(document.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRIBUTS });
  branche(document.body);
}
/* rien ne s'affiche avant que le dictionnaire soit là ; s'il manque, Tomarr reste en français */
export const prete = LANGUE === "fr" ? Promise.resolve() : Promise.resolve(window.tomarrMots).then(d => { if (d?.mots) { preparer(d); regarder(); } }).catch(() => {});
/* changer de langue : retenu sur cet appareil, et la page repart */
export function changerLangue(v) { try { v ? localStorage.setItem("tomarr-langue", v) : localStorage.removeItem("tomarr-langue"); } catch { /* navigation privée */ } location.reload(); }
