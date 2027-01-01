import { S, GENRES, NOMS, LANGUES, h, fil, majuscule, image, icone, pluriel, cadre, aller, retour, fenetre, modere, couleur, fixe, sansAccent } from "./outils.js";
import { bande, ouvrir } from "./cartes.js";
import { ligne, qualifier, envoyer, etendue } from "./versions.js";
import { prendreLien } from "./lien.js";
import { deposer } from "./deposer.js";

/* ---------- chercher à la main : tes mots sur toutes tes sources, et chaque version rangée sous l'œuvre qu'elle contient ---------- */
const COURT = 5, LARGE = 6, maison = () => S.etat.livres || "fr";
const TRIS = { choix: ["Meilleur choix", () => 0], sources: ["Plus de seeds", (a, b) => (b.direct ? 1e6 : b.sources ?? -1) - (a.direct ? 1e6 : a.sources ?? -1)], recent: ["Plus récent", (a, b) => (b.date || 0) - (a.date || 0)], petit: ["Plus léger", (a, b) => (a.taille || 1e15) - (b.taille || 1e15)], gros: ["Plus gros", (a, b) => (b.taille || 0) - (a.taille || 0)] };
/* `q` : ce que l'on cherche. `oeuvre` : la page ou la demande d'où l'on vient, elle passe devant celles du même nom */
export const chercherMain = (q = "", oeuvre = null) => aller({ vue: "a-la-main", q, oeuvre });

