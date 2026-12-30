import { S, GENRES, PARLEES, h, api, annoncer, majuscule, jours, pluriel, fenetre, logo, icone } from "./outils.js";

/* ---------- sources : une partie des réglages ---------- */
/* ce que chaque type est, ce qu'il lui faut, et des adresses toutes prêtes */
const TYPES = {
  jackett: { nom: "Jackett", dit: "Des centaines de sites de torrents", aide: "Sa clé API est en haut de sa page.", exemple: "http://100.x.x.x:9117", cle: 1, admin: 1 },
  prowlarr: { nom: "Prowlarr", dit: "Comme Jackett", aide: "Sa clé API est dans Settings, General.", exemple: "http://192.168.1.10:9696", cle: 1 },
  nyaa: { nom: "Nyaa", dit: "Des mangas, sans passer par Jackett", aide: "Rien d'autre à régler.", exemple: "https://nyaa.si", defaut: "https://nyaa.si" },
  torznab: { nom: "Torznab", dit: "Un seul site de torrents", aide: "Dans Jackett : « Copy Torznab Feed ».", exemple: "http://…/results/torznab/", cle: 1 },
  site: { nom: "Site web", dit: "N'importe quel site qui laisse chercher et télécharger", aide: "Tomarr se sert de la recherche du site.", exemple: "https://…", libre: 1, ouvert: 1 },
  opds: { nom: "Catalogue OPDS", dit: "Une bibliothèque en ligne ou chez toi", aide: "Tomarr y cherche et télécharge le fichier directement.", exemple: "https://…/opds", libre: 1,
    modeles: [["Calibre-Web", "http://192.168.1.10:8083/opds"], ["Komga", "http://192.168.1.10:25600/opds/v1.2/catalog"], ["Kavita", "http://192.168.1.10:5000/api/opds/TA-CLE"], ["Feedbooks", "https://catalog.feedbooks.com/catalog/index.atom"], ["Internet Archive", "https://archive.org/services/opds"]] },
  ligne: { nom: "Lecture en ligne" },
  rss: { nom: "Flux RSS", dit: "Un flux de torrents ou de livres", aide: "Si le site sait chercher, mets {recherche} à la place du texte cherché.", exemple: "https://…/rss?q={recherche}", libre: 1 },
};
const SIMPLES = ["nyaa", "torznab", "site", "opds", "rss"];
const LANGUES = { fr: "français", en: "anglais", es: "espagnol", de: "allemand", it: "italien", pt: "portugais", ru: "russe", ja: "japonais", zh: "chinois", pl: "polonais", ko: "coréen", nl: "néerlandais" };
const langue = l => LANGUES[(l || "").slice(0, 2)] || l;
const ACCES = { libre: "gratuit et légal", ligne: "lecture gratuite en ligne", private: "privé", public: "public", semiprivate: "semi-privé" };
const hote = u => { try { return new URL(u).host; } catch { return u; } };  // l'adresse d'un flux peut porter une clé
const PLACES = [["haute", "Préféré"], ["normale", "Normal"], ["basse", "En secours"]];
const dire = (e, t, c) => { e.className = "dit " + (c || ""); e.textContent = t; };
const champ = (nom, valeur, extra = {}) => { const i = h("input", { class: "champ", value: valeur ?? "", autocomplete: "off", spellcheck: "false", ...extra }); return [i, h("label", {}, nom, i)]; };

