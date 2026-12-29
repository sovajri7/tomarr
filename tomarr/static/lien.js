import { S, GENRES, NOMS, h, api, annoncer, majuscule, image, icone, num, pluriel, fenetre, modere } from "./outils.js";
import { suivre } from "./telechargements.js";

/* ---------- prendre depuis une adresse que tu colles ---------- */
export const estLien = t => /^(?:https?:\/\/[^\s/]+\.[^\s]+|magnet:\?\S+)$/i.test((t || "").trim());
const LANGUES_LIEN = [["fr", "Français"], ["en", "Anglais"], ["autre", "Autre langue"]];

/* `oeuvre` : la fiche d'où l'on vient, quand on sait déjà ce que c'est */
export function prendreLien({ url = "", oeuvre = null, numero = null } = {}) {
  if (!modere()) return;
  const d = fenetre("Prendre depuis un lien", { class: "depuis-lien" }), dit = h("p", { class: "dit", role: "status" }), corps = h("div", { class: "corps" }), pied = h("footer");
  const adresse = h("input", { class: "champ", type: "url", inputmode: "url", value: url, placeholder: "https://…", required: true, "aria-label": "Adresse", autocomplete: "off", spellcheck: "false" }), lire = h("button", { class: "bouton" }, "Lire");
  const fermer = h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer");
  let tour = 0;
  d.append(h("header", {}, h("h2", {}, "Prendre depuis un lien"), h("form", { class: "cherche-face", onsubmit: e => { e.preventDefault(); ouvrir(); } }, adresse, lire), dit), corps, pied);
  pied.replaceChildren(fermer); aide();
  function aide() {
    dit.className = "dit"; dit.textContent = "";
    corps.replaceChildren(h("p", { class: "dit" }, oeuvre ? `L'adresse où se trouve ${oeuvre.serie || oeuvre.titre} : la page de la série, d'un chapitre ou du fichier.` : "La page d'une série, d'un chapitre, d'un livre, ou l'adresse d'un fichier. Tomarr trouve ce qu'il y a à prendre et te laisse choisir."));
  }
  async function ouvrir() {
    const t = ++tour; lire.disabled = true; corps.replaceChildren(); pied.replaceChildren(fermer);
    dit.className = "dit"; dit.textContent = "Tomarr lit la page…";
    const long = setTimeout(() => { if (t === tour) dit.textContent = "Toujours en lecture. Un site protégé ou une longue série peut prendre une minute."; }, 9000);
    try { const r = await api("lien", "POST", { url: adresse.value, genre: oeuvre?.genre || "", connue: !!oeuvre, noms: oeuvre ? [oeuvre.serie, oeuvre.titre, ...(oeuvre.alias || [])].filter(Boolean).slice(0, 20) : [] }); if (t === tour && d.isConnected) montrer(r); }
    catch (x) { if (t === tour) { dit.className = "dit ko"; dit.textContent = majuscule(x.message) + (/[.!?]$/.test(x.message) ? "" : "."); } }
    finally { clearTimeout(long); if (t === tour) lire.disabled = false; }
  }

  function montrer(r) {
    dit.textContent = "";
    const torrent = r.sorte === "torrent", serie = r.serie, p = r.pieces;
    /* de quelle œuvre s'agit-il ? */
    const sure = oeuvre && r.meme, connues = oeuvre && !r.meme ? [...r.oeuvres, oeuvre] : r.oeuvres;
    let choisie = sure ? oeuvre : r.oeuvres[0] || null;
    if (oeuvre && !r.meme) { dit.className = "dit"; dit.textContent = `Cette page parle de « ${r.titre} », pas de « ${oeuvre.serie || oeuvre.titre} ». Vérifie où ranger ce que tu prends.`; }
    const titre = h("input", { class: "champ", value: r.titre, maxlength: 200, oninput: compter }), genre = h("select", { class: "champ" }, GENRES.slice(1).map(([g, n]) => h("option", { value: g, selected: g === r.genre }, n)));
    const langue = h("select", { class: "champ" }, LANGUES_LIEN.map(([v, n]) => h("option", { value: v, selected: v === (r.langue || "fr") }, n)));
    const libre = h("div", { class: "formulaire" }, h("label", {}, serie ? "Nom de la série" : "Titre", titre), h("label", {}, "Catégorie", genre));
    const option = (o, k) => h("label", { class: "option avec-face" }, h("input", { type: "radio", name: "oeuvre", checked: choisie === o, onchange: () => { choisie = o; libre.hidden = !!o; compter(); } }),
      o ? h("span", { class: "vignette" }, image(o.image, o.serie || o.titre)) : h("span", { class: "vignette vide" }, icone("corriger")), h("span", {}, o ? o.serie || o.titre : connues.length ? "Aucune de celles-là" : "Donner le nom moi-même", h("small", {}, o ? [NOMS[o.genre] || "", o.auteurs?.[0]].filter(Boolean).join(", ") : "Tomarr garde le nom que tu écris")));
    const qui = sure ? null : h("section", { class: "groupe-lien" }, connues.length ? [h("h3", {}, "C'est quelle œuvre ?"), h("div", { class: "options" }, [...connues, null].map(option))] : null, libre);
    libre.hidden = !!choisie;

    /* quoi prendre */
    const cases = p.map(x => h("input", { type: "checkbox", checked: r.choisi === null || r.choisi === undefined || x.numero === r.choisi, onchange: () => { bornes(); compter(); } })), nums = p.map(x => x.numero);
    const du = h("input", { class: "champ mince", type: "number", step: "any", inputmode: "decimal", "aria-label": "Premier", oninput: plage }), au = h("input", { class: "champ mince", type: "number", step: "any", inputmode: "decimal", "aria-label": "Dernier", oninput: plage });
    const mot = p.every(x => x.tome) ? "tome" : "chapitre", long = serie && p.length > 1;
    function plage() { const a = du.value === "" ? -1 : +du.value, b = au.value === "" ? 1e9 : +au.value; cases.forEach((c, i) => { c.checked = nums[i] >= a && nums[i] <= b; }); compter(); }
    function bornes() { const l = nums.filter((_, i) => cases[i].checked); du.value = l.length ? Math.min(...l) : ""; au.value = l.length ? Math.max(...l) : ""; }
    const tous = h("button", { type: "button", class: "lien", onclick: () => { const v = !cases.every(c => c.checked); cases.forEach(c => { c.checked = v; }); bornes(); compter(); } });
    const suite = h("input", { type: "checkbox", role: "switch", class: "inter", checked: serie && r.suivie }), prendre = h("button", { type: "button", class: "bouton", onclick: envoyer });
    const nom = x => x.tome ? `Tome ${num(x.numero)}` : x.numero !== null ? `Chapitre ${num(x.numero)}` : x.nom;
    const liste = p.length > 1 && h("details", { class: "pieces", open: !serie }, h("summary", {}, serie ? `Choisir un par un` : pluriel(p.length, "fichier")), h("div", {}, p.map((x, i) => h("label", { class: "fichier" }, cases[i], h("span", {}, nom(x)), h("span", {}, x.titre && !x.titre.toLowerCase().includes(nom(x).toLowerCase()) ? x.titre : "")))));
    corps.replaceChildren(...[h("div", { class: "vu-la" }, r.image && h("img", { src: r.image, alt: "", referrerpolicy: "no-referrer", onerror: e => e.target.remove() }), h("div", {}, h("h3", {}, r.titre), h("p", { class: "dit" }, [r.site, torrent ? "un torrent" : p.length > 1 || serie ? pluriel(p.length, serie ? mot : "fichier") : "un fichier"].join(", ")))), qui,
      !torrent && long && h("section", { class: "groupe-lien" }, h("h3", {}, mot === "tome" ? "Quels tomes ?" : "Quels chapitres ?"), h("div", { class: "plage" }, "Du", du, "au", au, tous), liste), !torrent && !long && p.length > 1 && h("section", { class: "groupe-lien" }, liste),
      h("section", { class: "groupe-lien" }, h("div", { class: "formulaire" }, h("label", {}, "Langue", langue)), r.suivable && h("label", { class: "bascule" }, h("span", {}, "Prendre aussi les prochains chapitres", h("small", {}, "Tomarr relit cette page deux fois par jour")), suite))].filter(Boolean));
    pied.replaceChildren(prendre, fermer); bornes(); compter();

    function compter() {
      const n = cases.filter(c => c.checked).length; tous.textContent = n === p.length ? "Tout décocher" : "Tout cocher";
      prendre.disabled = !torrent && !n || !choisie && !titre.value.trim();
      prendre.textContent = torrent ? "Télécharger le torrent" : !n ? `Choisis un ${serie ? mot : "fichier"}` : serie ? `Prendre ${pluriel(n, mot)}` : n > 1 ? `Prendre ${pluriel(n, "fichier")}` : "Prendre";
    }
    async function envoyer() {
      prendre.disabled = true; const avant = prendre.textContent; prendre.textContent = "Envoi…";
      try {
        const l = p.map((x, i) => cases[i].checked ? x.index : null).filter(x => x !== null);
        const x = await api("lien/prendre", "POST", { version: r.version, fichiers: torrent || l.length === p.length ? null : l, oeuvre: choisie, titre: titre.value, genre: genre.value, langue: langue.value, numero: serie ? null : numero, suivre: suite.checked });
        annoncer(serie ? `${pluriel(x.pris, mot)} en route${x.suivie ? ", et les prochains suivront" : ""}` : "Téléchargement lancé"); d.close(); suivre(true);
      } catch (x) { dit.className = "dit ko"; dit.textContent = majuscule(x.message); prendre.disabled = false; prendre.textContent = avant; }
    }
  }
  d.showModal(); adresse.focus(); if (url) ouvrir();
}
S.lien = prendreLien;
