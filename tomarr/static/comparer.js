import { LANGUES, h, api, icone, image, charger, taille, num, pluriel, majuscule, duree, dateFr, mesure, sansAccent, fenetre, aller } from "./outils.js";

/* ---------- deux livres côte à côte : de quoi parle-t-on quand Tomarr te pose une question ---------- */
const poids = o => !o ? "" : o < 1e7 ? (Math.max(.1, o / 1e6)).toFixed(1).replace(".", ",") + " Mo" : taille(o), format = x => (x.format || "").toUpperCase();
const paru = d => /^\d{4}-\d\d-\d\d$/.test(d || "") ? dateFr(d) : (d || "").slice(0, 4);
const longueur = x => [(x.pages || x.feuilles) && pluriel(x.pages || x.feuilles, "page"), x.mots && pluriel(Math.round(x.mots / 100) * 100 || x.mots, "mot"), x.duree && duree(Math.round(x.duree / 60))].filter(Boolean).join(", ");
const FAITS = [["Titre", x => x.titre], ["Auteur", x => (x.auteurs || []).join(", ")], ["Éditeur", x => x.editeur], ["Parution", x => paru(x.date)], ["ISBN", x => x.isbn], ["Langue", x => LANGUES[x.langue]], ["Format", format], ["Poids", x => poids(x.octets)], ["Longueur", longueur],
  ["Définition", x => x.large && `${x.large} pixels de large`], ["Seeds", x => x.seeds ?? ""], ["Source", x => x.source], ["Fichier", x => x.fichier], ["Texte", x => x.extrait]];
const PROPRES = ["Titre", "Fichier", "Source", "Texte"];  // des noms : rien à traduire
const DU_FICHIER = ["Format", "Poids", "Longueur", "Définition", "Seeds", "Source", "Fichier", "Texte"];
/* le même livre s'écrit de plusieurs façons : l'écart ne compte que s'il se voit */
const mots = t => new Set(sansAccent(t).replace(/ou|oo/g, "o").replace(/uu/g, "u").split(" ")), dans = (a, b) => [...a].every(m => b.has(m));  // « Kouhei » et « Kohei » : le japonais s'écrit de plusieurs façons
const egal = (nom, a, b, x, y) => nom === "Auteur" ? dans(mots(a), mots(b)) || dans(mots(b), mots(a)) : nom === "Longueur" && x.mots && y.mots ? Math.abs(x.mots - y.mots) < .03 * x.mots : String(a).toLowerCase() === String(b).toLowerCase();
const nomme = (x, y) => x.id && y?.id ? !x.serie ? x.titre : x.serie === y.serie ? `${mesure(x.titre)} ${num(x.numero)}` : `${x.serie}, tome ${num(x.numero)}` : x.id ? "Le tien" : x.demande ? y?.id || y?.recu ? "Attendu" : "Demandé" : y?.id ? "Nouveau" : x.recu ? "Reçu" : "Trouvé";

