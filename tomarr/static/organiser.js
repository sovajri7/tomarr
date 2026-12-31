import { S, h, api, annoncer, majuscule, icone, oublierEcrans } from "./outils.js";

/* ---------- une liste à ranger : l'ordre, ce que l'on cache. À la souris, au doigt ou au clavier ---------- */
export function aRanger(noter, gestes = () => [], entiere = false) {  // `entiere` : rien ne s'y cache
  const liste = h("ol", { class: "a-ranger" }); let l = [];
  const deplacer = (x, k) => { const i = l.indexOf(x); if (k < 0 || k >= l.length || k === i) return false; l.splice(i, 1); l.splice(k, 0, x); return true; };
  function ligne(x, k) {
    const pousser = (s, nom) => bouton(s < 0 ? "monter" : "descendre", `${nom} ${x.nom}`, () => { if (deplacer(x, l.indexOf(x) + s)) { peindre(); noter(l); liste.children[l.indexOf(x)].querySelector(s < 0 ? ".vers-haut" : ".vers-bas")?.focus(); } }, { class: "rond " + (s < 0 ? "vers-haut" : "vers-bas"), disabled: s < 0 ? !k : k === l.length - 1 });
    const plus = gestes(x), e = h("li", { class: x.vu ? "" : "cachee", style: plus.length || entiere ? `--n:${(entiere ? 2 : 3) + plus.length}` : null }, h("span", { class: "poignee", onpointerdown: v => tirer(v, x, e) }, icone("glisser")), icone(x.icone), h("span", { class: "nom-section", ...(x.lien && { translate: "no" }) }, x.nom), plus, pousser(-1, "Monter"), pousser(1, "Descendre"),
      !entiere && bouton(x.vu ? "oeil" : "masquer", x.fixe ? `${x.nom} reste au menu` : x.vu ? `Cacher ${x.nom}` : `Montrer ${x.nom}`, () => { x.vu = !x.vu; peindre(); noter(l); }, { "aria-pressed": String(x.vu), disabled: !!x.fixe }));
    return e;
  }
  /* à la souris ou au doigt : la ligne tenue reste en place dans la page, ce sont les autres qui passent devant ou derrière */
  function tirer(v, x, e) {
    if (v.button) return; v.preventDefault(); e.classList.add("tiree"); let bouge = false;
    const suivre = m => {
      if (m.pointerId !== v.pointerId) return;
      const k = [...liste.children].findIndex(y => { const r = y.getBoundingClientRect(); return m.clientY < r.top + r.height / 2; }), i = l.indexOf(x), but = k < 0 ? l.length - 1 : k > i ? k - 1 : k;
      if (deplacer(x, but)) { bouge = true; for (let n = i; n < but; n++) e.before(e.nextSibling); for (let n = i; n > but; n--) e.after(e.previousSibling); }
    };
    const lacher = m => { if (m.pointerId !== v.pointerId) return; for (const [t, f] of [["pointermove", suivre], ["pointerup", lacher], ["pointercancel", lacher]]) removeEventListener(t, f); e.classList.remove("tiree"); if (bouge) { peindre(); noter(l); } };
    for (const [t, f] of [["pointermove", suivre], ["pointerup", lacher], ["pointercancel", lacher]]) addEventListener(t, f);
  }
  const peindre = () => liste.replaceChildren(...l.map(ligne));
  return { liste, poser: neuve => { l = neuve; peindre(); } };
}
export const bouton = (signe, nom, f, plus = {}) => h("button", { type: "button", class: "rond", title: nom, "aria-label": nom, onclick: f, ...plus }, icone(signe));

/* ---------- ranger son accueil. Chaque geste est enregistré aussitôt, et la page suit derrière ---------- */
export function rangement(enHaut) {
  const noter = l => garder(l.map(x => ({ id: x.id, vu: x.vu, nom: x.nom }))), r = aRanger(noter), ajout = h("div", { class: "a-ajouter" });
  let l = [], autres = [], envoi = Promise.resolve();
  const recevoir = x => { l = x.plan; autres = x.autres; peindre(); };
  /* les gestes partent dans l'ordre où ils sont faits */
  const garder = neuf => { envoi = envoi.then(async () => { try { recevoir(await api("accueil/plan", "PUT", { sections: neuf })); oublierEcrans("accueil"); S.vues.accueil.rafraichir(); } catch (x) { annoncer(majuscule(x.message), true); recevoir(await api("accueil/plan")); } }).catch(() => {}); };
  function peindre() {
    r.poser(l);
    const lots = new Map(); for (const x of autres) lots.has(x.groupe) ? lots.get(x.groupe).push(x) : lots.set(x.groupe, [x]);
    ajout.replaceChildren(...(lots.size ? [h("h3", { class: "grand-titre" }, "Ajouter")] : []), ...[...lots].map(([g, m]) => h("div", {}, h("h4", {}, g), h("div", { class: "puces" }, m.map(x => h("button", { type: "button", onclick: () => { l.unshift({ ...x, vu: true }); autres = autres.filter(y => y !== x); peindre(); noter(l); enHaut(); annoncer(`${x.nom} est en haut de ton accueil`); } }, icone(x.icone), x.nom))))));
  }
  return { liste: r.liste, ajout, garder, lire: async () => recevoir(await api("accueil/plan")) };
}
