import { S, h, api, annoncer, majuscule, icone, fenetre, oublierEcrans } from "./outils.js";

/* ---------- ranger son accueil : l'ordre, ce que l'on cache, ce que l'on ajoute. Chaque geste est enregistré aussitôt, et la page suit derrière ---------- */
export function rangement(enHaut) {
  const liste = h("ol", { class: "a-ranger" }), ajout = h("div", { class: "a-ajouter" });
  let l = [], autres = [], envoi = Promise.resolve();
  const recevoir = r => { l = r.plan; autres = r.autres; peindre(); };
  /* les gestes partent dans l'ordre où ils sont faits */
  const garder = neuf => { envoi = envoi.then(async () => { try { recevoir(await api("accueil/plan", "PUT", { sections: neuf })); oublierEcrans(); S.vues.accueil.rafraichir(); } catch (x) { annoncer(majuscule(x.message), true); recevoir(await api("accueil/plan")); } }).catch(() => {}); };
  const noter = () => garder(l.map(x => ({ id: x.id, vu: x.vu, nom: x.nom })));
  const deplacer = (x, k) => { const i = l.indexOf(x); if (k < 0 || k >= l.length || k === i) return false; l.splice(i, 1); l.splice(k, 0, x); return true; };
  const bouton = (signe, nom, f, plus = {}) => h("button", { type: "button", class: "rond", title: nom, "aria-label": nom, onclick: f, ...plus }, icone(signe));
  function ligne(x, k) {
    const pousser = (s, nom) => bouton(s < 0 ? "monter" : "descendre", `${nom} ${x.nom}`, () => { if (deplacer(x, l.indexOf(x) + s)) { peindre(); noter(); liste.children[l.indexOf(x)].querySelector(s < 0 ? ".vers-haut" : ".vers-bas")?.focus(); } }, { class: "rond " + (s < 0 ? "vers-haut" : "vers-bas"), disabled: s < 0 ? !k : k === l.length - 1 });
    const e = h("li", { class: x.vu ? "" : "cachee" }, h("span", { class: "poignee", onpointerdown: v => tirer(v, x, e) }, icone("glisser")), icone(x.icone), h("span", { class: "nom-section" }, x.nom), pousser(-1, "Monter"), pousser(1, "Descendre"),
      bouton(x.vu ? "oeil" : "masquer", x.vu ? `Cacher ${x.nom}` : `Montrer ${x.nom}`, () => { x.vu = !x.vu; peindre(); noter(); }, { "aria-pressed": String(x.vu) }));
    return e;
  }
  /* à la souris ou au doigt : la ligne suit, les autres s'écartent */
  function tirer(v, x, e) {
    if (v.button) return; v.preventDefault(); e.setPointerCapture(v.pointerId); e.classList.add("tiree"); let bouge = false;
    const suivre = m => { const k = [...liste.children].findIndex(y => { const r = y.getBoundingClientRect(); return m.clientY < r.top + r.height / 2; }), i = l.indexOf(x), but = k < 0 ? l.length - 1 : k > i ? k - 1 : k; if (deplacer(x, but)) { bouge = true; const la = liste.children[but > i ? but + 1 : but]; la ? liste.insertBefore(e, la) : liste.append(e); } };
    const lacher = () => { e.removeEventListener("pointermove", suivre); e.classList.remove("tiree"); if (bouge) { peindre(); noter(); } };
    e.addEventListener("pointermove", suivre); e.addEventListener("pointerup", lacher, { once: true }); e.addEventListener("pointercancel", lacher, { once: true });
  }
  function peindre() {
    liste.replaceChildren(...l.map(ligne));
    const lots = new Map(); for (const x of autres) lots.has(x.groupe) ? lots.get(x.groupe).push(x) : lots.set(x.groupe, [x]);
    ajout.replaceChildren(...(lots.size ? [h("h3", { class: "grand-titre" }, "Ajouter")] : []), ...[...lots].map(([g, m]) => h("div", {}, h("h4", {}, g), h("div", { class: "puces" }, m.map(x => h("button", { type: "button", onclick: () => { l.unshift({ ...x, vu: true }); autres = autres.filter(y => y !== x); peindre(); noter(); enHaut(); annoncer(`${x.nom} est en haut de ton accueil`); } }, icone(x.icone), x.nom))))));
  }
  return { liste, ajout, garder, lire: async () => recevoir(await api("accueil/plan")) };
}
export async function organiser() {
  const d = fenetre("Mon accueil", { class: "etroite haute organiser" }), x = rangement(() => corps.scrollTo({ top: 0, behavior: "smooth" })), corps = h("div", { class: "corps" }, x.liste, x.ajout);
  d.append(h("header", {}, h("h2", {}, "Mon accueil")), corps, h("footer", {}, h("button", { type: "button", class: "bouton", onclick: () => d.close() }, "Terminé"), h("button", { type: "button", class: "lien", onclick: () => x.garder(null) }, "Remettre comme au début")));
  try { await x.lire(); d.showModal(); } catch (y) { d.remove(); annoncer(majuscule(y.message), true); }
}