/* ce qui distingue deux exemplaires du même livre : le nouveau, les nouveaux, en mieux puis en moins bien ; et quand les deux sont à toi, de quel côté est le meilleur */
const ECARTS = {
  mots: ["Le nouveau est plus complet", "Les nouveaux sont plus complets", "Il manque des passages au nouveau", "Il manque des passages aux nouveaux", "Le même texte, plus complet à gauche", "Le même texte, plus complet à droite"],
  pages: ["Le nouveau a des pages en plus", "Les nouveaux ont des pages en plus", "Il manque des pages au nouveau", "Il manque des pages aux nouveaux", "Les mêmes pages, avec d'autres en plus à gauche", "Les mêmes pages, avec d'autres en plus à droite"],
  large: ["Le nouveau est plus net", "Les nouveaux sont plus nets", "Le nouveau est moins net", "Les nouveaux sont moins nets", "Les mêmes pages, plus nettes à gauche", "Les mêmes pages, plus nettes à droite"],
};
/* ce que l'ouverture des deux livres apprend, en une phrase. `n` : la même pour plusieurs fichiers. `dabord` : le côté montré à gauche */
export function verdict({ gauche: a, droite: b, pareil: p }, question, n = false, dabord = "droite") {
  if (!p) return question;
  const texte = p.quoi === "texte", tiens = a.id && b.id, autre = format(a) !== format(b);
  const ecart = k => { const s = !(a[k] && b[k]) ? 0 : b[k] > 1.15 * a[k] ? 1 : a[k] > 1.15 * b[k] ? -1 : 0; return s && ECARTS[k][tiens ? s > 0 === (dabord === "droite") ? 4 : 5 : (s > 0 ? 0 : 2) + (n ? 1 : 0)]; };
  if (p.quoi === "son") return p.meme ? "La même durée, sans doute le même enregistrement" : "Une autre durée, ce n'est pas le même enregistrement";
  if (!p.meme) return tiens ? texte ? "Ce n'est pas le même texte" : "Ce ne sont pas les mêmes pages" : texte ? "Le même numéro, mais pas le même texte" : "Le même numéro, mais pas les mêmes pages";
  return (texte ? ecart("mots") : ecart("pages") || ecart("large")) || (!autre ? texte ? "Le même texte, dans un autre fichier" : "Les mêmes pages, dans un autre fichier" : tiens ? texte ? "Le même texte, dans un autre format" : "Les mêmes pages, dans un autre format" : texte ? `Le même texte, en ${format(b)} au lieu de ${format(a)}` : `Les mêmes pages, en ${format(b)} au lieu de ${format(a)}`);
}
/* un nom de fichier qui annonce un autre tome que celui où il est rangé */
function annonce({ gauche: a, droite: b }) {
  const l = [a, b].filter(x => x?.annonce), x = l[0]?.annonce; if (!x) return null;
  if (!x.titre) return l.length > 1 ? "D'après leurs noms, ces deux fichiers sont un autre livre." : "D'après son nom, ce fichier est un autre livre.";
  return l.length > 1 ? `D'après leurs noms, ces deux fichiers sont « ${x.titre} », le tome ${num(x.numero)}.` : `D'après son nom, ce fichier est « ${x.titre} », le tome ${num(x.numero)}.`;
}

/* `l` : ce qui se compare, un onglet chacun. { nom, de : où le lire, question, dabord, gestes(réponse) : [{ nom, f(onglets), cote, fin, champ, lien }] }
   Le nouveau est à gauche et le tien à droite (`dabord` dit le contraire), et les réponses suivent le même ordre. `cote` : le côté que ce geste garde, mis en avant quand Tomarr le conseille. `fin` : la réponse vaut pour toute la question. */
