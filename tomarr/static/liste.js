import { S, GENRES, h, api, cadre, couleur, icone, image, majuscule, annoncer, aller, fenetre, teinteDe, moi, pastille, pluriel, retour, apresLEcran } from "./outils.js";
import { livre, mur } from "./cartes.js";
import { enAttendant, enVueDans, couler } from "./etal.js";
import { envies, lireEnvies, suivreEnvies, basculer, corpsDe } from "./envies.js";
import { lireCollection, lireLectures, placeDe, face, unLivre, lectureDe, etatDe } from "./biblio.js";
import { champ, formulaire, bascule } from "./compte.js";
import { geste, plus } from "./menu.js";
import { aRanger, bouton } from "./organiser.js";
import { piocher, deSerie, deLivre, deCatalogue } from "./piocher.js";
import { direSesGouts } from "./quelire.js";

/* ---------- mes listes : « À lire » et ce que j'aime, puis celles que je compose. Privées au départ, partagées si je le veux ---------- */
const rater = f => async (...x) => { try { await f(...x); } catch (y) { annoncer(majuscule(y.message), true); } };
const combien = l => l.n ? pluriel(l.n, "titre") : "Vide";
/* une liste vue de loin : un bac, et les livres qui en dépassent. `qui` : la personne qui la partage. Sur les siennes, un geste la partage ou la reprend */
export function bacListe(l, { qui, mienne } = {}) {
  const etat = mienne && !qui && !moi().seul && h("button", { type: "button", class: "bac-etat", onclick: rater(async () => { etat.disabled = true; try { await partage(l, !l.public); dire(); } finally { etat.disabled = false; } }) });
  const dire = () => { etat.setAttribute("aria-pressed", String(!!l.public)); etat.title = l.public ? "Tout le monde ici la voit" : "Toi seul la vois"; etat.replaceChildren(icone(l.public ? "foule" : "cadenas"), l.public ? "Partagée" : "Privée"); }; if (etat) dire();
  const c = h("div", { class: "bac bac-liste" }, h("button", { type: "button", class: "bac-ouvre", onclick: () => mienne ? aller({ vue: "liste", sorte: l.id < 0 ? "liste" : String(l.id) }) : aller({ vue: "laliste", id: l.id }) },
    h("span", { class: "bac-livres", "aria-hidden": "true" }, l.images.length ? l.images.slice(0, 3).map(i => image(i, "", false, "petite")) : [h("i"), h("i"), h("i")]),
    h("span", { class: "bac-nom" }, h("b", l.id > 0 && { translate: "no" }, l.nom), h("small", {}, qui && pastille(qui.nom, "mini", qui.photo), h("span", {}, combien(l))))), etat);
  teinteDe(l.images[0]).then(t => { if (t) { c.style.setProperty("--ct", t.t.toFixed(1)); c.style.setProperty("--ck", t.k.toFixed(3)); } }); return c;
}
export function nouvelleListe(corps, fini) {
  const [n, ln] = champ("Nom de la liste", "", { large: true, maxlength: "60", required: true, placeholder: "Polars de l'été" }); let oui = false;
  formulaire("Nouvelle liste", null, [ln, !moi().seul && h("div", { class: "large" }, bascule("La partager", "Dans Communauté, à ton nom.", false, v => { oui = v; }))], async () => { const x = await api("listes", "POST", { ...corps, nom: n.value, public: oui }); fini?.(x); return `${x.nom} est créée`; }, "Créer");
}
/* depuis la page d'un livre : dans quelles listes est-il ? */
export async function classer(cible, nom) {
  const corps = corpsDe(cible), d = fenetre("Ajouter à une liste", { class: "etroite" }), l = h("div", { class: "corps" }), r = (await api("listes/pour", "POST", corps)).listes;
  const ligne = x => { const i = h("input", { type: "checkbox", checked: x.la, onchange: async () => {
    i.disabled = true; const oui = i.checked;
    try { if (x.id < 0) await basculer(cible, "liste", true); else await api(`listes/${x.id}/oeuvre`, "PUT", { ...corps, oui }); x.la = oui; x.n += oui ? 1 : -1; dit.textContent = combien(x); } catch (y) { i.checked = !oui; annoncer(majuscule(y.message), true); } i.disabled = false;
  } }), dit = h("small", {}, combien(x)); return h("label", { class: "option avec-face" }, i, h("span", { class: "vignette" }, x.images[0] ? image(x.images[0], "", false, "timbre") : h("span", { class: "vide" }, icone("signet"))), h("span", {}, h("span", x.id > 0 && { translate: "no" }, x.nom), dit)); };
  l.append(...r.map(ligne));
  d.append(h("header", {}, h("h2", {}, "Ajouter à une liste"), h("p", { class: "dit", translate: "no" }, nom)), l, h("footer", {}, h("button", { type: "button", class: "bouton", onclick: () => d.close() }, "Terminé"), h("button", { type: "button", class: "bouton doux", onclick: () => nouvelleListe(corps, x => l.append(ligne({ ...x, la: true }))) }, icone("plus"), "Nouvelle liste")));
  d.showModal();
}
export const partage = async (l, oui) => { await api("listes/" + l.id, "PATCH", { public: oui }); l.public = oui; annoncer(oui ? `${l.nom} se voit dans Communauté` : `${l.nom} reste à toi`); };

