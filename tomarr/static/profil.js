import { S, h, api, cadre, couleur, teindre, teinteDe, icone, image, majuscule, annoncer, aller, moi, pastille, pluriel, retour, fenetre, niveler } from "./outils.js";
import { piste } from "./etal.js";
import { deChezToi, livre, mur } from "./cartes.js";
import { moment, etoile, rendrePublic, dosDe } from "./communaute.js";
import { bacListe, nouvelleListe } from "./liste.js";
import { champ, formulaire } from "./compte.js";
import { geste } from "./menu.js";
import { direSesGouts } from "./quelire.js";

/* ---------- la page de quelqu'un : son visage, ses cinq préférés, ses listes, puis ce qu'il lit. La sienne montre ce que les autres voient, et de quoi la composer ---------- */
const CINQ = 5, montree = x => x.carte ? deChezToi(x.carte) : livre({ ...x.oeuvre }), nomDe = x => x.carte ? x.carte.serie || x.carte.titre : x.oeuvre.serie || x.oeuvre.titre, faceDe = x => (x?.carte || x?.oeuvre)?.image, genreDe = x => (x?.carte || x?.oeuvre)?.genre;
const rater = f => async (...x) => { try { await f(...x); } catch (y) { annoncer(majuscule(y.message), true); } };
const vues = new Map();  // la page de chacun, telle qu'on l'a vue : elle revient d'un coup, puis se met à jour
export async function vueProfil({ qui }) {
  const toi = qui === moi().id, tete = h("header", { class: "enseigne tete-profil" }), corps = h("div", { class: "corps-communaute" }, h("p", { class: "dit" }, "Lecture…"));
  const j = cadre(toi ? "profil" : "communaute", tete, h("div", { class: "page" }, corps)), ecran = S.ecran; if (!toi) ecran.dedans = true; couleur(null);
  let r = null, vu = ""; const relire = async () => { const n = await api("communaute/" + qui), c = JSON.stringify(n); if (S.ecran !== ecran || c === vu) return; vu = c; r = n; vues.set(moi().id + " " + qui, c); peindre(); };
  const ouvre = x => { const e = montree(x), b = e.querySelector(".ouvrir"); return () => b.click(); };
  /* sa couleur vient de son premier préféré */
  function peindreTete() {
    const l = r.preferes, faits = [r.encours && `${r.encours} en cours`, r.lus && pluriel(r.lus, "terminé"), r.notes && pluriel(r.notes, "note"), r.aimes && pluriel(r.aimes, "coup de cœur", "coups de cœur")].filter(Boolean).join(", ");
    const mot = toi ? h("button", { type: "button", class: "mot-profil", title: "Changer ces quelques mots", onclick: ecrire }, r.mot ? h("span", { translate: "no" }, r.mot) : "Quelques mots sur toi", icone("corriger")) : r.mot && h("p", { class: "mot-profil", translate: "no" }, r.mot);
    const dit = toi ? h("button", { type: "button", title: "Choisir mes préférés", onclick: choisir }, "Mes préférés", icone("corriger")) : h("span", {}, r.choisis ? "Ses préférés" : "Ses derniers coups de cœur"), debout = h("div", { class: "preferes" }, l.map(x => h("button", { type: "button", title: nomDe(x), "aria-label": nomDe(x), onclick: ouvre(x) }, image(faceDe(x), nomDe(x), false, "moyenne"))), toi && Array.from({ length: Math.max(0, CINQ - l.length) }, () => h("button", { type: "button", class: "place-libre", title: "Choisir un préféré", "aria-label": "Choisir un préféré", onclick: choisir }, icone("plus"))));
    tete.replaceChildren(...[!toi && retour("Communauté"), h("div", { class: "profil-qui" }, pastille(r.nom, "grande", r.photo), h("div", {}, h("h1", { translate: "no" }, r.nom), mot, faits && h("p", { class: "faits" }, faits),
      toi && h("div", { class: "agir" }, [!moi().seul && geste(r.public ? "foule" : "cadenas", r.public ? "Profil public" : "Profil privé", rater(async () => { await rendrePublic(!r.public); await relire(); }), { actif: r.public, titre: r.public ? "Tes lectures se voient dans Communauté" : "Toi seul vois cette page" }), r.public && geste("oeil", "Ce qui se voit", trier), geste("reglages", "Réglages", () => aller({ vue: "reglages" }))].filter(Boolean)))), (l.length > 0 || toi) && h("div", { class: "a-l-honneur" }, dit, debout)].filter(Boolean));
    teinteDe(faceDe(l[0])).then(c => { if (S.ecran === ecran) { ecran.teint = c; teindre(c || { t: 0, k: 0, l: .3 }); } });
  }
  function ecrire() {
    const [m, lm] = champ("Quelques mots sur toi", r.mot, { large: true, maxlength: "160", placeholder: "Ce que tu lis, ce que tu cherches" });
    formulaire("Ton profil", null, [lm], async () => { await api("moi", "PATCH", { mot: m.value }); await relire(); return "Enregistré"; }, "Enregistrer");
  }
  /* ce que les autres voient de moi : un geste par titre pour le garder pour soi */
  function trier() {
    const vus = new Set(), de = c => c.serie ? c.genre + "|" + c.serie : "x" + c.id, l = [...r.caches.map(x => ({ x, cache: true })), ...[...r.lit, ...r.finis, ...r.notees].map(c => ({ x: { carte: c } })), ...r.aimees.map(x => ({ x }))].filter(({ x }) => { const k = x.carte ? de(x.carte) : x.cle; return !vus.has(k) && vus.add(k); });
    const d = fenetre("Ce qui se voit", { class: "choix-livre dire-gouts choix-vus" }), n = h("p", { class: "dit" }); let bouge = false;
    const dire = () => { const k = l.filter(y => y.cache).length; n.textContent = k ? `${pluriel(k, "titre")} pour toi seul` : "Touche un titre pour le garder pour toi."; }; dire();
    const carte = y => { const e = h("button", { type: "button", class: "gout", "data-g": genreDe(y.x), "aria-pressed": String(!!y.cache), "aria-label": `Cacher ${nomDe(y.x)}`, onclick: rater(async () => { e.disabled = true; try { await api("communaute/cacher", "PUT", { ...(y.x.carte ? { livre: y.x.carte.id } : { cle: y.x.cle }), oui: !y.cache }); y.cache = !y.cache; bouge = true; e.setAttribute("aria-pressed", String(y.cache)); dire(); } finally { e.disabled = false; } }) },
      h("span", { class: "dos" }, image(faceDe(y.x), nomDe(y.x), false, "petite")), h("i", {}, icone("masquer")), h("span", {}, nomDe(y.x))); return e; };
    d.append(h("header", {}, h("h2", {}, "Ce qui se voit"), n), h("div", { class: "corps" }, l.length ? niveler(h("div", { class: "mur serre" }, l.map(carte))) : h("p", { class: "dit" }, "Rien à montrer pour l'instant.")), h("footer", {}, h("button", { type: "button", class: "bouton", onclick: () => d.close() }, "Terminé")));
    d.addEventListener("close", () => bouge && relire().catch(() => {})); d.showModal();
  }
  /* cinq au plus, dans l'ordre où on les touche */
  function choisir() {
    if (!r.aimees.length) return direSesGouts(() => relire().catch(() => {}));
    let l = r.choisis ? r.preferes.map(x => x.cle) : []; const d = fenetre("Mes préférés", { class: "choix-livre dire-gouts choix-preferes" }), place = niveler(h("div", { class: "mur serre" })), n = h("p", { class: "dit" });
    const cartes = r.aimees.map(x => { const e = h("button", { type: "button", class: "gout", "data-g": genreDe(x), "aria-label": nomDe(x), onclick: () => { if (l.includes(x.cle)) l = l.filter(c => c !== x.cle); else if (l.length < CINQ) l.push(x.cle); else return annoncer("Cinq au plus : retires-en un d'abord", true); dire(); } }, h("span", { class: "dos" }, image(faceDe(x), nomDe(x), false, "petite")), h("i"), h("span", {}, nomDe(x))); e.cle = x.cle; return e; });
    const dire = () => { n.textContent = l.length ? `${l.length} sur ${CINQ}` : "Touche jusqu'à cinq de tes coups de cœur."; for (const e of cartes) { const k = l.indexOf(e.cle); e.setAttribute("aria-pressed", String(k >= 0)); e.children[1].textContent = k >= 0 ? k + 1 : ""; } }; dire();
    place.append(...cartes.sort((a, b) => (l.includes(b.cle) ? 1 : 0) - (l.includes(a.cle) ? 1 : 0)));
    const b = h("button", { type: "button", class: "bouton", onclick: rater(async () => { await api("moi", "PATCH", { vitrine: l }); d.close(); await relire(); }) }, "Enregistrer");
    d.append(h("header", {}, h("h2", {}, "Mes préférés"), n), h("div", { class: "corps" }, place), h("footer", {}, b, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Annuler"))); d.showModal();
  }
  function peindre() {
    peindreTete();
    const bloc = (signe, titre, l, carte) => l.length > 0 && h("section", { class: "groupe" }, h("div", { class: "groupe-tete" }, h("h2", {}, icone(signe), titre), h("span", { class: "nombre" }, String(l.length))), carte(l)), rang = f => l => mur(l.map(x => deChezToi({ ...x, raison: f(x) })));
    const nous = x => [["Toi", x.mienne], [r.nom, x.note]].filter(y => y[1]).map(([n, v]) => h("span", { class: "note-a-deux", title: n }, n === "Toi" ? pastille(moi().nom, "mini") : pastille(r.nom, "mini", r.photo), etoile(v)));
    const l = [listes(), r.lit.length > 0 && enCours(), bloc("foule", "En commun avec toi", r.commun, rang(nous)), bloc("coeur", "Coups de cœur", r.aimees, l => mur(l.map(montree))), bloc("etoile", toi ? "Mes notes" : "Ses notes", r.notees, rang(x => etoile(x.note))),
      bloc("coche", "Terminés", r.finis, l => h("div", {}, r.dos.length > 11 && dosDe(r.dos), rang(x => x.tomes > 1 ? `${x.lus} sur ${x.tomes}` : "")(l)))].filter(Boolean);
    if (l.length < 2 && !r.reserve && !r.lit.length && !r.aimees.length && !r.finis.length) l.push(h("div", { class: "vide" }, h("h2", {}, "Rien à montrer pour l'instant"), h("p", {}, toi ? "Ouvre un livre, il apparaîtra ici." : "Ses prochaines lectures apparaîtront ici.")));
    corps.replaceChildren(...l);
  }
  function enCours() {
    const { p, e: fleches } = piste("lectures"); p.append(...r.lit.map(x => moment(x)));
    return h("section", { class: "a-lire", "aria-label": "En ce moment" }, h("div", { class: "rangee-tete" }, h("h2", {}, h("span", {}, icone("lecture"), "En ce moment")), fleches), p);
  }
  function listes() {
    if (!r.listes.length && !toi) return null; const { p, e: fleches } = piste("bacs listes");
    p.append(...r.listes.map(x => bacListe(x, { mienne: toi })), ...(toi ? [h("div", { class: "bac bac-liste bac-neuf" }, h("button", { type: "button", class: "bac-ouvre", onclick: () => nouvelleListe({}, x => aller({ vue: "liste", sorte: String(x.id) })) }, h("span", { class: "bac-livres", "aria-hidden": "true" }, icone("plus")), h("span", { class: "bac-nom" }, h("b", {}, "Nouvelle liste"))))] : []));
    return h("section", { class: "rangee", "aria-label": toi ? "Mes listes" : "Ses listes" }, h("div", { class: "rangee-tete" }, h("h2", {}, toi ? h("button", { type: "button", onclick: () => aller({ vue: "liste" }) }, icone("signet"), h("span", {}, "Mes listes")) : h("span", {}, icone("signet"), "Ses listes")), fleches), p);
  }
  ecran.revenir = () => relire().catch(() => {});
  if (vu = vues.get(moi().id + " " + qui) || "") { r = JSON.parse(vu); peindre(); }
  try { await relire(); } catch (x) { if (j === S.jeton) { tete.replaceChildren(retour("Communauté")); corps.replaceChildren(h("p", { class: "dit" }, majuscule(x.message))); } }
}
S.vues.profil = () => vueProfil({ qui: moi().id });