function vueMain(e) {
  if (!modere()) return S.vues.accueil({});
  let genre = e.genre || "", oeuvre = e.oeuvre || null, tour = 0, trace = 0, versions = new Map(), oeuvres = new Map(), numero = null, total = null, faits = 0, pannes = [], fini = true, langue = "", dehors = false;
  const ouverts = new Set(), tri = { get v() { const t = localStorage.getItem("tomarr-tri"); return TRIS[t] ? t : "choix"; } };
  const champ = h("input", { class: "champ", type: "search", value: e.q || "", placeholder: "Un titre, une série et son tome, un auteur", "aria-label": "Ce que tu cherches", autocomplete: "off", spellcheck: "false", enterkeyhint: "search" });
  const sortes = h("div", { class: "sortes", role: "group", "aria-label": "Quelle catégorie ?" }), dit = h("p", { class: "avancee", role: "status" }), barre = h("div", { class: "filtres", role: "group", "aria-label": "Trier et filtrer", hidden: true }), place = h("div", { class: "lots-trouves" });
  const j = cadre("a-la-main", h("div", { class: "page" }, retour(), h("div", { class: "titre" }, h("h1", {}, "Chercher à la main"), h("div", { class: "deux-gestes" },
    h("button", { type: "button", class: "bouton doux", onclick: () => deposer(oeuvre ? { oeuvre } : {}) }, icone("depot"), "J'ai le fichier"), h("button", { type: "button", class: "bouton doux", onclick: () => prendreLien(oeuvre ? { oeuvre } : {}) }, icone("telecharger"), "J'ai un lien"))),
    h("form", { class: "quete-main", role: "search", onsubmit: x => { x.preventDefault(); if (champ.value.trim() !== (e.q || "").trim()) oeuvre = null; lancer(); champ.blur(); } }, icone("loupe"), champ, h("button", { class: "bouton" }, "Chercher")), sortes, h("div", { class: "etat-main" }, dit, barre), place)); couleur(null);
  S.ecran.pret = true;

  function peindreSortes() {
    sortes.replaceChildren(...GENRES.map(([id, nom]) => { const g = id === "tout" ? "" : id; return h("button", { type: "button", "data-id": id, "data-g": id, "aria-pressed": String(g === genre), onclick: () => { genre = g; peindreSortes(); if (champ.value.trim()) lancer(); } }, id !== "tout" && icone(id), nom); }));
  }
  const vide = () => place.replaceChildren(h("div", { class: "rien" }, S.etat.indexeurs ? [h("h2", {}, "Cherche sur toutes tes sources à la fois"), h("p", {}, "« Overlord T5 », « Camus Sisyphe » ou un ISBN. Chaque résultat dit ce qu'il contient et où il sera rangé.")]
    : [h("h2", {}, "Aucune source pour l'instant"), h("p", {}, "Ajoute Jackett, Prowlarr ou Nyaa pour voir ce qui est disponible."), h("button", { type: "button", class: "bouton", onclick: () => aller({ vue: "reglages", partie: "sources" }) }, "Ajouter une source")]));

  async function lancer() {
    const q = champ.value.trim(), t = ++tour; if (!q || !S.etat.indexeurs) return vide();
    e.q = q; history.replaceState({ ...history.state, q, genre, oeuvre }, "");
    versions = new Map(); oeuvres = new Map(); ouverts.clear(); numero = total = null; faits = 0; pannes = []; fini = false; langue = ""; dehors = false;
    const vivant = () => t === tour && S.ecran?.jeton === j; dit.textContent = "Recherche sur tes sources…"; place.replaceChildren(); barre.hidden = true;
    try {
      for await (const l of fil("fouiller", { corps: { texte: q, genre, oeuvre } })) {
        if (!vivant()) return;
        for (const m of l) {
          if (m.type === "question") numero = m.numero;
          else if (m.type === "debut") total = m.total;
          else if (m.type === "oeuvres") for (const [k, o] of Object.entries(m.oeuvres)) oeuvres.set(k, o);
          else if (m.type === "places") { for (const [i, p] of Object.entries(m.places)) if (versions.has(i)) qualifier(Object.assign(versions.get(i), p)); }
          else if (m.type === "indexeur") { if (m.erreur) pannes.push(m); if (total !== null) faits++; for (const v of m.versions) versions.set(v.id, qualifier(v)); }
        }
        clearTimeout(trace); trace = setTimeout(() => vivant() && fixe(peindre), 90);
      }
      if (vivant()) { clearTimeout(trace); fini = true; fixe(peindre); }
    } catch (x) { if (vivant()) { fini = true; clearTimeout(trace); peindre(); dit.textContent = majuscule(x.message); } }
  }

  /* le tome cherché, d'abord dans ta langue ; puis le reste, d'abord dans ta langue */
  const contient = v => numero === null ? 0 : etendue(v).includes(numero) ? (v.quoi === "seul" ? 2 : 1) : v.integrale && !v.tomes ? 1 : 0;
  const parle = v => v.langue === maison() || v.langue === "multi" ? 2 : v.langue ? 0 : 1, juste = v => (contient(v) ? 20 : 0) + 5 * parle(v) + contient(v);
  const ordonner = l => l.sort((a, b) => TRIS[tri.v][1](a, b) || (b.sources !== 0) - (a.sources !== 0) || b.correspond - a.correspond || juste(b) - juste(a) || (b.points || 0) - (a.points || 0) || b.rang - a.rang || (b.sources ?? 0) - (a.sources ?? 0));

  function peindreBarre(l) {
    barre.hidden = l.length < 2; if (barre.hidden || barre.contains(document.activeElement)) return;
    const par = new Map(); for (const v of l) par.set(v.langue || "?", (par.get(v.langue || "?") || 0) + 1);
    const choix = (nom, valeur, options, f) => h("select", { class: "champ" + (nom === "Langue" && valeur ? " actif" : ""), "aria-label": nom, onchange: x => { f(x.target.value); x.target.blur(); peindre(); } }, options.map(([v, n]) => h("option", { value: v, selected: v === valeur }, n)));
    barre.replaceChildren(choix("Langue", langue, [["", "Langue"], ...[...par].sort((a, b) => b[1] - a[1]).map(([k, n]) => [k, `${k === "?" ? "Non précisée" : k === "multi" ? "Multi" : LANGUES[k] || "Autre langue"} (${n})`])], v => { langue = v; }),
      choix("Trier", tri.v, Object.entries(TRIS).map(([k, [n]]) => [k, n]), v => localStorage.setItem("tomarr-tri", v)));
  }
  /* les livres audio d'une même série se suivent sous son nom, chacun garde sa fiche */
  const famille = v => { const o = oeuvres.get(v.oeuvre); return o?.genre === "audio" && o.serie && o.numero !== null ? `audio|${sansAccent(o.serie)}` : v.oeuvre || ""; };
  const deQui = (k, g) => { if (!k.startsWith("audio|")) return oeuvres.get(k); const l = [...new Set(g.map(v => oeuvres.get(v.oeuvre)))]; return l.find(o => o.numero === numero) || l.sort((a, b) => a.numero - b.numero)[0]; };
  function peindre() {
    const l = [...versions.values()]; peindreBarre(l);
    const p = pannes.length ? ` Sans réponse : ${pannes.map(x => `${x.nom} (${x.erreur})`).join(", ")}.` : "";
    dit.textContent = (!fini ? (total === null ? "Recherche sur tes sources…" : `${faits} site${faits > 1 ? "s" : ""} sur ${total} ${faits > 1 ? "ont" : "a"} répondu.`) : l.length ? `${pluriel(l.length, "version trouvée", "versions trouvées")}.` : "") + p;
    if (fini && !l.length) return place.replaceChildren(h("div", { class: "rien" }, h("h2", {}, "Rien sur tes sources"), h("p", {}, "Essaie avec moins de mots, ou le titre d'origine.")));
    const groupes = new Map(); for (const v of l) if (!langue || (v.langue || "?") === langue) { const k = famille(v); groupes.has(k) ? groupes.get(k).push(v) : groupes.set(k, [v]); }
    const seuls = groupes.get("") || []; groupes.delete("");
    const vivantes = g => g.filter(v => v.sources !== 0 && v.correspond), force = k => { const o = deQui(k, groupes.get(k)), g = vivantes(groupes.get(k)); return [oeuvre && groupes.get(k).some(v => oeuvres.get(v.oeuvre)?.id === oeuvre.id) ? 1 : 0, Math.min(2, o.ressemble || 0), Math.max(0, ...g.map(v => contient(v) ? 1 + parle(v) : 0)), g.some(v => parle(v) === 2) ? 1 : 0, g.length, groupes.get(k).length]; };
    const rangs = [...groupes.keys()].filter(k => deQui(k, groupes.get(k))).map(k => [k, force(k)]).sort(([, a], [, b]) => { for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return b[i] - a[i]; return 0; });
    const lot = (k, g, tete, choisir) => {
      ordonner(g); const court = !ouverts.has(k) && g.length > COURT + 2, o = deQui(k, g);
      return h("section", { class: "lot-trouve", "data-g": o?.genre }, tete, h("div", { class: "panneau" }, h("ul", { class: "liste" }, g.slice(0, court ? COURT : 200).map(v => ligne(v, oeuvres.get(v.oeuvre), [], null, { choisir, cherche: numero })))), court && h("button", { type: "button", class: "lien", onclick: () => { ouverts.add(k); peindre(); } }, `Montrer les ${g.length} versions`));
    };
    const large = ouverts.has("*") || rangs.length <= LARGE + 1;
    place.replaceChildren(...rangs.slice(0, large ? rangs.length : LARGE).map(([k]) => {
      const o = deQui(k, groupes.get(k)), b = k.startsWith("audio|") ? null : bande(o), vers = x => ouvrir(o, null, x.currentTarget.closest("header").querySelector("img"));
      return lot(k, groupes.get(k), h("header", {}, h("button", { type: "button", class: "vignette", "aria-label": `Ouvrir ${o.serie || o.titre}`, onclick: vers }, image(o.image, o.serie || o.titre, false, "petite", o.auteurs[0])), h("div", {}, h("h2", { translate: "no" }, h("button", { type: "button", onclick: vers }, k.startsWith("audio|") || o.serie && o.est_serie ? o.serie : o.titre)), h("p", {}, icone(o.genre), [NOMS[o.genre], ...o.auteurs.slice(0, 2)].join(", "))), b));
    }), ...(large ? [] : [h("button", { type: "button", class: "bouton doux voir-dehors", onclick: () => { ouverts.add("*"); peindre(); } }, `Voir ${rangs.length - LARGE} autres œuvres`)]), ...(seuls.length && large ? [dehors || !rangs.length ? lot("", seuls, h("header", {}, h("div", {}, h("h2", {}, "À toi de dire ce que c'est"), h("p", {}, "Aucun catalogue ne reconnaît ces titres."))), quelle) : h("button", { type: "button", class: "bouton doux voir-dehors", onclick: () => { dehors = true; peindre(); } }, `Voir ${pluriel(seuls.length, "autre résultat", "autres résultats")}`)] : []));
  }

  /* une version sans fiche : l'œuvre se choisit dans les catalogues, ou se nomme */
  function quelle(v, fichiers) {
    const d = fenetre("C'est quelle œuvre ?", { class: "depuis-lien" }), liste = h("div", { class: "options" }), mot = h("p", { class: "dit", role: "status" }); let choisie = null, t = 0;
    const nom = h("input", { class: "champ", type: "search", value: v.nom || v.titre, maxlength: 200, "aria-label": "Nom de l'œuvre", autocomplete: "off", spellcheck: "false" }), sorte = h("select", { class: "champ", "aria-label": "Catégorie" }, GENRES.slice(1).map(([g, n]) => h("option", { value: g, selected: g === (genre || (v.formats.some(f => /^cb/.test(f)) ? "manga" : "livre")) }, n)));
    const libre = h("div", { class: "formulaire" }, h("label", {}, "Catégorie", sorte)), prendre = h("button", { type: "button", class: "bouton", onclick: async () => {
      if (await envoyer(prendre, { version: v.id, oeuvre: choisie, titre: nom.value, genre: sorte.value, fichiers: fichiers ?? null }, null)) d.close();
    } }, "Télécharger");
    const option = o => h("label", { class: "option avec-face" }, h("input", { type: "radio", name: "oeuvre", checked: choisie === o, onchange: () => { choisie = o; libre.hidden = !!o; } }), o ? h("span", { class: "vignette" }, image(o.image, o.serie || o.titre)) : h("span", { class: "vignette vide" }, icone("corriger")),
      h("span", {}, o ? h("span", { translate: "no" }, o.serie || o.titre) : "Aucune de celles-là", h("small", {}, o ? [NOMS[o.genre] || "", o.auteurs?.[0]].filter(Boolean).join(", ") : "Tomarr garde le nom que tu écris")));
    const montrer = l => { const vus = new Set(), bons = l.filter(o => { const c = o.genre + "|" + (o.serie || o.titre).toLowerCase(); return !vus.has(c) && vus.add(c); }).slice(0, 6); if (choisie && !bons.includes(choisie)) bons.unshift(choisie); choisie ||= bons[0] || null; libre.hidden = !!choisie; liste.replaceChildren(...[...bons, null].map(option)); };
    async function chercher() {
      const n = ++t, q = nom.value.trim(); if (!q) return; mot.textContent = "Recherche dans les catalogues…"; choisie = null; let l = [];
      try { for await (const x of fil("recherche?q=" + encodeURIComponent(q.slice(0, 200)) + (genre ? "&genre=" + genre : ""))) { if (n !== t || !d.isConnected) return; for (const r of x) if (r.rayons) l = Object.values(r.rayons).flat(); } } catch { /* sans catalogue, il reste le nom écrit */ }
      if (n === t && d.isConnected) { mot.textContent = ""; montrer(l); }
    }
    d.append(h("header", {}, h("h2", {}, "C'est quelle œuvre ?"), h("p", { class: "dit", translate: "no" }, v.titre), h("form", { class: "cherche-face", onsubmit: x => { x.preventDefault(); chercher(); } }, nom, h("button", { class: "bouton doux" }, "Chercher")), mot), h("div", { class: "corps" }, liste, libre), h("footer", {}, prendre, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer")));
    montrer([]); d.showModal(); chercher(); return true;
  }

  /* de retour ici : la liste est restée telle quelle, une recherche interrompue reprend */
  S.ecran.revenir = () => { if (!fini) lancer(); };
  peindreSortes(); if (e.q) lancer(); else { vide(); champ.focus({ preventScroll: true }); }
}
S.vues["a-la-main"] = vueMain;
