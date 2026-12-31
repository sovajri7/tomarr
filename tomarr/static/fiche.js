import { LOC } from "./langue.js";
import { S, NOMS, LANGUES, h, api, fil, annoncer, majuscule, taille, num, duree, image, couleur, teindre, teinteDe, jours, pluriel, cadre, aller, retour, fenetre, icone, logo, visage, partout, lire, modere, moi, fixe } from "./outils.js";
import { tetes } from "./demandes.js";
import { demander, famille } from "./demander.js";
import { prevue, etiquetteLangue, bande, pasPourMoi, livre } from "./cartes.js";
import { suivre } from "./telechargements.js";
import { lireBiblio } from "./biblio.js";
import { duo } from "./envies.js";
import { auteur, alentours, autourDe, montrerTout } from "./autour.js";
import { prendreLien } from "./lien.js";
import { deposer } from "./deposer.js";
import { geste, plus as boutonPlus } from "./menu.js";
import { classer } from "./liste.js";

/* pour ceux qui s'occupent des demandes */
const demandePar = l => moi().seul ? "" : h("p", { class: "lu-ici" }, tetes(l), h("span", {}, "Demandé par ", l.flatMap((n, k) => [k && (k === l.length - 1 ? " et " : ", "), h("b", { translate: "no" }, n)].filter(Boolean))));