/* ---------- la page ---------- */
const VIDES = {
  liste: ["Rien à lire pour l'instant", "Le signet, sur chaque couverture, range un livre ici.", "signet"],
  aime: ["Aucun coup de cœur pour l'instant", "Touche le cœur d'une couverture pour la retrouver ici.", "coeur"],
};
async function vueListe(e) {
  const onglets = h("div", { class: "onglets", role: "group", "aria-label": "Quelle liste ?" }), mot = h("p", { class: "mot-liste", translate: "no", hidden: true }), tete = h("div", { class: "agir tetiere-fin" }), sortes = h("div", { class: "sortes", role: "group", "aria-label": "Quelle catégorie ?", hidden: true }), place = h("div", {}, enAttendant());
  const nom = v => v === "aime" || v === "liste" ? v : /^\d+$/.test(v || "") ? +v : null; let f = nom(e.sorte) || nom(sessionStorage.getItem("tomarr-liste")) || "liste", g = "", B = null, listes = [], ouverte = null, tour = 0;
  const j = cadre("liste", h("div", { class: "page" }, h("div", { class: "titre" }, h("h1", {}, "Mes listes"), h("button", { type: "button", class: "bouton doux", onclick: () => nouvelleListe({}, x => { listes.splice(1, 0, x); choisir(x.id)(); }) }, icone("plus"), "Nouvelle liste")), h("div", { class: "tetiere" }, onglets, tete), mot, sortes, place)), ecran = S.ecran; couleur(null);
  const choisir = id => async () => { f = id; g = ""; try { sessionStorage.setItem("tomarr-liste", f); } catch { /* navigation privée */ } history.replaceState({ ...history.state, sorte: String(f) }, "", "#/ma-liste" + (f === "liste" ? "" : "/" + f)); if (typeof f === "number") { onglets.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.l === String(f)))); await rater(ouvrir)(); } peindre(); };
  const ouvrir = async () => { const n = ++tour, x = await api("listes/" + f); if (n === tour) ouverte = x; };
  let dernier = ""; /* ce que montrent les cartes : au retour d'un livre, la page ne se redessine que s'il y a du neuf */
  const vu = () => JSON.stringify([listes.map(x => [x.id, x.nom, x.n, x.public]), ouverte && [ouverte.mot, ouverte.oeuvres.map(x => x.cle)], envies().map(x => { const { s, v } = placeDe(x, B), l = s && lectureDe(s); return [x.cle, x.aime, x.liste, (v || s?.livres[0])?.image, l ? [l.lus, l.n, etatDe(l.ouvert?.id), s.manque?.length] : v && etatDe(v.id)]; })]);
  function peindre() {
    if (typeof f === "number" && !listes.some(x => x.id === f)) f = "liste"; place.dataset.liste = f; dernier = vu(); const l = envies(), une = typeof f === "number" ? ouverte?.id === f && ouverte : null, resume = listes.find(x => x.id === f) || listes[0];
    const onglet = (id, t, signe, n, sien) => h("button", { type: "button", "data-l": id, "aria-pressed": String(id === f), onclick: choisir(id) }, signe && icone(signe), h("span", sien && { translate: "no" }, t), n > 0 && h("small", {}, String(n)));
    onglets.replaceChildren(onglet("liste", "À lire", "signet", l.filter(x => x.liste).length), onglet("aime", "J'aime", "coeur", l.filter(x => x.aime).length), ...listes.filter(x => x.id > 0).map(x => onglet(x.id, x.nom, null, x.n, true)));
    enVueDans(onglets);
    peindreTete(resume, une); if (typeof f === "number" && !une) return place.replaceChildren(enAttendant());
    const mien = (une ? une.oeuvres.map(x => ({ x: { ...x, serie: x.serie, livre: x.livre }, o: x.oeuvre })) : l.filter(x => x[f]).sort((a, b) => b[f] - a[f]).map(x => ({ x, o: { ...x.oeuvre, aime: !!x.aime, liste: !!x.liste } }))).map(m => { const { s, v } = placeDe(m.x, B); return { ...m, s, v, genre: s?.genre || v?.genre || m.o.genre }; });
    const la = GENRES.filter(([id]) => mien.some(m => m.genre === id)); if (!la.some(y => y[0] === g)) g = "";
    sortes.hidden = la.length < 2; sortes.replaceChildren(...[["", "Tout"], ...la].map(([id, t]) => h("button", { type: "button", "data-g": id, "data-id": id, "aria-pressed": String(id === g), onclick: () => { g = id; peindre(); } }, id && icone(id), t)));
    const vus = mien.filter(m => !g || m.genre === g), ici = vus.filter(m => m.s || m.v), dehors = vus.filter(m => !m.s && !m.v), carres = g === "audio", carte = m => m.s ? face(m.s) : m.v ? unLivre(m.v) : livre({ ...m.o });
    if (!vus.length) { const [t, d, signe] = VIDES[f] || ["Cette liste est vide", "Ajoute des livres d'ici ou d'ailleurs, dans l'ordre que tu veux.", "etagere"]; return place.replaceChildren(h("div", { class: "vide liste-vide" }, icone(signe), h("h2", {}, t), h("p", {}, d), une ? h("button", { type: "button", class: "bouton", onclick: () => ajouter(une) }, icone("plus"), "Ajouter des livres") : f === "aime" ? h("button", { type: "button", class: "bouton", onclick: () => direSesGouts() }, "Dire ce que j'ai aimé") : h("button", { type: "button", class: "bouton", onclick: () => aller({ vue: "decouvrir" }) }, "Trouver un livre"))); }
    if (une) return place.replaceChildren(h("section", { class: "groupe" }, couler(mur([], carres), vus, m => retirable(carte(m), m, une))));
    const peu = Math.max(ici.length, dehors.length) * 156 < place.clientWidth * .62, premiere = !!place.querySelector(".fantome");
    const bloc = (t, m) => m.length && h("section", { class: "groupe" }, h("div", { class: "groupe-tete" }, h("h2", {}, t), h("span", { class: "nombre" }, String(m.length))), peu ? h("div", { class: "piste peu" }, m.map(carte)) : couler(mur([], carres), m, carte));
    place.replaceChildren(...[bloc("Prêts à lire", ici), bloc("Pas encore dans la bibliothèque", dehors)].filter(Boolean)); if (premiere && ici.length > 12) apresLEcran([...place.children].slice(1));
  }
  /* ce que l'on fait de la liste ouverte : la partager, la remplir, la ranger */
  function peindreTete(x, une) {
    const partager = f !== "aime" && !moi().seul && geste(x.public ? "foule" : "cadenas", x.public ? "Partagée" : "Privée", rater(async () => { await partage(x, !x.public); if (une) une.public = x.public; peindre(); }), { actif: x.public, titre: x.public ? "Tout le monde ici la voit" : "Toi seul la vois" });
    mot.hidden = !une?.mot; mot.textContent = une?.mot || "";
    tete.replaceChildren(...[une && une.oeuvres.length > 0 && geste("plus", "Ajouter", () => ajouter(une)), f === "aime" && geste("plus", "Ajouter", () => direSesGouts(), { titre: "Dire ce que j'ai aimé" }), partager,
      une && plus(une.nom, () => [{ signe: "corriger", nom: "Nom et description", f: () => corriger(une) }, une.oeuvres.length > 0 && { signe: "glisser", nom: "Ranger la liste", detail: "Changer l'ordre, retirer des titres", f: () => ranger(une) },
        { signe: "corbeille", nom: "Supprimer la liste", sur: "La supprimer ? Les livres restent dans la bibliothèque", f: async () => { await api("listes/" + une.id, "DELETE"); listes = listes.filter(y => y.id !== une.id); annoncer(`${une.nom} est supprimée`); await choisir("liste")(); } }])].filter(Boolean));
  }
  const nomDe = x => { const { s, v } = placeDe(x, B); return s?.nom || v?.titre || x.oeuvre.serie || x.oeuvre.titre; };
  /* la croix, sur une couverture de sa liste */
  function retirable(e, m, une) {
    const cle = m.x.cle, nom_ = nomDe(m.x), corps = m.s ? { serie: m.x.serie } : m.v ? { livre: m.v.id } : { oeuvre: { ...m.o, demande: undefined } };
    e.classList.add("a-cacher"); e.append(h("button", { type: "button", class: "refuser cacher-la", title: "Retirer de la liste", "aria-label": `Retirer ${nom_} de la liste`, onclick: rater(async () => {
      const ordre = une.oeuvres.map(y => y.cle); await api(`listes/${une.id}/oeuvre`, "PUT", { cle, oui: false }); await relire();
      annoncer(`${nom_} n'est plus dans ${une.nom}`, false, ["Annuler", rater(async () => { await api(`listes/${une.id}/oeuvre`, "PUT", { ...corps, oui: true }); await api(`listes/${une.id}/ordre`, "PUT", { cles: ordre }); await relire(); })]);
    }) }, icone("croix"))); return e;
  }
  function corriger(une) {
    const [n, ln] = champ("Nom de la liste", une.nom, { large: true, maxlength: "60", required: true }), [m, lm] = champ("Quelques mots", une.mot, { large: true, maxlength: "200", placeholder: "Facultatif" });
    formulaire("Cette liste", null, [ln, lm], async () => { await api("listes/" + une.id, "PATCH", { nom: n.value, mot: m.value }); await relire(); return "Enregistré"; }, "Enregistrer");
  }
  function ranger(une) {
    const d = fenetre("Ranger la liste", { class: "haute" }); let envoi = Promise.resolve(), l = une.oeuvres.map(x => ({ id: x.cle, nom: nomDe(x), icone: x.oeuvre.genre, vu: true, lien: true }));
    const r = aRanger(neuf => { l = neuf; envoi = envoi.then(rater(() => api(`listes/${une.id}/ordre`, "PUT", { cles: l.map(x => x.id) }))); }, x => [bouton("croix", `Retirer ${x.nom}`, rater(async () => { await api(`listes/${une.id}/oeuvre`, "PUT", { cle: x.id, oui: false }); l = l.filter(y => y !== x); r.poser(l); if (!l.length) d.close(); }))], true); r.poser(l);
    d.append(h("header", {}, h("h2", {}, "Ranger la liste"), h("p", { class: "dit", translate: "no" }, une.nom)), h("div", { class: "corps ranger-ici" }, r.liste), h("footer", {}, h("button", { type: "button", class: "bouton", onclick: () => d.close() }, "Terminé")));
    d.addEventListener("close", () => envoi.then(relire).catch(() => {})); d.showModal();
  }
  function ajouter(une) {
    const dedans = new Set(une.oeuvres.flatMap(x => [x.serie && "s" + x.serie, x.livre && "x" + x.livre, "o" + JSON.stringify([x.oeuvre.genre, x.oeuvre.serie || x.oeuvre.titre])].filter(Boolean))), cle = c => c.s ? "s" + c.s.k : c.x ? (c.x.s && c.x.numero !== null ? "s" + c.x.s.k : "x" + c.x.id) : "o" + JSON.stringify([c.o.genre, c.o.serie || c.o.titre]);
    let montres = 0; const pris = c => dedans.has(cle(c));
    /* ce que l'on aime et ce que l'on a lu : c'est de là que vient une liste, le plus souvent */
    const idees = [...envies().sort((a, b) => (b.aime || 0) - (a.aime || 0) || b.liste - a.liste).map(x => { const { s, v } = placeDe(x, B); return s ? deSerie(s) : v ? deLivre(v) : deCatalogue(x.oeuvre); }), ...B.series.filter(s => lectureDe(s).etat).map(deSerie), ...B.seuls.filter(x => etatDe(x.id).statut).map(deLivre)].filter((c, k, l) => l.findIndex(y => cle(y.cible) === cle(c.cible)) === k && !pris(c.cible));
    piocher({ titre: "Ajouter des livres", signe: "coche", pris, dire: () => `${une.nom} : ${pluriel(dedans.size && new Set([...dedans].filter(x => x[0] === "o")).size, "titre")}`,
      proposer: async () => { const l = idees.filter(c => !pris(c.cible)).slice(montres, montres += 24); if (!l.length && montres > 24) { montres = 0; return idees.filter(c => !pris(c.cible)).slice(0, montres = 24); } return l; },
      toucher: async (c, oui) => { await api(`listes/${une.id}/oeuvre`, "PUT", { ...corpsDe(c), oui }); const o = "o" + JSON.stringify([(c.o || c.s || c.x).genre, c.o ? c.o.serie || c.o.titre : c.s ? c.s.nom : c.x.s?.nom || c.x.titre]); for (const k of [cle(c), o]) oui ? dedans.add(k) : dedans.delete(k); },
      fini: n => n && relire().catch(() => {}) });
  }
  const relire = async neuf => { let r; [B, , r] = await Promise.all([lireCollection(neuf), lireEnvies(neuf), api("listes"), lireLectures().catch(() => null)]); listes = r.listes; if (typeof f === "number") { if (listes.some(x => x.id === f)) await ouvrir(); else f = "liste"; } if (S.ecran === ecran && vu() !== dernier) peindre(); };
  ecran.revenir = () => relire().catch(() => {});
  ecran.suivre = () => B && peindre();
  try { await relire(); } catch (x) { if (j === S.jeton) place.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))); }
}
suivreEnvies(() => S.ecran?.vue === "liste" && S.ecran.suivre?.());
S.vues.liste = vueListe;

