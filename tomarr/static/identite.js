import { h, fil, api, annoncer, majuscule, icone, image, vignette, fenetre, num, pluriel, mesure } from "./outils.js";
import { champ, dire } from "./compte.js";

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
export function changerCouverture(d, fini) {
  const audio = d.genre === "audio", chapitre = mesure(d.titre) === "Chapitre", mots = [chapitre ? d.serie : d.serie ? `${d.serie} tome ${num(d.numero)}` : d.titre, d.auteurs[0]].filter(Boolean).join(" ");
  const f = fenetre("Changer la couverture", { class: "choix-face", onclose: () => { r.arreter(); f.remove(); } }), dit = h("p", { class: "dit", role: "status" }), mur = h("div", { class: "faces" + (audio ? " carrees" : "") });
  let occupe = false;
  const poser = async (b, envoyer) => {
    if (occupe) return; occupe = true; b?.classList.add("pose"); dire(dit, "Grimmory change la couverture…");
    try { await envoyer(); await fini(); annoncer(chapitre ? "Couverture changée, les autres chapitres suivent" : "Couverture changée"); f.close(); } catch (x) { dire(dit, majuscule(x.message), "ko"); b?.classList.remove("pose"); }
    occupe = false;
  };
  const prendre = (url, b) => poser(b, () => api(`livre/${d.id}/couverture`, "PUT", { url }));
  const vues = new Set();
  const r = recolte(dit, () => { mur.replaceChildren(); vues.clear(); }, x => {
    if (vues.has(x.url)) return; vues.add(x.url);
    const i = h("img", { alt: "", loading: "lazy", decoding: "async", referrerpolicy: "no-referrer", src: vignette(x.mini, "petite"), onerror: () => b.remove(), onload: () => { if (i.naturalWidth < 60 || !audio && i.naturalWidth > i.naturalHeight * 1.15) b.remove(); } });
    const b = h("button", { type: "button", title: x.titre || x.de, "aria-label": `Prendre cette couverture, ${x.titre || x.de}`, onclick: () => prendre(x.url, b) }, i, h("small", {}, x.titre || (x.l ? `${x.l} × ${x.h}` : x.de)));
    mur.append(b);
  });
  const c = h("input", { class: "champ", type: "search", value: mots, "aria-label": "Chercher une couverture, ou coller l'adresse d'une image", placeholder: "Un titre, ou l'adresse d'une image", autocomplete: "off", enterkeyhint: "search" });
  const choix = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", hidden: true, onchange: () => { const x = choix.files[0]; choix.value = ""; if (x) poser(null, () => deposer(d.id, x)); } });
  f.append(h("header", {}, h("h2", {}, "Changer la couverture"), h("p", { class: "dit" }, nomDe(d) + (chapitre ? ". Tous les chapitres de la série prendront celle que tu choisis." : "")),
      h("form", { class: "cherche-face", onsubmit: e => { e.preventDefault(); const v = c.value.trim(); if (/^https:\/\//.test(v)) prendre(v); else if (/^http:/.test(v)) dire(dit, "Il faut une adresse qui commence par https://.", "ko"); else if (v) r.lancer(`livre/${d.id}/couvertures?q=${encodeURIComponent(v)}`); } }, c, h("button", { class: "bouton doux" }, icone("loupe"), "Chercher")), dit),
    h("div", { class: "corps" }, mur),
    h("footer", {}, h("button", { type: "button", class: "bouton doux", onclick: () => choix.click() }, icone("appareil"), "Une image à moi"), choix, h("button", { type: "button", class: "bouton doux", onclick: () => poser(null, () => api(`livre/${d.id}/couverture`, "DELETE")) }, "Celle du fichier"), h("button", { type: "button", class: "lien", onclick: () => f.close() }, "Fermer")));
  f.showModal(); r.lancer(`livre/${d.id}/couvertures`);
}
async function deposer(id, fichier) {
  const r = await fetch(`/api/livre/${id}/couverture`, { method: "POST", headers: { "X-Tomarr": "1", "Content-Type": "application/octet-stream" }, body: fichier });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "l'envoi a échoué");
}

/* ---------- l'identité ---------- */
export function changerIdentite(d, fini) {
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
      try { const y = await api(`livre/${d.id}/identite`, "PUT", { jeton: x.jeton, champs, couverture_aussi: !!x.image && face.checked }); await fini(); annoncer(y.souci || "Identification changée", !!y.souci); f.close(); } catch (y) { dire(avis, majuscule(y.message), "ko"); b.disabled = false; }
    } }, "C'est ce livre");
    pas.replaceChildren(h("div", { class: "comparer" }, h("div", { class: "vignette" }, image(x.image, x.titre, true, "grande")), h("div", {}, h("p", { class: "dit" }, `D'après ${x.de === "BnF" ? "la BnF" : x.de}. Corrige ce que tu veux avant d'enregistrer.`), x.image && h("label", { class: "bascule" }, h("span", {}, "Prendre aussi la couverture"), face))),
      h("div", { class: "formulaire" }, l, h("label", { class: "large" }, "Résumé", resume)));
    pied.replaceChildren(b, h("button", { type: "button", class: "bouton doux", onclick: choisir }, icone("gauche"), "Autres livres"), avis); pas.scrollTop = 0; b.focus({ preventScroll: true });
  }
  f.append(h("header", {}, h("h2", {}, "Changer l'identification"), h("p", { class: "dit" }, nomDe(d))), pas, pied);
  choisir(); f.showModal(); chercher();
}