/* ---------- fiche ---------- */
async function vueFiche(e) {
  if (!e.oeuvre) return S.vues.accueil({});
  let o = e.oeuvre, ailleurs = [], tomes = [], numero = e.numero ?? null, suivis = {}, tousVus = false, vueDe = -1, commences = [], lue = false, choisie = false, suite = null, signatures = false;
  const face = h("div", { class: "face" }), tete = h("div"), actions = h("div", { class: "agir" }), blocTomes = h("section", { class: "bloc", hidden: true }), blocVersions = h("section", { class: "bloc" }), autour = h("div", { class: "autour" });
  const recit = h("div", { class: "recit" });
  const j = cadre("fiche", h("div", { class: "page" }, retour(), h("article", { class: "fiche" }, h("div", { class: "cote" }, face), h("div", { class: "propos" }, tete, actions, recit, blocTomes, blocVersions)), autour)); couleur(o.genre);

  function peindreTete() {
    const t = numero !== null ? tomes.find(t => t.numero === numero) : null;
    const src = t?.image || o.image, toutes = [t?.image, t?.secours, o.image];
    if (face.src !== src || !face.firstChild) { face.src = src; face.replaceChildren(image(toutes, t ? `${o.serie} ${num(numero)}` : o.titre, true, "grande", o.auteurs[0])); }
    face.querySelector(".obi")?.remove(); const b = t ? (t.possede ? bande({ complet: true, possede: 1 }) : t.depose ? bande({ complet: true, depose: 1 }) : t.demande ? bande({ demande: {} }) : null) : bande(o); if (b) face.append(b);
    const faits = [NOMS[o.genre], o.etat, o.est_serie && o.demande?.suivre && "suivie", t?.annee || o.annee, (t?.pages || o.pages) && pluriel(t?.pages || o.pages, "page"), duree(o.duree), o.lecteurs?.length && "lu par " + o.lecteurs.slice(0, 2).join(" et "), o.note && o.avis > 4 && `noté ${num(o.note)} sur 5 par ${o.avis.toLocaleString(LOC)} auditeurs`].filter(Boolean), infos = [["Éditeur", t?.editeur || o.editeur], ["ISBN", t ? t.isbn13 : o.isbn13]].filter(x => x[1]), ouvert = recit.querySelector("details")?.open;
    const texte = t?.resume || o.resume || "", tous = signatures || o.auteurs.length < 7;
    const long = !!recit.querySelector(".resume:not(.court)"), resume = h("p", { class: "resume" + (long ? "" : " court") }, texte);
    const plus = h("button", { type: "button", class: "lien", hidden: !long, onclick: () => { resume.classList.toggle("court"); plus.textContent = resume.classList.contains("court") ? "Lire la suite" : "Réduire"; } }, long ? "Réduire" : "Lire la suite");
    const seul = !o.est_serie && o.serie && o.numero != null && o.genre !== "audio";  // un tome porte le nom de sa série, comme quand on y arrive par elle
    const sur = seul ? `Tome ${num(o.numero)}${/tome \d+$/i.test(o.titre) || o.titre === o.serie ? "" : " : " + o.titre}` : !o.est_serie && o.serie ? `${o.serie}${o.numero != null ? ", tome " + num(o.numero) : ""}` : t ? `Tome ${num(numero)}${t.titre ? " : " + t.titre : ""}` : null;
    tete.replaceChildren(h("h1", { translate: "no" }, seul ? o.serie : o.titre), h("p", { class: "auteurs" }, sur, sur && o.auteurs.length ? ", par " : null, (tous ? o.auteurs : o.auteurs.slice(0, 5)).map((a, i, l) => [i > 0 && " ", auteur(a, { genre: o.genre, ref: o.refs?.[a], photo: i < 3 && !o.libre }, i < 3 && !o.libre && modere() && cloche(a), (o.libre || i > 2) && i < l.length - 1 && ",")]),
      !tous && [" ", h("button", { type: "button", class: "lien", onclick: () => { signatures = true; peindreTete(); } }, `et ${o.auteurs.length - 5} autres`)]),
      h("p", { class: "faits" }, etiquetteLangue(o.langue), faits.join(", ")), o.demande?.qui?.length ? demandePar(o.demande.qui) : "");
    recit.replaceChildren(...(texte ? [resume, plus] : []), ...(infos.length ? [h("details", { class: "pli", open: !!ouvert }, h("summary", {}, "Détails"), h("dl", { class: "infos" }, infos.map(([a, b]) => [h("dt", {}, a), h("dd", {}, b)])))] : []));
    requestAnimationFrame(() => { plus.hidden = !long && resume.scrollHeight <= resume.clientHeight + 4; });
  }
  function cloche(a) {
    const id = suivis[a], nom = id ? `Ne plus suivre ${a}` : `Suivre ${a} : ses prochains titres seront demandés`;
    const b = h("button", { type: "button", class: "cloche", title: nom, "aria-label": nom, "aria-pressed": String(!!id), onclick: async () => {
      b.disabled = true;
      try { if (id) await api("auteurs/" + id, "DELETE"); else await api("auteurs", "POST", { nom: a, famille: famille(o.genre), ref: o.refs?.[a] ?? null }); annoncer(id ? `Tu ne suis plus ${a}` : `${a} : ses prochains titres seront demandés`); await relire(); } catch (x) { annoncer(majuscule(x.message), true); b.disabled = false; }
    } }, icone("cloche"));
    return b;
  }
  function peindreActions() {
    if (o.libre) return;
    const demande = o.demande, serie = o.est_serie && o.genre !== "audio";
    const ouvrir = () => demander(o, { numero: serie ? numero : null, tomes: serie && lue ? tomes : null, apres: relire });
    const suivre = async () => {
      if (demande?.id && modere()) await api("demandes/" + demande.id, "PATCH", { suivre: !demande.suivre });
      else await api("demandes", "POST", { oeuvre: o, choix: "futurs", suivre: true });
      annoncer(demande?.suivre ? "Série non suivie" : "Série suivie : chaque nouveau tome sera demandé"); await relire();
    };
    const eu = serie && numero !== null && tomes.find(t => t.numero === numero), tenu = eu && (eu.possede || eu.depose);
    const dire = complet => async () => {
      await api("complet", "POST", { oeuvre: o, complet });
      annoncer(complet ? "Noté : tu as tout" : "Noté : il t'en manque");
      partout(e => { if (e.o?.id === o.id) { e.o.complet = !!complet; e.maj(); } }); await relire();
    };
    const manquent = tomes.filter(t => !t.possede && !t.depose), attendu = demande?.accord || (serie && numero !== null ? eu?.demande : serie && tomes.length ? manquent.length > 0 && manquent.every(t => t.demande) : demande?.attend);
    const principal = o.complet || tenu || o.source === "MangaDex" ? null  // la bande autour de la couverture le dit déjà
      : attendu ? h("button", { type: "button", class: "bouton doux plein", onclick: ouvrir }, icone("coche"), demande?.accord ? "En attente d'accord" : !serie ? "Déjà demandé" : numero !== null ? `Tome ${num(numero)} demandé` : o.possede ? "Tout est demandé" : "Série demandée")
      : h("button", { type: "button", class: "bouton", onclick: ouvrir }, icone("plus"), serie && numero !== null ? `Demander le tome ${num(numero)}` : serie ? (o.possede ? "Demander ce qui manque" : "Demander la série") : "Demander ce livre");
    const rangs = tomes.filter(t => t.lire), entame = commences.find(x => rangs.some(t => t.lire === x.lire)), aLire = serie ? (numero !== null ? eu : rangs.find(t => t.lire === entame?.lire) || rangs[0]) : o, ou = aLire?.lire;
    const lecture = ou && h("button", { type: "button", class: "bouton", onclick: () => lire(ou, o.genre) }, icone(o.genre === "audio" ? "ecouter" : "lecture"), !serie ? (o.genre === "audio" ? "Écouter" : "Lire") : numero !== null ? `Lire le tome ${num(numero)}` : `${entame ? "Reprendre" : "Lire"} le tome ${num(aLire.numero)}`);
    if (lecture) principal?.classList.add("doux", "plein");
    /* les sites officiels : en vue tant que l'œuvre n'est pas là, rangés ensuite */
    const sites = ailleurs.filter((x, i) => ailleurs.findIndex(y => y.site === x.site) === i).slice(0, 2).map(x => ({ signe: "lecture", nom: `${x.gratuit ? "Lire gratuitement" : "Lire"} sur ${x.site}${x.langue === "en" && S.etat.livres !== "en" ? ", en anglais" : ""}`, detail: x.site === "MANGA Plus" ? "Les premiers et les derniers chapitres, par l'éditeur" : "Le site officiel", href: x.url })), chez = lecture || o.complet || tenu ? [] : sites;
    actions.replaceChildren(...[lecture, principal, ...chez.map((x, i) => h("a", { class: "bouton" + (i || o.source !== "MangaDex" ? " doux plein" : ""), href: x.href, target: "_blank", rel: "noopener noreferrer", title: x.detail }, icone("lecture"), x.nom)), duo({ o }, () => j === S.jeton && peindreActions()),
      serie && !(o.complet && o.etat === "Terminée") && (modere() || !demande?.suivre) && geste(demande?.suivre ? "coche" : "cloche", demande?.suivre ? "Suivie" : "Suivre", async ev => { const b = ev.currentTarget; b.disabled = true; try { await suivre(); } catch (x) { annoncer(majuscule(x.message), true); } b.disabled = false; }, { actif: !!demande?.suivre, titre: demande?.suivre ? "Ne plus suivre la série" : "Chaque nouveau tome sera demandé" }),
      boutonPlus(serie ? o.serie || o.titre : o.titre, () => [
        ou && { signe: "collection", nom: "Voir dans la bibliothèque", f: async () => { const x = (await lireBiblio()).par.get(ou); x?.s ? aller({ vue: "serie", dessin: x.s.dessin, nom: x.s.cle }) : aller({ vue: "livre", id: ou }); } },
        ...(chez.length ? [] : sites),
        { signe: "listes", nom: "Ajouter à une liste", f: () => classer({ o }, serie ? o.serie || o.titre : o.titre) },
        modere() && acquis(o, tomes, numero) && { signe: "loupe", nom: "Chercher une autre version", detail: "Une meilleure image, une autre langue", f: () => { versions(blocVersions, () => ({ o, tomes, numero }), j, "", false, true); blocVersions.scrollIntoView({ behavior: "smooth", block: "start" }); } },
        !modere() ? null : o.complet ? { signe: "croix", nom: serie ? "Il m'en manque" : "Je ne l'ai pas", f: dire(o.choisi === true ? null : false) } : { signe: "coche", nom: serie ? "J'ai déjà tout" : "Je l'ai déjà", detail: "Tomarr ne le cherchera plus", f: dire(true) },
        !(o.possede || o.complet || demande) && { signe: "masquer", nom: "Ne plus me proposer", f: async () => { await pasPourMoi(o); await relire(); } }])].filter(Boolean));
  }
  function completer() { if (numero !== null && o.est_serie && (lue || tomes.length) && !tomes.some(t => t.numero === numero)) tomes = [...tomes, { numero, titre: "", isbn13: null, image: null, resume: "", possede: false }].sort((a, b) => a.numero - b.numero); }
  /* la BnF a fini de répondre : le nom français, les tomes, l'éditeur. Ce que tu as fait entre-temps reste comme tu l'as laissé */
  function finir(x, avant) {
    for (const k of ["demande", "complet", "choisi", "possede", "depose", "reste", "aime", "liste"]) if (o[k] !== avant[k]) x.oeuvre[k] = o[k];
    o = x.oeuvre; if (lecture === avant.lecture) { suivis = x.auteurs; if (x.tomes.length >= tomes.length) tomes = x.tomes; } if (x.numero != null && numero === null && !choisie) numero = x.numero;
    lue = true; completer(); peindreTete(); peindreActions(); peindreTomes(true);
  }
  let lecture = 0; const etat = () => JSON.stringify([o.demande, o.complet, o.choisi, o.possede, o.depose, o.aime, o.liste, suivis, tomes.map(t => [t.numero, t.possede, t.depose, t.demande, t.lire])]);
  async function relire(calme) {
    calme = calme === true; const n = ++lecture, x = await api("fiche", "POST", { oeuvre: o });
    if (j !== S.jeton || n !== lecture) return; const avant = etat();  // une réponse partie avant ton clic ne le connaît pas
    for (const k of ["demande", "complet", "choisi", "possede", "depose", "reste"]) o[k] = x.oeuvre[k]; if (calme) for (const k of ["aime", "liste"]) o[k] = x.oeuvre[k]; suivis = x.auteurs; if (x.tomes.length) tomes = x.tomes;
    if (calme && avant === etat()) return;
    peindreTete(); peindreActions(); peindreTomes(true);
  }
  function peindreTomes(garder) {
    const attend = !lue && !tomes.length && o.genre !== "audio"; blocTomes.hidden = !(o.est_serie && (tomes.length || attend));
    if (blocTomes.hidden) return;
    if (attend) return blocTomes.replaceChildren(h("div", { class: "bloc-tete" }, h("h2", {}, o.chapitres ? "Chapitres" : "Tomes"), h("span", { class: "dit" }, "Lecture…")), h("div", { class: "tomes", "aria-hidden": "true" }, Array.from({ length: Math.min(o.total || 7, 14) }, () => h("span", { class: "tome creux" }, h("span", { class: "dos creuse" }), h("b", {}, "\u00a0")))));
    const possedes = tomes.filter(t => t.possede).length, poses = tomes.filter(t => t.depose).length, voulus = tomes.filter(t => t.demande).length;
    const manquent = tomes.length - possedes - poses, { debut, fin, court } = autourDe(blocTomes, tomes.length, numero !== null ? tomes.findIndex(t => t.numero === numero) : possedes ? tomes.findIndex(t => !t.possede && !t.depose) : 0, tousVus, { dernier: garder ? vueDe : -1 }); vueDe = court ? debut : -1;
    const rang = h("div", { class: "tomes" + (possedes + poses && manquent ? " partiel" : "") }, tomes.slice(debut, fin).map(t => h("button", { type: "button", class: "tome" + (t.possede || t.depose ? " eu" : t.demande ? " voulu" : ""), "aria-pressed": String(t.numero === numero), "aria-label": `${o.chapitres ? "Chapitre" : "Tome"} ${num(t.numero)}${t.titre ? ", " + t.titre : ""}${t.possede ? ", déjà dans ta bibliothèque" : t.depose ? ", dans le bookdrop" : t.demande ? ", demandé" : ""}`, title: t.titre || null, onclick: () => choisir(t.numero === numero ? null : t.numero) },
      h("span", { class: "dos" }, image([t.image, t.secours], num(t.numero))), h("b", {}, num(t.numero)))));
    blocTomes.replaceChildren(h("div", { class: "bloc-tete" }, h("h2", {}, pluriel(tomes.length, o.chapitres ? "chapitre" : "tome")), h("span", { class: "dit" }, [possedes && (manquent || poses ? `${possedes} dans ta bibliothèque` : "tous dans ta bibliothèque"), poses && `${poses} en rangement`, possedes && manquent && `${manquent} qui ${manquent > 1 ? "manquent" : "manque"}`, voulus && (voulus === manquent && possedes ? (voulus > 1 ? "déjà demandés" : "déjà demandé") : pluriel(voulus, "demandé"))].filter(Boolean).join(", ")),
      numero !== null && h("button", { type: "button", class: "lien", onclick: () => choisir(null) }, "Revenir à toute la série")), rang, ...(court ? [montrerTout(o.chapitres ? `Montrer les ${tomes.length} chapitres` : `Montrer les ${tomes.length} tomes`, () => { tousVus = true; peindreTomes(true); })] : []));
  }
  function choisir(n) { numero = n; choisie = true; history.replaceState({ ...history.state, numero }, ""); peindreTete(); peindreActions(); peindreTomes(true); versions(blocVersions, () => ({ o, tomes, numero }), j); }

  teinteDe(o.image).then(c => { if (c && j === S.jeton) teindre(c); });
  peindreTete(); peindreActions(); if (!o.libre) peindreTomes();
  if (/^(anilist|mangadex):/.test(o.id || "")) api("liens?id=" + encodeURIComponent(o.id)).then(l => { ailleurs = l; if (l.length && j === S.jeton) peindreActions(); }).catch(() => {});
  api("reprendre").then(l => { if (j === S.jeton && l.length) { commences = l; peindreActions(); } }).catch(() => {});
  if (modere()) blocVersions.append(h("p", { class: "avancee" }, "Lecture de la fiche…"));
  if (!o.libre) {
    try {
      const demandee = o, r = await (prevue(o) || api("fiche", "POST", { oeuvre: o, rapide: true }));
      if (j !== S.jeton) return;
      o = r.oeuvre; suivis = r.auteurs; if (r.tomes.length >= tomes.length) tomes = r.tomes; if (r.numero != null) numero = r.numero;  // ouvert sur un seul tome : ses voisins sont là aussi
      lue = !r.partiel; completer();
      if (r.partiel) { const avant = { ...o, lecture }; suite = api("fiche", "POST", { oeuvre: demandee }).then(x => { if (j === S.jeton) finir(x, avant); }).catch(() => { lue = true; if (j === S.jeton) peindreTomes(true); }); }
    } catch (x) { if (j !== S.jeton) return; lue = true; annoncer(x.message, true); }
    peindreTete(); peindreActions(); peindreTomes();
  }
  if (!o.libre) alentours(autour, o);
  /* de retour ici, la page est celle qu'on a quittée : seul ce qui a pu changer se relit, et une recherche interrompue reprend */
  S.ecran.pret = true; S.ecran.revenir = () => { if (!o.libre) { const muette = !lue; lue = true; relire(!muette).catch(() => {}); } if (!blocVersions.finie) versions(blocVersions, () => ({ o, tomes, numero }), j); };
  if (suite && !tomes.length) { await suite; if (j !== S.jeton) return; }  // le nom sous lequel la chercher n'est pas encore connu
  versions(blocVersions, () => ({ o, tomes, numero }), j);
}

