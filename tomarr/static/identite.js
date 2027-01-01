import { h, fil, api, annoncer, majuscule, icone, image, vignette, charger, enVue, fenetre, num, mesure, niveler, asseoir } from "./outils.js";
import { champ, dire, segments } from "./compte.js";

const nomDe = d => d.serie ? `${d.serie}, ${mesure(d.titre).toLowerCase()} ${num(d.numero)}` : d.titre;
/* une recherche qui se remplit au fil des réponses ; la précédente s'arrête dès qu'on en lance une autre */
function recolte(dit, vider, poser) {
  let arret = null;
  const lancer = async chemin => {
    arret?.abort(); const moi = arret = new AbortController(), pannes = []; let n = 0;
    vider(); dire(dit, "Recherche…");
    try {
      for await (const l of fil(chemin, { signal: moi.signal })) for (const x of l) { if (x.panne) pannes.push(x.panne); else if (!x.fini) { poser(x); n++; } }
      if (moi !== arret) return;
      dire(dit, (n ? "" : "Rien trouvé, essaie avec d'autres mots. ") + (pannes.length ? `Pas de réponse ${pannes.map(p => ("de " + p).replace(/^de les /, "des ").replace(/^de le /, "du ")).join(" ni ")}.` : ""));
    } catch (x) { if (x.name !== "AbortError" && moi === arret) dire(dit, majuscule(x.message), "ko"); }
  };
  return { lancer, arreter: () => arret?.abort() };
}