/* ---------- la liste de quelqu'un d'autre : ses choix, dans son ordre, avec mes propres cœurs dessus ---------- */
S.vues.laliste = async ({ id }) => {
  const tete = h("header", { class: "tete-partagee" }), place = h("div", {}, h("p", { class: "dit" }, "Lecture…")), j = cadre("laliste", h("div", { class: "page" }, retour("Communauté"), tete, place)), ecran = S.ecran; couleur(null); let vu = "";
  async function relire() {
    const [B, , r] = await Promise.all([lireCollection(), lireEnvies(), api("listes/" + id), lireLectures().catch(() => null)]), c = JSON.stringify(r); if (S.ecran !== ecran || c === vu) return; vu = c;
    if (r.mienne) return aller({ vue: "liste", sorte: r.id < 0 ? "liste" : String(r.id) }, true);
    const p = r.qui; tete.replaceChildren(...[h("h1", r.id > 0 && { translate: "no" }, r.nom), h("p", { class: "auteur-liste" }, h("button", { type: "button", onclick: () => aller({ vue: "communaute", qui: p.id }) }, pastille(p.nom, "mini", p.photo), h("b", { translate: "no" }, p.nom)), h("span", {}, pluriel(r.oeuvres.length, "titre"))), r.mot && h("p", { class: "mot-liste", translate: "no" }, r.mot)].filter(Boolean));
    place.replaceChildren(r.oeuvres.length ? couler(mur(), r.oeuvres, x => { const { s, v } = placeDe(x, B); return s ? face(s) : v ? unLivre(v) : livre({ ...x.oeuvre }); }) : h("p", { class: "dit" }, "Cette liste est vide pour l'instant."));
  }
  ecran.revenir = () => relire().catch(() => {});
  try { await relire(); } catch (x) { if (j === S.jeton) place.replaceChildren(h("p", { class: "dit" }, majuscule(x.message))); }
};
