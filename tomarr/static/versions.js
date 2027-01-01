import { S, GENRES, LANGUES, h, api, annoncer, majuscule, taille, num, jours, pluriel, fenetre, logo } from "./outils.js";
import { suivre } from "./telechargements.js";

/* ---------- une version trouvée et ce qu'elle contient : la page d'un livre et la recherche à la main montrent les mêmes lignes ---------- */
const LIVRES = /\.(cbz|cbr|cb7|zip|rar|7z|epub|pdf|mobi|azw3?|fb2|m4b|m4a|mp3|flac|ogg|opus|aac|wav|wma|jpe?g|png|webp)$/i;
/* « T1 à T4, T7 » */
export function plages(l) {
  const r = [];
  for (const n of [...l].sort((a, b) => a - b)) { const d = r.at(-1); if (d && n - d[1] <= 1) d[1] = n; else r.push([n, n]); }
  return r.map(([a, b]) => a === b ? `T${num(a)}` : `T${num(a)} à T${num(b)}`).join(", ");
}
export const etendue = v => { const t = v.tomes || v.chapitres; return t && t[1] > t[0] ? Array.from({ length: Math.min(3000, t[1] - t[0] + 1) }, (_, i) => t[0] + i) : t ? [t[0]] : []; };
/* ce que la version apporte par rapport aux tomes connus */
export function qualifier(v, connus = [], eus = new Set()) {
  const e = new Set(etendue(v)), dedans = connus.filter(n => e.has(n));
  v.nombre = e.size; v.connus = dedans.length;
  v.complete = v.tomes && connus.length > 1 ? dedans.length === connus.length : v.integrale && !v.tomes;
  v.neufs = connus.length ? dedans.filter(n => !eus.has(n)).length : e.size;
  v.quoi = v.complete ? "integrale" : e.size > 1 || v.integrale ? "pack" : "seul";
  return v;
}
/* prendre une version. Le serveur répond sous quel nom et quels tomes elle sera rangée : ce qu'elle contient, pas la page d'où on la prend */
export async function envoyer(b, corps, o) {
  b.disabled = true; const avant = b.textContent; b.textContent = "Envoi…";
  try {
    const r = await api("telecharger", "POST", corps), lot = [r.oeuvre.serie || r.oeuvre.titre, plages(r.tomes)].filter(Boolean).join(" "), nom = !r.autres ? lot : r.autres > 1 ? `${lot} et ${r.autres} autres séries` : `${lot} et ${r.autres} autre série`;
    b.textContent = "Ajouté"; annoncer(`${nom} : ${r.neuf ? "téléchargement lancé" : "déjà dans qBittorrent, je m'en sers"}${o && o.genre !== "livre" && r.oeuvre.genre === "livre" ? ". C'est le roman, il ira dans les livres" : ""}`); suivre(true); return true;
  } catch (x) { b.disabled = false; b.textContent = avant; annoncer(majuscule(x.message), true); return false; }
}