/* ---------- la couverture ---------- */
const attendre = s => new Promise(r => setTimeout(r, s * 1000));
const lireImage = f => new Promise((oui, non) => { const l = new FileReader(); l.onload = () => oui(l.result); l.onerror = () => non(new Error("cette image ne s'ouvre pas dans ton navigateur")); l.readAsDataURL(f); });
/* Grimmory l'écrit parfois jusque dans le fichier du livre : on n'attend pas. S'il n'en veut pas, l'ancienne revient et on dit pourquoi */
async function suivre(d, page, la, avant) {
  for (const s of [2, 3, 5, 10, 20, 30, 60, 120, 300, 600]) {
    await attendre(s); const e = await api(`livre/${d.id}/couverture`).catch(() => null);
    if (!e || e.en_route) continue;
    if (e.souci) { page.montrer(avant); annoncer(`La couverture de ${nomDe(d)} n'a pas changé : ${e.souci}`, true); } else if (e.image !== la) page.montrer(e.image);
    return page.relire();
  }
}
/* la nouvelle se voit tout de suite, l'envoi se fait derrière */
async function habiller(d, page, apercu, envoyer, mot) {
  const avant = d.image; if (apercu) page.montrer(apercu);
  try { const r = await envoyer(); annoncer(mot); page.montrer(r.image); await page.relire(); suivre(d, page, r.image, avant); } catch (x) { page.montrer(avant); annoncer(majuscule(x.message), true); }
}
export function changerCouverture(d, page, serie = false) {
  const audio = d.genre === "audio", chapitre = mesure(d.titre) === "Chapitre", mots = [chapitre ? d.serie : d.serie ? `${d.serie} tome ${num(d.numero)}` : d.titre, d.auteurs[0]].filter(Boolean).join(" ");
  /* une série : ce tome seulement, ou tous les tomes d'un coup dans la même édition */
  const enSerie = d.serie && !chapitre && !audio && d.numero != null; let entiere = !!(serie && enSerie);
  async function habits() {
    r.arreter(); mur.replaceChildren(); dire(dit, "Recherche…");
    try {
      const l = await api(`livre/${d.id}/habits`); if (!entiere) return;
      dire(dit, l.length ? "Tous les tomes prennent la couverture de l'édition que tu choisis." : "Aucune édition complète trouvée pour cette série.");
      mur.append(...l.map(x => h("button", { type: "button", class: "gout", onclick: () => { f.close(); habiller(d, page, vignette(x.image, "petite"), async () => { await api(`livre/${d.id}/habits`, "PUT", { langue: x.langue }); return { image: vignette(x.image, "grande") }; }, "Les tomes changent un par un"); } }, h("span", { class: "dos" }, image(x.image, x.nom, true, "petite")), h("small", {}, `${x.nom}, ${x.n} tome${x.n > 1 ? "s" : ""}${x.n < x.sur ? ` sur ${x.sur}` : ""}`))));
    } catch (x) { if (entiere) dire(dit, majuscule(x.message), "ko"); }
  }
  const quoi = h("p", { class: "dit" }), nommer = () => { quoi.textContent = entiere ? d.serie : nomDe(d) + (chapitre ? ". Tous les chapitres de la série prendront celle que tu choisis." : ""); };
  const f = fenetre("Changer la couverture", { class: "choix-face", autofocus: true, onclose: () => { r.arreter(); f.remove(); } }), dit = h("p", { class: "dit", role: "status" }), mur = niveler(h("div", { class: "mur serre faces" + (audio ? " carres" : "") }));
  const poser = (apercu, envoyer) => { f.close(); habiller(d, page, apercu, envoyer, chapitre ? "Couverture changée, les autres chapitres suivent" : "Couverture changée"); };
  const prendre = (url, mini) => poser(mini, () => api(`livre/${d.id}/couverture`, "PUT", { url }));
  const vues = new Set();
  const r = recolte(dit, () => { mur.replaceChildren(); vues.clear(); }, x => {
    if (vues.has(x.url)) return; vues.add(x.url);
    const i = h("span", { class: "arrive" });
    enVue(i, () => charger(vignette(x.mini, "petite")).then(y => y.naturalWidth < 60 || !audio && y.naturalWidth > y.naturalHeight * 1.15 ? b.remove() : (i.replaceWith(y), asseoir(y)), () => b.remove()));
    const b = h("button", { type: "button", class: "gout", title: x.titre || x.de, "aria-label": `Prendre cette couverture, ${x.titre || x.de}`, onclick: () => prendre(x.url, vignette(x.mini, "petite")) }, h("span", { class: "dos" }, i), h("small", {}, x.titre || (x.l ? `${x.l} × ${x.h}` : x.de)));
    mur.append(b);
  });
  const c = h("input", { class: "champ", type: "search", value: mots, "aria-label": "Chercher une couverture, ou coller l'adresse d'une image", placeholder: "Un titre, ou l'adresse d'une image", autocomplete: "off", enterkeyhint: "search" });
  const choix = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", hidden: true, onchange: async () => { const x = choix.files[0]; choix.value = ""; if (!x) return; try { poser(await lireImage(x), () => deposer(d.id, x)); } catch (y) { dire(dit, majuscule(y.message), "ko"); } } });
  f.append(h("header", {}, h("h2", {}, "Changer la couverture"), quoi,
      enSerie && segments("Ce qui change", [["", "Ce tome"], ["serie", "Toute la série"]], entiere ? "serie" : "", v => { entiere = !!v; nommer(); f.classList.toggle("en-serie", entiere); entiere ? habits() : r.lancer(`livre/${d.id}/couvertures`); }),
      h("form", { class: "cherche-face", onsubmit: e => { e.preventDefault(); const v = c.value.trim(); if (/^https:\/\//.test(v)) prendre(v, v); else if (/^http:/.test(v)) dire(dit, "Il faut une adresse qui commence par https://.", "ko"); else if (v) r.lancer(`livre/${d.id}/couvertures?q=${encodeURIComponent(v)}`); } }, c, h("button", { class: "bouton doux" }, icone("loupe"), "Chercher")), dit),
    h("div", { class: "corps" }, mur),
    h("footer", {}, h("button", { type: "button", class: "bouton doux", onclick: () => choix.click() }, icone("appareil"), "Une image à moi"), choix, h("button", { type: "button", class: "bouton doux", onclick: () => poser(null, () => api(`livre/${d.id}/couverture`, "DELETE")) }, "Celle du fichier"), h("button", { type: "button", class: "lien", onclick: () => f.close() }, "Fermer")));
  nommer(); f.classList.toggle("en-serie", entiere); f.showModal(); entiere ? habits() : r.lancer(`livre/${d.id}/couvertures`);
}
async function deposer(id, fichier) {
  const r = await fetch(`/api/livre/${id}/couverture`, { method: "POST", headers: { "X-Tomarr": "1", "Content-Type": "application/octet-stream" }, body: fichier });
  const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.detail || "l'envoi a échoué"); return j;
}

/* ---------- l'identité ---------- */
export function changerIdentite(d, page) {
  const f = fenetre("Changer l'identification", { class: "choix-livre", onclose: () => { r.arreter(); f.remove(); } }), dessin = ["bd", "manga", "comic", "webtoon"].includes(d.genre);
  const [titre, lt] = champ("Titre", d.serie || d.titre), [auteur, la] = champ("Auteur", d.auteurs[0] || ""), [tome, ln] = champ("Tome", d.numero ?? "", { inputmode: "decimal" }), [isbn, li] = champ("ISBN", "", { inputmode: "numeric", placeholder: "Le plus sûr" });
  const dit = h("p", { class: "dit", role: "status" }), liste = h("div", { class: "propositions" }), pas = h("div", { class: "corps" }), pied = h("footer", {});
  const r = recolte(dit, () => liste.replaceChildren(), x => {
    const faits = [x.serie && x.numero != null && !x.titre.includes(x.serie) && `${x.serie}, tome ${num(x.numero)}`, x.auteurs.slice(0, 2).join(", "), x.editeur, x.date.slice(0, 4)].filter(Boolean).join(", ");
    liste.append(h("button", { type: "button", class: "proposition", onclick: () => verifier(x) }, h("span", { class: "vignette" }, image(x.image, x.titre, true, "petite")), h("span", {}, h("b", { translate: "no" }, x.titre), faits && h("small", {}, faits), h("small", {}, x.isbn ? `ISBN ${x.isbn}, ${x.de}` : x.de)), icone("droite")));
  });
  const chercher = () => { const q = new URLSearchParams(); for (const [k, i] of [["titre", titre], ["auteur", auteur], ["numero", tome], ["isbn", isbn]]) if (i.value.trim()) q.set(k, i.value.trim()); r.lancer(`livre/${d.id}/identites?${q}`); };
  const recherche = h("form", { class: "cherche-livre", onsubmit: e => { e.preventDefault(); chercher(); } }, lt, ln, la, li, h("button", { class: "bouton doux" }, icone("loupe"), "Chercher"));
  function choisir() {
    pas.replaceChildren(recherche, dit, liste); pied.replaceChildren(h("button", { type: "button", class: "bouton doux", onclick: () => f.close() }, "Fermer"));
  }
  /* ce qui va changer, encore modifiable, avec l'ancienne valeur dessous */
  function verifier(x) {
    const avant = { titre: d.titre, serie: d.serie || "", numero: d.numero ?? "", auteurs: d.auteurs.join(", "), editeur: d.editeur, date: d.date, isbn: d.isbn, langue: d.langue, genres: (d.genres || []).join(", ") };
    /* ce que la proposition ignore reste comme avant : une fiche incomplète n'efface rien */
    const apres = { titre: x.titre, serie: x.serie || (x.numero == null && !dessin ? "" : avant.serie), numero: x.numero ?? (x.serie ? "" : dessin ? avant.numero : ""), auteurs: x.auteurs.join(", ") || avant.auteurs, editeur: x.editeur, date: x.date, isbn: x.isbn, langue: x.langue || avant.langue, genres: x.genres.join(", ") || avant.genres };
    const c = {}, l = [["titre", "Titre", true], ["serie", "Série"], ["numero", "Tome"], ["auteurs", "Auteurs", true], ["editeur", "Éditeur"], ["date", "Parution"], ["isbn", "ISBN"], ["langue", "Langue"], ["genres", "Genres", true]].map(([k, n, large]) => { const [i, e] = champ(n, apres[k], { large }, String(avant[k]) !== String(apres[k]) && (avant[k] !== "" ? `Avant : ${avant[k]}` : "Vide avant")); c[k] = i; return e; });
    const resume = h("textarea", { class: "champ", rows: "5" }); resume.value = x.resume || d.resume || "";
    const face = h("input", { type: "checkbox", role: "switch", class: "inter", checked: !!x.image }), avis = h("p", { class: "dit", role: "status" }), b = h("button", { type: "button", class: "bouton", onclick: async () => {
      b.disabled = true; dire(avis, "Grimmory enregistre…");
      const champs = { resume: resume.value.trim(), pages: x.pages }; for (const [k, i] of Object.entries(c)) champs[k] = i.value.trim();
      try { const y = await api(`livre/${d.id}/identite`, "PUT", { jeton: x.jeton, champs, couverture_aussi: !!x.image && face.checked }), avant = d.image; await page.refaire(); annoncer(y.souci || "Identification changée", !!y.souci); f.close(); if (y.en_route) suivre(d, page, y.image, avant); } catch (y) { dire(avis, majuscule(y.message), "ko"); b.disabled = false; }
    } }, "C'est ce livre");
    pas.replaceChildren(h("div", { class: "comparer" }, h("div", { class: "vignette" }, image(x.image, x.titre, true, "grande")), h("div", {}, h("p", { class: "dit" }, `D'après ${x.de === "BnF" ? "la BnF" : x.de}. Corrige ce que tu veux avant d'enregistrer.`), x.image && h("label", { class: "bascule" }, h("span", {}, "Prendre aussi la couverture"), face))),
      h("div", { class: "formulaire" }, l, h("label", { class: "large" }, "Résumé", resume)));
    pied.replaceChildren(b, h("button", { type: "button", class: "bouton doux", onclick: choisir }, icone("gauche"), "Autres livres"), avis); pas.scrollTop = 0; b.focus({ preventScroll: true });
  }
  f.append(h("header", {}, h("h2", {}, "Changer l'identification"), h("p", { class: "dit" }, nomDe(d))), pas, pied);
  choisir(); f.showModal(); chercher();
}
