import { S, GENRES, NOMS, h, api, annoncer, majuscule, image, icone, num, pluriel, taille, tirages, fenetre, modere, delai } from "./outils.js";
import { suivre } from "./telechargements.js";

/* ---------- déposer ses propres livres ---------- */
const PRISES = /\.(epub|pdf|mobi|azw3?|fb2|cbz|cbr|cb7|zip|rar|7z|m4b|m4a|mp3|flac|ogg|opus|aac|wma|wav)$/i, LANGUES_LIVRE = [["fr", "Français"], ["en", "Anglais"], ["autre", "Autre langue"]];
const attendre = ms => new Promise(r => setTimeout(r, ms));
/* une coupure ne fait pas perdre ce qui est déjà envoyé : on redemande */
async function tenir(f) { for (let k = 0; ; k++) try { return await f(); } catch (x) { if (!x.reseau || k > 7) throw x; await attendre(Math.min(8000, 600 * 2 ** k)); } }
let ouverte = null;

/* un dossier lâché dans la fenêtre : tout ce qu'il contient, avec le nom du dossier pour les livres audio */
async function deplier(entree, dossier = "") {
  if (entree.isFile) return [{ f: await new Promise((ok, ko) => entree.file(ok, ko)), dossier }];
  const lecteur = entree.createReader(), l = [];
  for (;;) { const p = await new Promise((ok, ko) => lecteur.readEntries(ok, ko)); if (!p.length) break; l.push(...p); }
  return (await Promise.all(l.map(e => deplier(e, entree.name)))).flat();
}
async function lacher(t) {
  const e = [...t.items || []].map(x => x.webkitGetAsEntry?.()).filter(Boolean);
  if (!e.length) return [...t.files].map(f => ({ f, dossier: "" }));
  return (await Promise.all(e.map(x => deplier(x)))).flat();
}
const choisis = l => [...l].map(f => ({ f, dossier: (f.webkitRelativePath || "").split("/").slice(-2, -1)[0] || "" }));