/* `numero` : le tome de la page ouverte. `cherche` : celui que l'on a tapé. `choisir` : cette version n'a pas encore d'œuvre, il faut d'abord dire laquelle */
export function ligne(v, o, tomes = [], numero = null, { choisir = null, cherche = numero } = {}) {
  const p = [], t = v.tomes || v.chapitres, mot = v.tomes ? "T" : "Ch. ";
  if (v.complete) p.push([t ? `Intégrale, ${mot}${num(t[0])} à ${num(t[1])}` : "Intégrale annoncée", "bon"]);
  else if (t) p.push([t[0] === t[1] ? mot + num(t[0]) : `${mot}${num(t[0])} à ${num(t[1])}`, v.tome === "autre" ? "non" : numero !== null || t[0] !== t[1] ? "bon" : ""]);
  else if (v.integrale) p.push(["Intégrale", "bon"]);
  if (v.doute && !v.correspond) p.push([majuscule(v.doute.dit), "langue"]);
  if (v.langue) p.push([v.langue === "multi" ? "Multi" : LANGUES[v.langue], v.langue === "multi" ? "" : v.langue === (S.etat.livres || "fr") ? "bon" : "langue"]);
  if (v.direct) p.push(["Téléchargement direct", "bon"]);
  for (const f of v.formats.slice(0, 3)) p.push([f.toUpperCase(), ""]);
  const pack = (v.tome ? v.tome === "pack" : v.quoi !== "seul") && (!v.direct || v.en_ligne);
  const prendre = choisir ? (b, fichiers) => choisir(v, fichiers) : (b, fichiers) => envoyer(b, { version: v.id, oeuvre: o, tomes, numero, fichiers: fichiers ?? null }, o);
  const voir = e => contenu(v, o, cherche, prendre, e.currentTarget);
  return h("li", { class: "version" + (v.correspond || choisir ? "" : " loin") }, h("div", { class: "titre", translate: "no" }, v.page ? h("a", { href: v.page, target: "_blank", rel: "noreferrer noopener" }, cesure(v.titre)) : cesure(v.titre)),
    h("div", { class: "detail" }, p.map(([a, c]) => h("span", { class: "puce " + c }, a)), v.tomes && !v.complete && v.quoi === "pack" && o?.est_serie && tomes.length > 1 && h("span", {}, v.connus < v.nombre ? `${v.nombre} tomes` : `${v.nombre} tomes sur ${tomes.length}`), (!v.direct || v.taille) && h("span", {}, taille(v.taille) + (v.nombre > 1 && v.taille ? `, ${taille(v.taille / v.nombre)} par tome` : "")), v.sources !== null && h("span", { class: "sources-" + Math.min(1, v.sources) }, v.sources ? `${v.sources} seed${v.sources > 1 ? "s" : ""}` : "aucun seed"), h("span", { class: "site-nom" }, logo(v.logo, v.indexeur), v.indexeur, !!v.points && h("b", { title: "Points de cette source" }, (v.points > 0 ? "+" : "") + v.points)), v.date && h("span", {}, jours(v.date))),
    h("div", { class: "actions" }, !pack && !v.direct && h("button", { type: "button", class: "bouton doux", onclick: voir }, "Contenu"), pack ? h("button", { type: "button", class: "bouton", onclick: voir }, "Choisir") : h("button", { type: "button", class: "bouton", onclick: e => prendre(e.currentTarget) }, "Télécharger")));
}

