import { S, GENRES, h, cadre, couleur, icone, majuscule, aller } from "./outils.js";
import { livre, mur } from "./cartes.js";
import { envies, lireEnvies, suivreEnvies } from "./envies.js";
import { lireCollection, placeDe, face, unLivre, lectureDe, etatDe } from "./biblio.js";

/* ---------- ma liste : ce que je compte lire, et ce que j'aime. Prêt à lire d'abord, le reste ensuite ---------- */
const SORTES = [["liste", "À lire", "signet"], ["aime", "J'aime", "coeur"]];
const VIDES = {
  liste: ["Rien à lire pour l'instant", "Le signet, sur chaque couverture, range un livre ici.", "signet"],
  aime: ["Aucun coup de cœur pour l'instant", "Touche le cœur d'une couverture pour la retrouver ici.", "coeur"],
};
async function vueListe(e) {
  const onglets = h("div", { class: "onglets", role: "group", "aria-label": "Que montrer ?" }), sortes = h("div", { class: "sortes", role: "group", "aria-label": "Quelle catégorie ?" }), place = h("div", {}, h("p", { class: "dit" }, "Lecture…"));
  let f = e.sorte === "aime" ? "aime" : e.sorte === "liste" ? "liste" : sessionStorage.getItem("tomarr-liste") || "liste", g = "", B = null;
  const j = cadre("liste", h("div", { class: "page" }, h("div", { class: "titre" }, h("h1", {}, "Ma liste")), h("div", { class: "tetiere" }, onglets), sortes, place)), ecran = S.ecran; couleur(null);
  let dernier = ""; /* ce que montrent les cartes : au retour d'un livre, la page ne se redessine que s'il y a du neuf */
  const vu = () => JSON.stringify(envies().map(x => { const { s, v } = placeDe(x, B), l = s && lectureDe(s); return [x.cle, x.aime, x.liste, (v || s?.livres[0])?.image, l ? [l.lus, l.n, etatDe(l.ouvert?.id), s.manque?.length] : v && etatDe(v.id)]; }));
  function peindre() {
    dernier = vu(); const l = envies(), choisir = id => () => { f = id; g = ""; try { sessionStorage.setItem("tomarr-liste", f); } catch { /* navigation privée */ } history.replaceState({ ...history.state, sorte: f }, "", "#/ma-liste" + (f === "aime" ? "/aime" : "")); peindre(); };
    onglets.replaceChildren(...SORTES.map(([id, t, signe]) => { const n = l.filter(x => x[id]).length; return h("button", { type: "button", "aria-pressed": String(id === f), onclick: choisir(id) }, icone(signe), t, n > 0 && h("small", {}, String(n))); }));
    const mien = l.filter(x => x[f]).sort((a, b) => b[f] - a[f]).map(x => { const { s, v } = placeDe(x, B); return { x, s, v, genre: s?.genre || v?.genre || x.oeuvre.genre }; });
    const la = GENRES.filter(([id]) => mien.some(m => m.genre === id)); if (!la.some(y => y[0] === g)) g = "";
    sortes.hidden = la.length < 2; sortes.replaceChildren(...[["", "Tout"], ...la].map(([id, t]) => h("button", { type: "button", "data-g": id, "data-id": id, "aria-pressed": String(id === g), onclick: () => { g = id; peindre(); } }, id && icone(id), t)));
    const vus = mien.filter(m => !g || m.genre === g), ici = vus.filter(m => m.s || m.v), dehors = vus.filter(m => !m.s && !m.v), carres = g === "audio";
    if (!vus.length) { const [t, d, signe] = VIDES[f]; return place.replaceChildren(h("div", { class: "vide liste-vide" }, icone(signe), h("h2", {}, t), h("p", {}, d), h("button", { type: "button", class: "bouton", onclick: () => aller({ vue: "decouvrir" }) }, "Trouver un livre"))); }
    const peu = Math.max(ici.length, dehors.length) * 156 < place.clientWidth * .62;
    const bloc = (t, m, carte) => m.length && h("section", { class: "groupe" }, h("div", { class: "groupe-tete" }, h("h2", {}, t), h("span", { class: "nombre" }, String(m.length))), peu ? h("div", { class: "piste peu" }, m.map(carte)) : mur(m.map(carte), carres));
    place.replaceChildren(...[bloc("Prêts à lire", ici, m => m.s ? face(m.s) : unLivre(m.v)), bloc("Pas encore dans la bibliothèque", dehors, m => livre({ ...m.x.oeuvre, aime: !!m.x.aime, liste: !!m.x.liste }))].filter(Boolean));
  }
  const relire = async neuf => { [B] = await Promise.all([lireCollection(neuf), lireEnvies(neuf)]); if (S.ecran === ecran && vu() !== dernier) peindre(); };
  ecran.revenir = () => relire().catch(() => {});
  ecran.suivre = () => B && peindre();
  try { await relire(); } catch (x) { if (j === S.jeton) place.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))); }
}
suivreEnvies(() => S.ecran?.vue === "liste" && S.ecran.suivre?.());
S.vues.liste = vueListe;