/* `apres` : sans page autour, juste de quoi ajouter une source d'ailleurs */
export function sources(place, vivant, apres) {
  const zone = h("div", {}, h("p", { class: "dit" }, "Lecture de tes sources…"));
  place?.replaceChildren(h("section", { class: "partie" }, h("div", { class: "partie-tete avec" }, h("div", {}, h("h2", {}, "Sources"), h("p", {}, "À qualité égale, un site préféré passe devant.")), h("button", { type: "button", class: "bouton", onclick: () => choisir() }, icone("plus"), "Ajouter une source")), zone, protection(), fiches()));
  const ouverts = new Set();
  const relire = async () => {
    if (apres) return apres();
    try {
      const l = await api("sources");
      S.etat = await api("etat");
      if (!vivant()) return;
      zone.replaceChildren(...l.map(carte));
      if (!l.length) zone.replaceChildren(h("div", { class: "rien" }, h("h2", {}, "Aucune source"), h("p", {}, "Colle l'adresse d'un site, ou relie Jackett.")));
    } catch (x) { if (vivant()) zone.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))); }
  };

  /* FlareSolverr : ce qui ouvre les pages que Cloudflare garde */
  function protection() {
    const dit = h("p", { class: "dit", role: "status" }), [url, lUrl] = champ("Son adresse", "", { inputmode: "url", placeholder: "http://flaresolverr:8191" }), b = h("button", { class: "bouton doux" }, "Vérifier et garder");
    const etat = h("p", { class: "dit" }, "Ouvre les sites protégés par Cloudflare.");
    const recette = "services:\n  flaresolverr:\n    image: ghcr.io/flaresolverr/flaresolverr:latest\n    container_name: flaresolverr\n    environment:\n      - TZ=Europe/Paris\n    restart: unless-stopped\n    networks:\n      - tomarr_default\nnetworks:\n  tomarr_default:\n    external: true";
    const f = h("form", { class: "coller-court", onsubmit: async e => {
      e.preventDefault(); b.disabled = true; dire(dit, "Tomarr lui parle…");
      try { const r = await api("flaresolverr", "PUT", { url: url.value }); url.value = r.url; dire(dit, r.url ? `FlareSolverr répond${r.version ? `, version ${r.version}` : ""}.` : "Tomarr s'en passe.", r.url ? "ok" : ""); }
      catch (x) { dire(dit, majuscule(x.message) + ".", "ko"); }
      b.disabled = false;
    } }, lUrl, b);
    api("flaresolverr").then(r => { url.value = r.url; }).catch(() => {});
    return h("section", { class: "source protection" }, h("div", { class: "source-tete" }, h("span", { class: "logo grand signe" }, icone("cle")), h("div", { class: "source-nom" }, h("h2", {}, "FlareSolverr"), etat)), f, dit,
      h("details", {}, h("summary", {}, "Comment l'installer"), h("p", { class: "dit" }, "Dans Portainer, sur la même machine que Tomarr, crée une pile avec ce texte. Son adresse sera http://flaresolverr:8191."), h("pre", {}, recette),
        h("button", { type: "button", class: "bouton doux", onclick: async () => { try { await navigator.clipboard.writeText(recette); annoncer("Copié"); } catch { annoncer("Sélectionne le texte et copie-le", true); } } }, "Copier")));
  }

  /* les catalogues d'où viennent les fiches et les couvertures : qui répond, et qui prend le relais */
  function fiches() {
    const l = h("ul", { class: "sites" }, h("li", { class: "dit" }, "Vérification…"));
    api("catalogues").then(r => l.replaceChildren(...r.map(c => h("li", { class: "site catalogue" }, h("i", { class: "voyant " + (c.repond ? "ok" : "ko") }), h("div", {}, h("h3", { translate: "no" }, c.nom), h("p", { class: "dit" + (c.repond ? "" : " ko") }, c.repond ? c.sert : `Ne répond pas. Relais : ${c.secours}`)))))).catch(x => l.replaceChildren(h("li", { class: "dit ko" }, majuscule(x.message))));
    return h("section", { class: "source" }, h("div", { class: "source-tete" }, h("span", { class: "logo grand signe" }, icone("etagere")), h("div", { class: "source-nom" }, h("h2", {}, "Fiches et couvertures"), h("p", { class: "dit" }, "Quand un catalogue tombe, un autre prend le relais."))), l);
  }

  /* une source et ses sites. Quand la source est un seul site, une seule ligne dit tout */
  function carte(s) {
    if (SIMPLES.includes(s.type) && s.sites.length === 1 && !s.erreur) return h("section", { class: "source seule" }, h("ul", { class: "sites" }, site(s, { ...s.sites[0], nom: s.nom }, true)));
    const simple = SIMPLES.includes(s.type), libre = ["libre", "ligne"].includes(s.type);
    const modifier = !libre && h("button", { type: "button", class: "bouton doux", onclick: () => connexion(s) }, simple ? "Modifier" : "Connexion");
    const ajouter = !simple && !libre && h("button", { type: "button", class: "bouton doux", onclick: () => s.gerable ? catalogue(s) : connexion(s, true) }, "Ajouter un site");
    return h("section", { class: "source" }, h("div", { class: "source-tete" }, libre ? h("span", { class: "logo grand signe" }, icone(s.type === "ligne" ? "webtoon" : "cadeau")) : Object.assign(logo(s.id + "/_", s.nom), { className: "logo grand" }), h("div", { class: "source-nom" }, h("h2", {}, s.nom), h("p", { class: "dit" + (s.erreur ? " ko" : "") }, s.erreur ? majuscule(s.erreur) : s.type === "ligne" ? "Des séries, chapitre par chapitre." : libre ? "Domaine public, en téléchargement direct." : TYPES[s.type]?.libre ? `${TYPES[s.type].nom}, ${hote(s.url)}` : s.url)), h("div", { class: "actions" }, ajouter, modifier)),
      ...rangs(s, simple), !s.erreur && !s.sites.length && h("p", { class: "dit" }, "Aucun site n'y est configuré."));
  }
  /* ce qui sert d'abord ; les sites éteints attendent derrière une ligne */
  function rangs(s, simple) {
    const mur = l => h("ul", { class: "sites" }, l.map(i => site(s, i, simple))), sert = i => simple || i.actif, vus = s.sites.filter(sert), eteints = s.sites.filter(i => !sert(i));
    return [vus.length > 0 && mur(vus), eteints.length > 0 && h("details", { class: "repli eteints", open: ouverts.has(s.id), ontoggle: e => ouverts[e.target.open ? "add" : "delete"](s.id) }, h("summary", {}, eteints.length > 1 ? `${eteints.length} sites éteints` : "1 site éteint"), mur(eteints))].filter(Boolean);
  }
  function place_(s, i) {
    const p = h("select", { class: "champ mince", "aria-label": "Priorité de " + i.nom, onchange: async () => { try { await api(`sources/${s.id}/sites/${encodeURIComponent(i.id)}/priorite`, "PUT", { priorite: p.value }); i.priorite = p.value; annoncer(`${i.nom} : ${PLACES.find(x => x[0] === p.value)[1].toLowerCase()}`); } catch (x) { p.value = i.priorite; annoncer(majuscule(x.message), true); } } }, PLACES.map(([v, n]) => h("option", { value: v, selected: i.priorite === v }, n)));
    return p;
  }
  function site(s, i, simple) {
    const v = i.sante, actif = simple ? !s.coupee : i.actif;
    const e = h("li", { class: "site" });
    const etat = !actif ? ["", "Non utilisé"] : !v ? ["", "Pas encore interrogé"] : v.ok ? ["ok", [`Répond en ${(v.ms / 1000).toFixed(1).replace(".", ",")} s`, !simple && [ACCES[i.acces], langue(i.langue), !i.livres && "ne propose pas de livres"]].flat().filter(Boolean).join(", ")] : ["ko", majuscule(v.erreur) + (i.attente ? `. Mis de côté ${i.attente} min.` : v.vu ? `. Marchait encore ${jours(v.vu)}.` : "")];
    const tester = h("button", { type: "button", class: "bouton doux", onclick: async () => {
      tester.disabled = true; tester.textContent = "Test…";
      try { const r = await api(`sources/${s.id}/sites/${encodeURIComponent(i.id)}/tester`, "POST"); e.replaceWith(site(s, { ...i, sante: r, attente: 0 }, simple)); } catch (x) { annoncer(majuscule(x.message), true); tester.disabled = false; tester.textContent = "Tester"; }
    } }, "Tester");
    e.append(h("span", { class: "tampon" }, logo(s.id + "/" + i.id, i.nom), h("span", { class: "voyant " + etat[0] })), h("div", {}, h("h3", {}, i.nom), h("p", { class: "dit " + (etat[0] === "ko" ? "ko" : "") }, etat[1]), !simple && etat[0] !== "ok" && h("p", { class: "dit" }, [ACCES[i.acces], langue(i.langue), !i.livres && "ne propose pas de livres"].filter(Boolean).join(", "))),
      h("div", { class: "actions" }, actif && place_(s, i), actif && tester, simple && h("button", { type: "button", class: "bouton doux", onclick: () => connexion(s) }, "Modifier"), !simple && !["libre", "ligne"].includes(s.type) && h("button", { type: "button", class: "bouton doux", onclick: () => s.gerable ? reglerSite(s, i.id, i.nom) : connexion(s, true) }, "Régler"),
        h("label", { class: "bascule petite" }, "Utiliser", h("input", { type: "checkbox", role: "switch", class: "inter", checked: actif, onchange: async ev => { try { await api(`sources/${s.id}/sites/${encodeURIComponent(i.id)}/actif`, "PUT", { actif: ev.target.checked }); await relire(); } catch (x) { annoncer(majuscule(x.message), true); } } }))));
    return e;
  }

  /* quel genre de source ? */
  function choisir() {
    const d = fenetre("Ajouter une source");
    const groupe = (titre, l) => [h("h3", {}, titre), h("div", { class: "types" }, l.map(t => h("button", { type: "button", onclick: () => { d.close(); connexion({ type: t }); } }, h("b", {}, TYPES[t].nom), h("span", {}, TYPES[t].dit))))];
    const dit = h("p", { class: "dit", role: "status" }), b = h("button", { class: "bouton" }, "Ajouter ce site");
    const [url, lUrl] = champ("L'adresse d'un site, d'un catalogue ou d'un flux", "", { inputmode: "url", placeholder: "https://…", required: true }), [essai, lEssai] = champ("Un titre que tu sais y trouver, pour l'essayer", "", { placeholder: "Facultatif" });
    lUrl.append(h("small", {}, "Si Tomarr n'y arrive pas seul : cherche un mot sur le site, et colle l'adresse des résultats avec {recherche} à la place du mot."));
    const coller = h("form", { class: "coller", onsubmit: async e => {
      e.preventDefault(); b.disabled = true; dire(dit, "Tomarr visite le site, jusqu'à une minute…");
      try {
        const r = await api("sources", "POST", { type: "adresse", url: url.value, essai: essai.value });
        annoncer(`${r.nom} : ajouté, ${r.type === "site" ? `${pluriel(r.lus, "fichier")} pour « ${r.mot} »` : r.type === "opds" ? "c'est un catalogue" : "c'est un flux"}`); d.close(); relire();
      } catch (x) { dire(dit, majuscule(x.message), "ko"); b.disabled = false; }
    } }, h("div", { class: "formulaire une" }, lUrl, lEssai), dit, b);
    d.append(h("header", {}, h("h2", {}, "Ajouter une source")), h("div", { class: "corps" }, coller, groupe("Ou relie un outil", ["jackett", "prowlarr", "nyaa", "torznab", "opds", "rss"])), h("footer", {}, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer")));
    d.showModal(); url.focus();
  }
  /* l'adresse et les identifiants d'une source ; `gerer` : on vient pour le mot de passe de Jackett */
  function connexion(s, gerer) {
    const T = TYPES[s.type], d = fenetre(T.nom), dit = h("p", { class: "dit", role: "status" });
    const [nom, lNom] = champ("Nom", s.nom || "", { placeholder: T.nom }), [url, lUrl] = champ("Adresse", s.url || T.defaut || "", { inputmode: "url", placeholder: T.exemple }), [cle, lCle] = champ("Clé API", s.cle, { type: "password", autocomplete: "new-password" }), [admin, lAdmin] = champ("Mot de passe de Jackett", s.admin, { type: "password", autocomplete: "new-password" });
    const [qui, lQui] = champ("Utilisateur", s.utilisateur, { placeholder: "Vide si l'accès est libre" }), [mdp, lMdp] = champ("Mot de passe", s.mdp, { type: "password", autocomplete: "new-password" });
    const langue_ = h("select", { class: "champ" }, [["", "Indiquée par la source"], ...PARLEES.map(([c, n]) => [c, `Tout est en ${n.toLowerCase()}`])].map(([v, n]) => h("option", { value: v, selected: (s.langue || "") === v }, n)));
    const [essai, lEssai] = champ("Un titre que tu sais y trouver", s.essai, { placeholder: "Pour l'essayer" });
    const genres = GENRES.slice(1).map(([g, n]) => [g, h("input", { type: "checkbox", checked: !s.genres?.length || s.genres.includes(g) }), n]);
    lAdmin.append(h("small", {}, "Pour ajouter et régler des sites d'ici."));
    if (T.modeles) lUrl.append(h("span", { class: "adresses" }, T.modeles.map(([n, u]) => h("button", { type: "button", onclick: () => { url.value = u; if (!nom.value) nom.value = n; url.focus(); } }, n))));
    const b = h("button", { class: "bouton" }, "Tester et enregistrer");
    d.append(h("form", { class: "colonne", onsubmit: async e => {
      e.preventDefault(); b.disabled = true; dire(dit, "Connexion…");
      const pris = genres.filter(g => g[1].checked).map(g => g[0]);
      try {
        const r = await api("sources", "POST", { id: s.id, type: s.type, nom: nom.value.trim() || s.nom || T.nom, url: url.value, cle: T.cle ? cle.value : "", admin: T.admin ? admin.value : "", ignores: s.ignores || [], coupee: s.coupee, ...(T.libre ? { utilisateur: T.ouvert ? "" : qui.value, mdp: T.ouvert ? "" : mdp.value, essai: essai.value, langue: langue_.value, genres: pris.length === genres.length ? [] : pris } : {}) });
        annoncer(T.libre || s.type === "nyaa" ? `${nom.value.trim() || T.nom} : ajouté` : `${T.nom} connecté, ${pluriel(r.sites, "site")}`); d.close(); relire();
      } catch (x) { dire(dit, majuscule(x.message), "ko"); b.disabled = false; }
    } }, h("header", {}, h("div", {}, h("h2", {}, s.id ? s.nom : T.nom), h("p", { class: "dit" }, gerer ? "Pour gérer ses sites d'ici, donne son mot de passe." : T.aide))), h("div", { class: "corps formulaire une" }, lUrl, T.cle && lCle, T.admin && lAdmin, T.libre && [h("div", { class: "formulaire" }, T.ouvert ? lEssai : [lQui, lMdp], lNom, h("label", {}, "Langue", langue_)), h("div", {}, h("b", {}, "Y chercher"), h("div", { class: "cases" }, genres.map(([, c, n]) => h("label", {}, c, n))))], dit),
      h("footer", {}, b, s.id && h("button", { type: "button", class: "bouton doux", onclick: async ev => {
        if (ev.currentTarget.dataset.sur) { try { await api("sources/" + s.id, "DELETE"); d.close(); relire(); } catch (x) { dire(dit, majuscule(x.message), "ko"); } }
        else { ev.currentTarget.dataset.sur = 1; ev.currentTarget.textContent = "Retirer pour de bon"; }
      } }, "Retirer cette source"), h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer"))));
    d.showModal(); (gerer ? admin : url).focus();
  }

  /* les sites que Jackett ou Prowlarr connaissent */
  async function catalogue(s) {
    const d = fenetre("Ajouter un site"), liste = h("ul", { class: "corps sites" }, h("li", { class: "dit" }, "Lecture du catalogue…"));
    const [q, lq] = champ("Chercher un site", "", { type: "search", placeholder: "Nom du site" });
    const fr = h("input", { type: "checkbox", checked: true }), livres = h("input", { type: "checkbox", checked: true }), publics = h("input", { type: "checkbox" });
    let l = [];
    const peindre = () => {
      const t = q.value.trim().toLowerCase(), v = l.filter(i => t ? i.nom.toLowerCase().includes(t) : (!fr.checked || i.langue.startsWith("fr")) && (!livres.checked || i.livres) && (!publics.checked || i.acces === "public"));
      liste.replaceChildren(...v.slice(0, 80).map(i => h("li", { class: "site" }, h("div", {}, h("h3", {}, i.nom), h("p", { class: "dit" }, [ACCES[i.acces], langue(i.langue), i.livres ? "propose des livres" : "sans rayon livres"].filter(Boolean).join(", "))), h("div", { class: "actions" }, h("button", { type: "button", class: "bouton doux", onclick: () => { d.close(); reglerSite(s, i.id, i.nom, true); } }, "Choisir")))));
      if (!v.length) liste.replaceChildren(h("li", { class: "dit" }, l.length ? "Aucun site ne correspond. Décoche un filtre ou change le nom." : "Catalogue vide."));
    };
    [q, fr, livres, publics].forEach(x => x.addEventListener("input", peindre));
    d.append(h("header", {}, h("div", {}, h("h2", {}, "Ajouter un site à " + s.nom), h("div", { class: "formulaire une" }, lq), h("div", { class: "cases" }, h("label", {}, fr, "En français"), h("label", {}, livres, "Avec des livres"), h("label", {}, publics, "Publics seulement")))), liste, h("footer", {}, h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer")));
    d.showModal(); q.focus();
    try { l = await api(`sources/${s.id}/catalogue`); if (d.isConnected) peindre(); } catch (x) { liste.replaceChildren(h("li", { class: "dit ko" }, majuscule(x.message))); }
  }

  /* les réglages d'un site */
  async function reglerSite(s, id, nom, ajout) {
    const d = fenetre(nom), corps = h("div", { class: "corps formulaire une" }, h("p", { class: "dit" }, "Lecture des réglages…")), dit = h("p", { class: "dit", role: "status" });
    const b = h("button", { class: "bouton", disabled: true }, ajout ? "Tester et ajouter" : "Tester et enregistrer"), valeurs = {};
    d.append(h("form", { class: "colonne", onsubmit: async e => {
      e.preventDefault(); b.disabled = true; dire(dit, "Vérification auprès du site, jusqu'à une minute…");
      try { await api(`sources/${s.id}/sites/${encodeURIComponent(id)}`, "PUT", { valeurs: Object.fromEntries(Object.entries(valeurs).map(([k, f]) => [k, f()])), ajout: !!ajout }); annoncer(`${nom} : ${ajout ? "ajouté" : "enregistré"}`); d.close(); relire(); }
      catch (x) { dire(dit, majuscule(x.message), "ko"); b.disabled = false; }
    } }, h("header", {}, h("h2", {}, nom)), corps, h("footer", {}, b, !ajout && h("button", { type: "button", class: "bouton doux", onclick: async ev => {
      if (!ev.currentTarget.dataset.sur) { ev.currentTarget.dataset.sur = 1; ev.currentTarget.textContent = `Retirer de ${s.nom}, sûr ?`; return; }
      try { await api(`sources/${s.id}/sites/${encodeURIComponent(id)}`, "DELETE"); annoncer(`${nom} : retiré`); d.close(); relire(); } catch (x) { dire(dit, majuscule(x.message), "ko"); }
    } }, "Retirer"), h("button", { type: "button", class: "bouton doux", onclick: () => d.close() }, "Fermer"))));
    d.showModal();
    try {
      const l = await api(`sources/${s.id}/sites/${encodeURIComponent(id)}?ajout=${!!ajout}`);
      const ligne = c => {
        if (c.type === "info") return h("p", { class: "note" }, c.valeur);
        if (c.type === "case") { const i = h("input", { type: "checkbox", checked: !!c.valeur }); valeurs[c.id] = () => i.checked; return h("label", { class: "ligne" }, i, c.nom); }
        if (c.type === "liste") { const i = h("select", { class: "champ" }, c.options.map((o, k) => h("option", { value: String(k), selected: String(o.v) === String(c.valeur) }, o.n))); valeurs[c.id] = () => c.options[i.value]?.v ?? c.valeur; return h("label", {}, c.nom, i); }
        const [i, e] = champ(c.nom, c.valeur, c.type === "secret" ? { type: "password", autocomplete: "new-password" } : {});
        valeurs[c.id] = () => i.value === String(c.valeur ?? "") ? c.valeur : i.value;
        if (c.adresses?.length > 1) e.append(h("span", { class: "adresses" }, c.adresses.slice(0, 8).map(a => h("button", { type: "button", onclick: () => { i.value = a; i.focus(); } }, a.replace(/^https?:\/\/|\/$/g, "")))));
        return e;
      };
      const simples = l.filter(c => !c.avance), avances = l.filter(c => c.avance);
      corps.replaceChildren(...simples.map(ligne), ...(avances.length ? [h("details", {}, h("summary", {}, "Réglages avancés"), h("div", { class: "formulaire une" }, avances.map(ligne)))] : []), dit); b.disabled = false;
    } catch (x) { corps.replaceChildren(h("p", { class: "dit ko" }, majuscule(x.message))); }
  }
  return apres ? { choisir, catalogue } : relire();
}