/* ---------- versions trouvées ---------- */
const COURT = 6;
/* déjà chez soi : on ne cherche d'autres versions que sur demande */
const acquis = (o, tomes, numero) => { const t = numero !== null && tomes.find(t => t.numero === numero); return !o.libre && !!(t ? t.possede || t.depose : o.complet); };
/* `finie` : la recherche est allée au bout. Interrompue parce qu'on a quitté la page, elle reprendra au retour */
async function versions(bloc, ...x) { bloc.finie = true; if (await chercherVersions(bloc, ...x) === false) bloc.finie = false; }
async function chercherVersions(bloc, contexte, j, texte = "", tout = false, force = false) {
  if (!modere()) return;  // choisir une version, c'est l'affaire de ceux qui tiennent la maison
  const { o, tomes, numero } = contexte();
  const tour = bloc.tour = (bloc.tour || 0) + 1;
  const vivant = () => j === S.jeton && bloc.tour === tour;
  if (acquis(o, tomes, numero) && !force) return bloc.replaceChildren();
  const quoi = numero !== null && o.est_serie ? `Tome ${num(numero)}` : o.est_serie ? "Toute la série" : "Versions trouvées";
  if (!S.etat.indexeurs) return bloc.replaceChildren(h("h2", {}, quoi), h("p", { class: "avancee" }, "Ajoute Jackett, Prowlarr ou Nyaa pour voir ce qui est disponible."),
    h("p", { style: "margin-top:12px" }, h("button", { type: "button", class: "bouton", onclick: () => aller({ vue: "reglages", partie: "sources" }) }, "Ajouter une source")));
  const champ = h("input", { class: "champ", value: texte, "aria-label": "Texte envoyé aux indexeurs", spellcheck: "false" }), toutes = h("input", { type: "checkbox", checked: tout });
  const avancee = h("p", { class: "avancee", role: "status" }, "Recherche sur tes sources…"), liste = h("ul", { class: "liste" }), suite = h("div");
  /* chercher autrement : d'autres mots, un lien ou un fichier à soi. Replié tant que la recherche trouve */
  const autrement = h("div", { class: "autrement", hidden: !texte && !tout }, h("form", { class: "requete", onsubmit: e => { e.preventDefault(); versions(bloc, contexte, j, champ.value, toutes.checked, true); } }, champ, h("button", { class: "bouton doux" }, "Chercher"), h("label", {}, toutes, "Toutes les catégories")),
    h("div", { class: "moi-meme" }, h("button", { type: "button", class: "lien", onclick: () => prendreLien({ oeuvre: o, numero }) }, "J'ai un lien"), h("button", { type: "button", class: "lien", onclick: () => deposer({ oeuvre: o, numero }) }, "J'ai le fichier")));
  const deplier = oui => { autrement.hidden = !oui; replier.setAttribute("aria-expanded", String(oui)); }, replier = h("button", { type: "button", class: "lien", "aria-expanded": String(!autrement.hidden), onclick: () => deplier(autrement.hidden) }, "Chercher autrement");
  fixe(() => bloc.replaceChildren(h("div", { class: "bloc-tete" }, h("h2", {}, quoi), avancee, replier), autrement, h("div", { class: "panneau" }, liste), suite));
  const l = [], pannes = [], total = { n: null }, connus = tomes.map(t => t.numero), eus = new Set(tomes.filter(t => t.possede || t.depose).map(t => t.numero));
  const serie = o.est_serie && numero === null, FORMATS = { fr: "Français", multi: "Multi", en: "Anglais", autre: "Autre langue", "?": "Non précisée" };
  let faits = 0, montrer = false, fini = false, entier = false, encore = false, affiner = false;
  const f = { tri: localStorage.getItem("tomarr-tri") || "choix", contenu: "", langue: "", format: "", site: "", mini: "" };
  const etendue = v => { const t = v.tomes || v.chapitres; return t && t[1] > t[0] ? Array.from({ length: Math.min(3000, t[1] - t[0] + 1) }, (_, i) => t[0] + i) : t ? [t[0]] : []; };
  for (const c of Object.keys(f)) if (c !== "tri") f[c] = "";
  function qualifier(v) {  /* ce que la version apporte par rapport aux tomes connus */
    const e = new Set(etendue(v)), dedans = connus.filter(n => e.has(n));
    v.nombre = e.size; v.connus = dedans.length;
    v.complete = v.tomes && connus.length > 1 ? dedans.length === connus.length : v.integrale && !v.tomes;
    v.neufs = connus.length ? dedans.filter(n => !eus.has(n)).length : e.size;
    v.quoi = v.complete ? "integrale" : e.size > 1 || v.integrale ? "pack" : "seul";
  }
  const TRIS = { choix: ["Meilleur choix", (a, b) => b.correspond - a.correspond || b.note - a.note], sources: ["Plus de seeds", (a, b) => (b.direct ? 1e6 : b.sources ?? -1) - (a.direct ? 1e6 : a.sources ?? -1)], tomes: ["Plus de tomes", (a, b) => b.nombre - a.nombre || b.note - a.note],
    recent: ["Plus récent", (a, b) => (b.date || 0) - (a.date || 0)], petit: ["Plus léger", (a, b) => (a.taille || 1e15) - (b.taille || 1e15)], gros: ["Plus gros", (a, b) => (b.taille || 0) - (a.taille || 0)] };
  if (!TRIS[f.tri] || !serie && f.tri === "tomes") f.tri = "choix";
  const barre = h("div", { class: "filtres", role: "group", "aria-label": "Trier et filtrer", hidden: true });
  liste.parentNode.before(barre);
  const garde = { contenu: v => f.contenu === "manque" ? v.neufs > 0 : v.quoi === f.contenu || f.contenu === "pack" && v.quoi === "integrale", langue: v => (v.langue || "?") === f.langue, format: v => v.formats.includes(f.format), site: v => v.indexeur === f.site, mini: v => v.direct || (v.sources ?? 0) >= +f.mini };
  function choixDe(nom, cle, options) {
    const s = h("select", { class: "champ" + (cle !== "tri" && f[cle] ? " actif" : ""), "aria-label": nom, onchange: e => { f[cle] = e.target.value; if (cle === "tri") localStorage.setItem("tomarr-tri", f.tri); peindre(); barre.querySelector(`[aria-label="${nom}"]`)?.focus(); } }, options.map(([v, n]) => h("option", { value: v, selected: String(f[cle]) === String(v) }, n)));
    return s;
  }
  function peindreBarre(base) {
    const compter = g => { const m = new Map(); for (const v of base) for (const x of g(v)) m.set(x, (m.get(x) || 0) + 1); return [...m].sort((a, b) => b[1] - a[1]); };
    barre.hidden = base.length < 2;
    if (barre.hidden || barre.contains(document.activeElement) && !fini) return;
    const actif = Object.keys(garde).some(c => f[c]);
    const filtrer = h("button", { type: "button", class: "bouton doux filtrer", "aria-expanded": String(affiner || actif), hidden: actif, onclick: () => { affiner = !affiner; peindreBarre(base); barre.querySelector(".filtrer")?.focus(); } }, icone("filtre"), "Filtrer");
    barre.replaceChildren(choixDe("Trier", "tri", Object.entries(TRIS).filter(([k]) => serie || k !== "tomes").map(([k, [n]]) => [k, n])),
      filtrer, ...(affiner || actif ? [...(o.est_serie ? [choixDe("Contenu", "contenu", [["", "Tous les contenus"], ["integrale", `Intégrales (${base.filter(v => v.quoi === "integrale").length})`], ["pack", `Plusieurs tomes (${base.filter(v => v.quoi !== "seul").length})`], ["seul", `Un seul tome (${base.filter(v => v.quoi === "seul").length})`], ...(eus.size && serie ? [["manque", `Avec ce qui me manque (${base.filter(v => v.neufs > 0).length})`]] : [])])] : []),
      choixDe("Langue", "langue", [["", "Toutes les langues"], ...compter(v => [v.langue || "?"]).map(([k, n]) => [k, `${FORMATS[k]} (${n})`])]),
      choixDe("Format", "format", [["", "Tous les formats"], ...compter(v => v.formats).map(([k, n]) => [k, `${k.toUpperCase()} (${n})`])]),
      choixDe("Site", "site", [["", "Tous les sites"], ...compter(v => [v.indexeur]).map(([k, n]) => [k, `${k} (${n})`])]),
      choixDe("Seeds", "mini", [["", "Peu importe"], ["1", "Au moins 1 seed"], ["5", "Au moins 5"], ["20", "Au moins 20"], ["50", "Au moins 50"]]),
      ...(actif ? [h("button", { type: "button", class: "lien", onclick: () => { for (const c of Object.keys(garde)) f[c] = ""; peindre(); } }, "Effacer les filtres")] : [])] : []));
  }
  const peindre = () => fixe(dessiner);  // la liste grandit sans pousser ce que l'on regarde plus bas
  function dessiner() {
    const trier = x => [...x].sort((a, b) => TRIS[f.tri][1](a, b) || b.note - a.note), bons = l.filter(v => v.correspond), proches = bons.some(v => v.sources !== 0) ? [] : l.filter(v => !v.correspond && v.doute), autres = l.filter(v => !v.correspond && !proches.includes(v)), vus = montrer ? l : [...bons, ...proches];
    peindreBarre(vus);
    const passe = vus.filter(v => Object.entries(garde).every(([c, g]) => !f[c] || g(v)));
    const court = !entier && passe.length > COURT + 2;  // les meilleures suffisent, la suite est à un clic
    liste.replaceChildren(...trier(passe).slice(0, court ? COURT : 150).map(v => ligne(v, o, tomes, numero)));
    if (fini && vus.length && !passe.length) liste.replaceChildren(h("li", { class: "dit", style: "padding:14px 0" }, "Aucune version ne passe ces filtres."));
    suite.replaceChildren(...(court ? [h("button", { type: "button", class: "lien", onclick: () => { entier = true; peindre(); } }, `Montrer les ${passe.length} versions`)] : []), ...(autres.length && !montrer ? [h("button", { type: "button", class: "lien", onclick: () => { montrer = true; peindre(); } }, `Voir ${autres.length} autre${autres.length > 1 ? "s" : ""} résultat${autres.length > 1 ? "s" : ""}, moins proche${autres.length > 1 ? "s" : ""}`)] : []));
    const p = pannes.length ? ` Sans réponse : ${pannes.map(x => `${x.nom} (${x.erreur})`).join(", ")}.` : "";
    const entieres = bons.filter(v => v.quoi === "integrale").length;
    avancee.textContent = !fini && encore && faits >= (total.n ?? 1e9) ? "Je cherche aussi sous ses autres noms…" : !fini ? `${faits} site${faits > 1 ? "s" : ""} sur ${total.n ?? "…"} ${faits > 1 ? "ont" : "a"} répondu.` : (passe.length < vus.length && passe.length ? `${passe.length} versions sur ${vus.length}.` : bons.length ? `${bons.length} version${bons.length > 1 ? "s" : ""} correspond${bons.length > 1 ? "ent" : ""}${serie && entieres ? `, dont ${pluriel(entieres, "intégrale")}` : ""}.` : proches.length ? "Rien sous ce titre exact, mais ceci s'en approche." : l.length ? "Rien ne correspond vraiment. Regarde les autres résultats, ou raccourcis le texte." : "Aucun résultat. Raccourcis le texte, ou essaie toutes les catégories.") + p;
  }
  try {
    for await (const lignes of fil("versions", { corps: { oeuvre: o, numero, texte, tout, sous_titre: o.est_serie && numero !== null ? tomes.find(t => t.numero === numero)?.titre || "" : "" } })) {
      if (!vivant()) return bloc.tour !== tour;
      for (const m of lignes) {
        if (m.type === "texte") champ.value = m.texte;
        else if (m.type === "debut") total.n = m.total;
        else if (m.type === "relais") encore = true;
        else if (m.type === "indexeur") { if (m.erreur) pannes.push(m); if (!m.suite) faits++; m.versions.forEach(qualifier); l.push(...m.versions); }
      }
      peindre();
    }
    fini = true; peindre(); if (!l.some(v => v.correspond || v.doute)) deplier(true);  // rien trouvé : de quoi chercher autrement est là
  } catch (x) { if (!vivant()) return bloc.tour !== tour; avancee.textContent = x.message; }
}
function ligne(v, o, tomes, numero) {
  const p = [];
  const t = v.tomes || v.chapitres, mot = v.tomes ? "T" : "Ch. ";
  if (v.complete) p.push([t ? `Intégrale, ${mot}${num(t[0])} à ${num(t[1])}` : "Intégrale annoncée", "bon"]);
  else if (t) p.push([t[0] === t[1] ? mot + num(t[0]) : `${mot}${num(t[0])} à ${num(t[1])}`, v.tome === "autre" ? "non" : numero !== null || t[0] !== t[1] ? "bon" : ""]);
  else if (v.integrale) p.push(["Intégrale", "bon"]);
  if (v.doute && !v.correspond) p.push([majuscule(v.doute.dit), "langue"]);
  if (v.langue) p.push([v.langue === "multi" ? "Multi" : LANGUES[v.langue], v.langue === "multi" ? "" : v.langue === (S.etat.livres || "fr") ? "bon" : "langue"]);
  if (v.direct) p.push(["Téléchargement direct", "bon"]);
  for (const f of v.formats.slice(0, 3)) p.push([f.toUpperCase(), ""]);
  const pack = v.tome === "pack" && (!v.direct || v.en_ligne);
  const prendre = async (b, fichiers) => {
    b.disabled = true; const avant = b.textContent; b.textContent = "Envoi…";
    try {
      const r = await api("telecharger", "POST", { version: v.id, oeuvre: o, tomes, numero, fichiers: fichiers ?? null });
      b.textContent = "Ajouté"; annoncer(r.neuf ? "Téléchargement lancé" : "Déjà dans qBittorrent, je m'en sers"); suivre(true); return true;
    } catch (x) { b.disabled = false; b.textContent = avant; annoncer(majuscule(x.message), true); return false; }
  };
  const principal = pack ? h("button", { type: "button", class: "bouton", onclick: e => contenu(v, o, numero, prendre, e.currentTarget) }, "Choisir") : h("button", { type: "button", class: "bouton", onclick: e => prendre(e.currentTarget) }, "Télécharger");
  return h("li", { class: "version" + (v.correspond ? "" : " loin") }, h("div", { class: "titre" }, v.page ? h("a", { href: v.page, target: "_blank", rel: "noreferrer noopener" }, v.titre) : v.titre),
    h("div", { class: "detail" }, p.map(([a, c]) => h("span", { class: "puce " + c }, a)), v.tomes && !v.complete && v.quoi === "pack" && o.est_serie && tomes.length > 1 && h("span", {}, v.connus < v.nombre ? `${v.nombre} tomes` : `${v.nombre} tomes sur ${tomes.length}`), (!v.direct || v.taille) && h("span", {}, taille(v.taille) + (v.nombre > 1 && v.taille ? `, ${taille(v.taille / v.nombre)} par tome` : "")), v.sources !== null && h("span", { class: "sources-" + Math.min(1, v.sources) }, v.sources ? `${v.sources} seed${v.sources > 1 ? "s" : ""}` : "aucun seed"), h("span", { class: "site-nom" }, logo(v.logo, v.indexeur), v.indexeur), v.date && h("span", {}, jours(v.date))),
    h("div", { class: "actions" }, !pack && !v.direct && h("button", { type: "button", class: "bouton doux", onclick: e => contenu(v, o, numero, prendre, e.currentTarget) }, "Contenu"), principal));
}
async function contenu(v, o, numero, prendre, bouton) {
  const avant = bouton.textContent; bouton.disabled = true; bouton.textContent = "Lecture…";
  let r;
  try { r = await api(`versions/${v.id}/contenu?serie=${encodeURIComponent(o.serie || "")}`); }
  catch (x) { annoncer(majuscule(x.message), true); return; }
  finally { bouton.disabled = false; bouton.textContent = avant; }
  const d = fenetre("Contenu du téléchargement");
  const fermer = h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer");
  if (!r.fichiers) {
    const b = h("button", { type: "button", class: "bouton", onclick: async () => { if (await prendre(b)) d.close(); } }, "Tout télécharger");
    d.append(h("header", {}, h("h2", {}, v.titre)), h("div", { class: "corps" }, h("p", {}, "Les fichiers ne seront visibles qu'une fois le téléchargement lancé.")), h("footer", {}, b, fermer));
  } else {
    const bons = r.fichiers.filter(f => /\.(cbz|cbr|cb7|zip|rar|7z|epub|pdf|mobi|azw3?|fb2|m4b|m4a|mp3|flac|ogg|opus|aac|wav|wma|jpe?g|png|webp)$/i.test(f.nom));
    const vus = (bons.length ? bons : r.fichiers).sort((a, b) => a.nom.localeCompare(b.nom, "fr", { numeric: true }));
    const vise = numero !== null && vus.some(f => f.numero === numero);
    const cases = vus.map(f => h("input", { type: "checkbox", checked: !vise || f.numero === numero, onchange: compter }));
    const b = h("button", { type: "button", class: "bouton", onclick: async () => {
      const choix = vus.filter((_, i) => cases[i].checked).map(f => f.index);
      if (await prendre(b, choix.length === r.fichiers.length ? null : choix)) d.close();
    } });
    const inverser = h("button", { type: "button", class: "bouton doux", onclick: () => { const t = cases.every(c => c.checked); cases.forEach(c => c.checked = !t); compter(); } });
    function compter() {
      const n = cases.filter(c => c.checked).length, t = vus.reduce((s, f, i) => s + (cases[i].checked ? f.taille : 0), 0);
      b.disabled = !n; b.textContent = n ? `Télécharger ${n} fichier${n > 1 ? "s" : ""}${t ? ", " + taille(t) : ""}` : "Coche au moins un fichier"; inverser.textContent = n === cases.length ? "Tout décocher" : "Tout cocher";
    }
    compter();
    d.append(h("header", {}, h("h2", {}, r.nom)), h("div", { class: "corps" }, vus.map((f, i) => h("label", { class: "fichier" }, cases[i], h("span", {}, f.nom.split("/").slice(f.nom.includes("/") ? 1 : 0).join(" / ")), h("span", {}, f.taille ? taille(f.taille) : f.titre || "")))), h("footer", {}, b, inverser, fermer));
  }
  d.showModal();
  d.querySelector(".corps input:checked")?.scrollIntoView({ block: "center" });
}
S.vues.fiche = vueFiche;