/* « Lanfeust.Univers.De.Troy.[80.Albums] » passe à la ligne après un point, pas au milieu d'un mot */
const cesure = t => t.replace(/[._\]](?=.)/g, "$&\u200b");
async function contenu(v, o, numero, prendre, bouton) {
  const avant = bouton.textContent; bouton.disabled = true; bouton.textContent = "Lecture…";
  let r;
  try { r = await api(`versions/${v.id}/contenu?serie=${encodeURIComponent(o?.serie || "")}`); }
  catch (x) { annoncer(majuscule(x.message), true); return; }
  finally { bouton.disabled = false; bouton.textContent = avant; }
  const d = fenetre("Contenu du téléchargement"), fermer = h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer");
  if (!r.fichiers) {
    const b = h("button", { type: "button", class: "bouton", onclick: async () => { if (await prendre(b)) d.close(); } }, "Tout télécharger");
    d.append(h("header", {}, h("h2", { translate: "no", class: "nom-version" }, cesure(v.titre))), h("div", { class: "corps" }, h("p", {}, "Les fichiers ne seront visibles qu'une fois le téléchargement lancé.")), h("footer", {}, b, fermer));
    return d.showModal();
  }
  const parLivre = r.fichiers.some(f => Array.isArray(f.index)), bons = r.fichiers.filter(f => LIVRES.test(f.nom)), alpha = (a, b) => (a || "").localeCompare(b || "", "fr", { numeric: true }), vus = (bons.length ? bons : r.fichiers).sort((a, b) => alpha(a.serie, b.serie) || alpha(a.nom, b.nom)), siens = vus.filter(f => !f.serie), melees = siens.length < vus.length;
  const cases = vus.map(() => h("input", { type: "checkbox", onchange: compter }));
  /* les choix que l'on fait tout le temps, en un geste */
  const vise = f => numero !== null && !f.serie && (f.numero === numero || !!f.tomes && f.tomes[0] <= numero && numero <= f.tomes[1]), eus = siens.filter(f => f.eu).length;
  const lots = [vus.some(vise) && [`Le tome ${num(numero)}`, vise], eus > 0 && eus < siens.length && ["Ce qui me manque", f => !f.eu && !f.serie], melees && siens.some(f => f.numero !== null) && [r.oeuvre.serie, f => !f.serie && (f.numero !== null || !!f.tomes)], ["Tout", () => true]].filter(Boolean);
  const vite = lots.map(([nom, f]) => h("button", { type: "button", onclick: () => { cocher(f); compter(); } }, nom)), cocher = f => cases.forEach((c, i) => { c.checked = f(vus[i]); });
  const b = h("button", { type: "button", class: "bouton", onclick: async () => {
    const choix = vus.filter((_, i) => cases[i].checked), tous = choix.length === r.fichiers.length && !choix.some(f => Array.isArray(f.index));
    if (await prendre(b, tous ? null : choix.flatMap(f => f.index))) d.close();
  } });
  /* un lot de plusieurs séries : un titre par série, et sa case la prend en entier */
  const groupes = melees ? [...new Set(vus.map(f => f.serie))].map(nom => { const l = vus.flatMap((f, i) => f.serie === nom ? [i] : []); return { nom, l, c: h("input", { type: "checkbox", onchange: e => { l.forEach(i => { cases[i].checked = e.target.checked; }); compter(); } }) }; }) : [];
  function compter() {
    for (const g of groupes) { const k = g.l.filter(i => cases[i].checked).length; g.c.checked = k === g.l.length; g.c.indeterminate = k > 0 && !g.c.checked; }
    const n = cases.filter(c => c.checked).length, t = vus.reduce((s, f, i) => s + (cases[i].checked ? f.taille : 0), 0);
    b.disabled = !n; b.textContent = n ? `Télécharger ${pluriel(n, parLivre ? "livre" : "fichier")}${t ? ", " + taille(t) : ""}` : parLivre ? "Coche au moins un livre" : "Coche au moins un fichier";
    lots.forEach(([, f], k) => vite[k].setAttribute("aria-pressed", String(cases.every((c, i) => c.checked === !!f(vus[i])))));
  }
  cocher(lots[0][1]); compter();
  const rang = i => { const f = vus[i]; return h("label", { class: "fichier" + (f.eu ? " eu" : "") }, cases[i], h("span", { translate: "no" }, f.nom.split("/").slice(f.nom.includes("/") ? 1 : 0).join(" / ")), h("span", {}, f.eu ? "Tu l'as" : f.taille ? taille(f.taille) : f.titre || "")); };
  d.append(h("header", {}, h("h2", { translate: "no", class: "nom-version" }, cesure(r.nom)), r.oeuvre && h("p", { class: "dit" }, melees ? "Chaque série sera rangée à son nom." : [`Sera rangé dans ${GENRES.find(g => g[0] === r.oeuvre.genre)[1]} : `, h("b", { translate: "no" }, r.oeuvre.serie || r.oeuvre.titre)]), lots.length > 1 && h("div", { class: "puces", role: "group", "aria-label": "Que prendre ?" }, vite)), h("div", { class: "corps" }, melees ? groupes.map(g => [h("label", { class: "fichier meneur" }, g.c, h("b", { translate: "no" }, g.nom || r.oeuvre.serie), h("span", {}, pluriel(g.l.length, "fichier"))), g.l.map(rang)]) : vus.map((_, i) => rang(i))), h("footer", {}, b, fermer));
  d.showModal(); d.querySelector(".corps input:checked")?.scrollIntoView({ block: "center" });
}