export function comparer(titre, l, ensemble = false, debut = 0) {
  const fermer = () => { document.removeEventListener("keydown", clavier); f.remove(); }, f = fenetre(titre, { class: "cote-a-cote", onclose: fermer });
  const onglets = h("div", { class: "sortes", role: "group", "aria-label": "Lequel" }), dit = h("p", { class: "constat", role: "status" }), nom_ = h("p", { class: "dit" }), corps = h("div", { class: "corps deux-livres" }), pied = h("footer", {});
  let ici = l[debut] || l[0], page = 1, tour = null;
  /* les deux cadres prennent la forme de la plus haute des deux couvertures : pas de bande autour, et la même page reste en face de la même page */
  const formes = new Map(), former = (c, r) => { if (page > 1) return; formes.set(c, Math.min(1.8, r)); corps.style.setProperty("--forme", (1 / Math.max(...formes.values())).toFixed(4)); };
  l = [...l];

  const lire = x => x.lu ||= api(x.de).then(d => (x.d = d), y => { x.rate = majuscule(y.message); });
  function clavier(e) { if (!tour || e.target.closest("input,textarea,select") || !["ArrowLeft", "ArrowRight"].includes(e.key)) return; e.preventDefault(); tour(page + (e.key === "ArrowRight" ? 1 : -1)); }
  document.addEventListener("keydown", clavier);

  /* la couverture d'abord, puis la même page des deux côtés */
  function cote(x, y) {
    const cadre = h("button", { type: "button", class: "cadre-page", title: "Agrandir", "aria-label": "Agrandir", onclick: () => corps.classList.toggle("agrandi") }), texte = x.titre || y?.titre || x.fichier || nomme(x, y), qui = (x.auteurs || y?.auteurs)?.[0]; let voulu = 0; cadre.former = r => former(cadre, r);
    const montrer = async n => {
      if (n > 1 && !x.voir) return; voulu = n; cadre.classList.add("en-route");
      const i = n > 1 ? await charger(x.voir.replace("{n}", n)).catch(() => h("span", { class: "page-vide" }, n > x.pages ? "Pas de page ici" : "Page illisible")) : image(x.image, texte, true, "grande", qui);
      if (voulu === n) { cadre.replaceChildren(i); cadre.classList.remove("en-route"); }
    };
    return { e: h("figure", {}, h("figcaption", {}, x.id ? h("button", { type: "button", class: "lien", onclick: () => { f.close(); aller({ vue: "livre", id: x.id }); } }, nomme(x, y)) : nomme(x, y)), cadre), montrer };
  }
  /* ce qui les sépare, ligne par ligne ; le reste en une phrase. Ce qu'un seul des deux dit de son livre n'aide pas à choisir */
  function tableau(a, b) {
    const communs = [], rangs = [];
    for (const [nom, lire] of FAITS) {
      const [u, v] = [a, b].map(x => String((x && lire(x)) ?? "")), long = nom === "Texte" || nom === "Fichier"; if (!u && !v || a && b && !(u && v) && !DU_FICHIER.includes(nom)) continue;
      if (a && b && u && v && egal(nom, u, v, a, b) && nom !== "Texte") { if (!long) communs.push(communs.length ? ", " : null, h("span", { translate: nom === "Titre" || nom === "Auteur" || nom === "Éditeur" ? "no" : null }, u)); continue; }
      const case_ = x => h("td", { class: nom === "Texte" ? "passage" : nom === "Fichier" ? "nom-fichier" : null, translate: PROPRES.includes(nom) ? "no" : null }, x);
      rangs.push(h("tr", {}, h("th", { scope: "row" }, nom), a && case_(u), b && case_(v)));
    }
    return h("div", {}, h("table", { class: "cote-faits" + (a && b ? "" : " seul") }, a && b && h("thead", {}, h("tr", {}, h("td", {}), [[a, b], [b, a]].map(([x, y]) => h("th", { scope: "col" }, nomme(x, y))))), h("tbody", {}, rangs)), communs.length > 0 && h("p", { class: "communs" }, h("b", {}, "Pareil des deux côtés"), communs));
  }

  function peindre() {
    const x = ici, d = x.d; onglets.hidden = l.length < 2;
    onglets.replaceChildren(...l.map(y => h("button", { type: "button", "data-id": y.nom, "aria-pressed": String(y === ici), onclick: () => ouvrir(y) }, y.nom)));
    dit.textContent = x.rate || (d ? majuscule(verdict(d, x.question, false, x.dabord)) : "Tomarr ouvre les deux livres…"); dit.classList.toggle("ko", !!x.rate);
    nom_.textContent = d && annonce(d) || ""; nom_.hidden = !nom_.textContent; tour = null;
    if (!d) { corps.replaceChildren(...(x.rate ? [] : [h("div", { class: "faces-deux" }, [0, 1].map(() => h("figure", {}, h("figcaption", {}, " "), h("div", { class: "cadre-page en-route" }))))])); pied.replaceChildren(h("button", { type: "button", class: "bouton doux", onclick: () => f.close() }, "Fermer")); return; }
    const { abimees = [] } = d, [a, b] = x.dabord === "gauche" ? [d.gauche, d.droite] : [d.droite, d.gauche], cotes = [a && cote(a, b), b && cote(b, a)].filter(Boolean), total = Math.max(0, ...[a, b].map(x => x?.voir && x.pages || 0)), va = h("input", { type: "range", min: 1, max: total, "aria-label": "Page", oninput: () => tour(+va.value, 120) }), ou = h("span", {}); let bientot = 0;
    tour = (n, attendre = 0) => {
      page = Math.min(total || 1, Math.max(1, n)); va.value = page; ou.textContent = page > 1 || abimees.includes(1) ? `${page} sur ${total}` : "Couverture"; clearTimeout(bientot);
      bientot = setTimeout(() => { cotes.forEach(c => c.montrer(page)); if (page < total) for (const s of [a, b]) if (s?.voir && page < s.pages) new Image().src = s.voir.replace("{n}", page + 1); }, attendre);
    };
    const pas = (signe, nom, n) => h("button", { type: "button", class: "rond", "aria-label": nom, title: nom, onclick: () => tour(page + n) }, icone(signe));
    corps.replaceChildren(h("div", {}, h("div", { class: "faces-deux" + (cotes.length < 2 ? " seule" : "") }, cotes.map(c => c.e)), total > 1 && h("div", { class: "feuilleter" }, pas("gauche", "Page précédente", -1), va, pas("droite", "Page suivante", 1), ou),
      abimees.length > 0 && h("div", { class: "sortes abimees", role: "group", "aria-label": "Pages illisibles" }, abimees.slice(0, 24).map(n => h("button", { type: "button", "data-id": n, onclick: () => tour(n) }, `Page ${n}`)))), tableau(a, b));
    corps.scrollTop = 0; tour(abimees[0] || 1); gestes(d);
  }

  /* répondre pour celui-ci, ou, quand la question est la même pour tous (`ensemble`), pour ceux dont l'ouverture dit la même chose */
  function gestes(d) {
    const x = ici, dit = y => y.d && verdict(y.d, y.question) + y.d.conseil, freres = ensemble ? l.filter(y => dit(y) === dit(x)) : [x], prets = l.every(y => y.d || y.rate), tous = h("input", { type: "checkbox", class: "inter", role: "switch", checked: true });
    const g = x.gestes(d).filter(Boolean), conseil = g.find(y => y.cote && y.cote === d.conseil), premier = conseil || (g.some(y => y.cote) ? null : g[0]);
    const repondre = y => () => {
      const e = y.champ && pied.querySelector("input.champ"), v = e?.value.trim().replace(",", ".");
      if (e && !(v && +v >= 0)) { e.focus(); e.classList.add("faux"); return; }
      const pour = !y.fin && !y.champ && freres.length > 1 && prets && tous.checked ? freres : [x]; y.f(pour.map(z => z.cle), v ? +v : undefined);
      l = y.fin ? [] : l.filter(z => !pour.includes(z)); if (l.length) ouvrir(l[0]); else f.close();
    };
    pied.replaceChildren(...g.flatMap(y => [y.champ && h("label", { class: "champ-court" }, h("span", {}, y.champ), h("input", { class: "champ", inputmode: "decimal", autocomplete: "off", onkeydown: e => { if (e.key === "Enter") { e.preventDefault(); repondre(y)(); } } })), h("button", { type: "button", class: y.lien ? "lien" : y === premier ? "bouton" : "bouton doux", onclick: repondre(y) }, y.nom)]).filter(Boolean),
      ...(!ensemble || l.length < 2 ? [] : !prets ? [h("span", { class: "pour-tous dit" }, "Tomarr ouvre les autres…")] : freres.length > 1 ? [h("label", { class: "pour-tous" }, h("span", {}, `Pour les ${freres.length} à la fois`), tous)] : []));
  }
  function ouvrir(x) { ici = x; page = 1; formes.clear(); corps.style.removeProperty("--forme"); corps.classList.remove("agrandi"); peindre(); lire(x).then(() => { if (ici === x && f.isConnected) peindre(); }); }

  f.append(h("header", {}, h("div", { class: "entete" }, h("h2", { translate: "no", tabindex: "-1", autofocus: true }, titre), h("button", { type: "button", class: "rond", "aria-label": "Fermer", title: "Fermer", onclick: () => f.close() }, icone("croix"))), onglets, dit, nom_), corps, pied);
  f.showModal(); ouvrir(ici);
  /* les autres s'ouvrent pendant qu'on regarde celui-ci */
  (async () => { await lire(l[0]); for (const x of [...l].slice(1)) { if (!f.isConnected) return; await lire(x); } if (f.isConnected && ici.d) gestes(ici.d); })();
}