/* `oeuvre` : la fiche d'où l'on vient, quand on sait déjà ce que c'est */
export function deposer({ oeuvre = null, numero = null, fichiers = null } = {}) {
  if (!modere()) return;
  if (ouverte) return fichiers && ouverte(fichiers);
  let ident = null, envoi = null, fini = false;
  const occupe = () => !!envoi;
  const d = fenetre("Déposer un livre", { class: "depuis-lien deposer", onclose: () => { ouverte = null; removeEventListener("beforeunload", retenir); envoi?.abort(); if (ident && !fini) api("apports/" + ident, "DELETE").catch(() => {}); d.remove(); },
    onclick: e => { if (e.target === d && !occupe() && !ident) d.close(); }, oncancel: e => { if (occupe()) e.preventDefault(); } });
  const dit = h("p", { class: "dit", role: "status" }), corps = h("div", { class: "corps" }), pied = h("footer"), fermer = h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer");
  const retenir = e => { if (occupe()) e.preventDefault(); };
  addEventListener("beforeunload", retenir);
  d.append(h("header", {}, h("h2", {}, oeuvre ? `Déposer ${oeuvre.serie || oeuvre.titre}` : "Déposer un livre"), dit), corps, pied);
  const rate = x => { dit.className = "dit ko"; dit.textContent = majuscule(x.message) + (/[.!?]$/.test(x.message) ? "" : "."); };
  ouverte = l => { if (!occupe() && !ident) prendre(l); };

  function accueil() {
    const choix = h("input", { type: "file", multiple: true, hidden: true, onchange: () => prendre(choisis(choix.files)) });
    const zone = h("button", { type: "button", class: "zone-depot", onclick: () => choix.click(), ondragover: e => { e.preventDefault(); zone.classList.add("dessus"); }, ondragleave: () => zone.classList.remove("dessus"),
      ondrop: async e => { e.preventDefault(); e.stopPropagation(); zone.classList.remove("dessus"); prendre(await lacher(e.dataTransfer)); } }, icone("depot"), h("b", {}, "Choisir des fichiers"), h("small", {}, matchMedia("(hover:none)").matches ? "Depuis ton téléphone ou ton nuage" : "Ou lâche-les ici, un dossier entier aussi"));
    corps.replaceChildren(zone, choix, h("p", { class: "dit" }, "Livres, BD, mangas et livres audio : epub, pdf, mobi, azw3, cbz, cbr, zip, rar, m4b, mp3. Tomarr les reconnaît, complète leur fiche et les range à leur place."));
    pied.replaceChildren(fermer);
  }

  async function prendre(l) {
    const bons = l.filter(x => PRISES.test(x.f.name) && !x.f.name.startsWith(".") && x.f.size), autres = l.filter(x => !x.f.name.startsWith(".")).length - bons.length;
    if (!l.length) return;
    if (!bons.length) return rate(new Error(l.length > 1 ? "Aucun de ces fichiers n'est un livre que Tomarr sait ranger" : `« ${l[0].f.name} » n'est pas un livre que Tomarr sait ranger`));
    const total = bons.reduce((s, x) => s + x.f.size, 0), part = h("i", { style: "width:0" }), combien = h("p", { class: "dit" }), arret = new AbortController(); envoi = arret;
    dit.className = "dit"; dit.textContent = "";
    corps.replaceChildren(h("div", { class: "envoi" }, h("h3", {}, bons.length > 1 ? pluriel(bons.length, "fichier") : bons[0].f.name), h("span", { class: "avance", role: "progressbar", "aria-label": "Envoi", "aria-valuemin": 0, "aria-valuemax": 100 }, part), combien, autres > 0 && h("p", { class: "dit" }, `${pluriel(autres, "autre fichier", "autres fichiers")} laissé${autres > 1 ? "s" : ""} de côté : ce ne sont pas des livres.`)));
    pied.replaceChildren(h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Annuler l'envoi"));
    const debut = performance.now(), recus = bons.map(() => 0);
    const montrer = () => {
      const n = recus.reduce((a, b) => a + b, 0), v = n / Math.max(1, performance.now() - debut) * 1000, r = v ? (total - n) / v : 0, p = Math.floor(100 * n / total);
      part.style.width = p + "%"; part.parentNode.setAttribute("aria-valuenow", p);
      combien.textContent = [`${taille(n)} sur ${taille(total)}`, r > 5 && performance.now() - debut > 4000 && `encore ${r > 90 ? `${Math.round(r / 60)} min` : `${Math.round(r)} s`}`].filter(Boolean).join(", ");
    };
    try {
      const r = await api("apports", "POST", { liste: bons.map(x => ({ nom: x.f.name, taille: x.f.size, dossier: x.dossier })) }, arret.signal);
      ident = r.id; montrer();
      const file = bons.map((_, k) => k);
      await Promise.all([0, 1, 2].map(async () => { while (file.length) await envoyer(bons[file[0]].f, file.shift(), r, recus, montrer, arret.signal); }));
      combien.textContent = bons.length > 1 ? "Tout est arrivé. Tomarr regarde ce que c'est…" : "Arrivé. Tomarr regarde ce que c'est…";
      const lu = await tenir(() => api(`apports/${ident}/lire`, "POST", undefined, arret.signal));
      envoi = null; if (d.isConnected) proposer(lu.lots);
    } catch (x) {
      envoi = null; if (x.name === "AbortError" || !d.isConnected) return;
      if (ident) api("apports/" + ident, "DELETE").catch(() => {}); ident = null; accueil(); rate(x);
    }
  }

  /* par petits bouts, plus gros quand la connexion suit ; un bout perdu repart de là où le serveur en est */
  async function envoyer(f, k, r, recus, montrer, signal) {
    let ou = 0, pas = 1 << 20, coupes = 0;
    while (ou < f.size) {
      const t = performance.now(), w = delai(signal, pas > 1 << 18 ? 30000 : 60000);
      try {
        const x = await fetch(`/api/apports/${r.id}/${k}?debut=${ou}`, { method: "PUT", signal: w.signal, headers: { "X-Tomarr": "1", "Content-Type": "application/octet-stream" }, body: f.slice(ou, ou + pas) });
        if (!x.ok) { const j = await x.json().catch(() => ({})); throw Object.assign(new Error(j.detail || `Le serveur a répondu une erreur ${x.status}.`), { net: x.status < 500 && x.status !== 429 && x.status !== 408 || x.status === 507 }); }
        ou = (await x.json()).recu; coupes = 0; recus[k] = ou; montrer();
        const s = (performance.now() - t) / 1000; pas = Math.max(1 << 18, Math.min(r.morceau, s < 1.2 ? pas * 2 : s > 4 ? pas >> 1 : pas));
      } catch (e) {
        if (e.net || e.name === "AbortError" && !w.tard()) throw e;
        if (e.name === "NotReadableError") throw new Error(`« ${f.name} » ne peut plus être lu. Choisis-le à nouveau.`);
        if (++coupes > 7) throw new Error("La connexion est coupée. Réessaie quand elle est revenue.");
        pas = Math.max(1 << 18, pas >> 1); await attendre(Math.min(15000, 500 * 2 ** coupes));
      } finally { w.fin(); }
    }
  }

  /* ce que Tomarr a reconnu : un geste suffit quand tout est juste, et tout se corrige */
  function proposer(lots) {
    dit.className = "dit"; dit.textContent = "";
    const lignes = lots.map(l => ligne(l)), prendre = h("button", { type: "button", class: "bouton", onclick: ranger });
    corps.replaceChildren(h("ul", { class: "lots" }, lignes.map(x => x.noeud)));
    pied.replaceChildren(prendre, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Annuler"));
    compter();
    function compter() {
      const l = lignes.filter(x => x.pris()), n = l.reduce((s, x) => s + x.nombre, 0), flou = l.find(x => !x.pret());
      prendre.disabled = !l.length || !!flou; prendre.textContent = !l.length ? "Rien à ranger" : flou ? flou.manque() : n > 1 ? `Ranger les ${n}` : "Ranger";
    }
    function ligne(l) {
      const f = l.fichiers, un = f.length === 1;
      if (l.erreur) return { noeud: h("li", { class: "lot rate" }, h("span", { class: "vignette vide" }, icone("croix")), h("div", {}, h("b", {}, f[0].nom), h("small", { class: "ko" }, majuscule(l.erreur)))), pris: () => false, nombre: 0 };
      let choisie = oeuvre || (l.sure ? l.oeuvres[0] : null), ouvert = !choisie;
      const deja = !oeuvre && l.sure && l.deja.length === f.length, coche = lots.length > 1 && h("input", { type: "checkbox", checked: !deja, onchange: compter, "aria-label": `Ranger ${l.nom}` });
      const titre = h("input", { class: "champ", value: l.nom, maxlength: 200, oninput: compter }), auteur = h("input", { class: "champ", value: l.auteurs.join(", "), maxlength: 200 });
      const genre = h("select", { class: "champ", onchange: () => { peindre(); compter(); } }, GENRES.slice(1).map(([g, n]) => h("option", { value: g, selected: g === l.genre }, n))), langue = h("select", { class: "champ" }, LANGUES_LIVRE.map(([v, n]) => h("option", { value: v, selected: v === l.langue }, n)));
      const depart = numero ?? f[0].numero, tome = h("input", { class: "champ mince", type: "number", min: 0, step: "any", inputmode: "decimal", value: depart ?? "", oninput: compter, "aria-label": "Numéro du tome" });
      const serie = h("input", { type: "checkbox", checked: l.serie, onchange: () => { peindre(); compter(); } }), noeud = h("li", { class: "lot" }), nom = `o${Math.random().toString(36).slice(2)}`;
      const enSerie = () => choisie ? choisie.est_serie && choisie.genre !== "audio" : serie.checked, contient = l.dedans > 1, demandeTome = () => un && !contient && enSerie();
      function peindre() {
        const o = choisie, nums = f.map(x => x.numero).filter(x => x !== null).sort((a, b) => a - b), quoi = contient ? `${pluriel(l.dedans, l.genre === "audio" ? "piste" : "livre")} dans une archive` : un ? f[0].nom : l.genre === "audio" ? pluriel(f.length, "piste") : nums.length ? tirages(nums, l.chapitres ? "Ch. " : "T") : pluriel(f.length, "fichier");
        const option = x => h("label", { class: "option avec-face" }, h("input", { type: "radio", name: nom, checked: choisie === x, onchange: () => { choisie = x; peindre(); compter(); } }), x ? h("span", { class: "vignette" }, image(x.image, x.serie || x.titre)) : h("span", { class: "vignette vide" }, icone("corriger")),
          h("span", {}, x ? x.serie || x.titre : l.oeuvres.length ? "Aucun de ceux-là" : "Donner le nom moi-même", h("small", {}, x ? [NOMS[x.genre], x.auteurs?.slice(0, 2).join(", "), x.annee].filter(Boolean).join(", ") : "Tu écris le titre et la catégorie")));
        noeud.replaceChildren(...[coche, h("span", { class: "vignette" + (o ? "" : " vide") }, o ? image(o.image, o.serie || o.titre) : icone(l.genre === "audio" ? "audio" : "livre")), h("div", {}, h("b", {}, o ? o.serie || o.titre : titre.value || l.nom),
          o ? h("small", {}, [NOMS[o.genre], !o.est_serie && o.auteurs?.[0], (nums.length || !un) && !contient && quoi].filter(Boolean).join(", ")) : null, (!o || un && !nums.length || contient) && h("small", { class: "nom-fichier", title: f[0].nom }, quoi), l.demande && !oeuvre && h("small", { class: "bien" }, "Tu l'avais demandé"), deja ? h("small", { class: "deja" }, "Déjà dans ta bibliothèque") : l.deja?.length > 0 && !oeuvre && h("small", { class: "deja" }, `Tu as déjà ${tirages(l.deja, "T")}`)),
          !oeuvre && h("button", { type: "button", class: "lien", "aria-expanded": ouvert, onclick: () => { ouvert = !ouvert; peindre(); } }, ouvert ? "Fermer" : "Changer"),
          (ouvert || demandeTome()) && h("div", { class: "lot-detail" }, ouvert && !oeuvre && h("div", { class: "options" }, [...l.oeuvres, null].map(option)),
            !choisie && h("div", { class: "formulaire" }, h("label", {}, enSerie() ? "Nom de la série" : "Titre", titre), h("label", {}, "Catégorie", genre), !enSerie() && h("label", {}, "Auteur", auteur)), !choisie && genre.value !== "audio" && h("label", { class: "case" }, serie, "C'est un tome d'une série"),
            demandeTome() && h("label", { class: "tome-depose" }, l.chapitres ? "Chapitre" : "Tome", tome), ouvert && h("label", { class: "tome-depose" }, "Langue", langue))].filter(Boolean));
      }
      peindre();
      return { noeud, nombre: contient ? l.dedans : l.genre === "audio" ? 1 : f.length, pris: () => !coche || coche.checked, pret: () => (choisie || titre.value.trim()) && (!demandeTome() || tome.value !== ""), manque: () => demandeTome() && tome.value === "" ? "Indique le numéro du tome" : "Donne un titre",
        rendu: () => ({ fichiers: f.map(x => x.k), oeuvre: choisie, titre: titre.value, auteurs: auteur.value.split(",").map(a => a.trim()).filter(Boolean), genre: genre.value, serie: enSerie(), langue: langue.value, numero: demandeTome() && tome.value !== "" ? +tome.value : null }) };
    }
    async function ranger() {
      prendre.disabled = true; prendre.textContent = "Un instant…";
      try {
        const lots = lignes.filter(x => x.pris()).map(x => x.rendu()), r = await tenir(() => api(`apports/${ident}/ranger`, "POST", { lots }));
        fini = true; annoncer(r.ids.length > 1 ? "Tomarr range tes livres" : "Tomarr range ton livre"); d.close(); suivre(true);
      } catch (x) { rate(x); compter(); }
    }
  }
  accueil(); d.showModal(); if (matchMedia("(hover:none)").matches) document.activeElement?.blur(); if (fichiers) prendre(fichiers);
}
S.deposer = deposer;

/* lâcher des fichiers n'importe où dans Tomarr ouvre la même fenêtre */
const deFichiers = e => [...e.dataTransfer?.types || []].includes("Files");
addEventListener("dragover", e => { if (deFichiers(e)) e.preventDefault(); });
addEventListener("drop", async e => { if (!deFichiers(e) || e.defaultPrevented) return; e.preventDefault(); if (!modere() || document.querySelector("dialog[open]:not(.deposer)")) return; const l = await lacher(e.dataTransfer); if (l.length) deposer({ fichiers: l }); });
