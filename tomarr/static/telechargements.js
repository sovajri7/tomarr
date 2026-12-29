import { S, api } from "./outils.js";

/* ---------- ce qui avance en ce moment : le badge du menu, et la page ouverte si elle le montre ---------- */
let suivi = null, vus = 0;
export const arreter = () => clearTimeout(suivi);
export async function suivre(relire = true) {  /* relire : la page ouverte aussi, pas seulement le badge */
  clearTimeout(suivi);
  const vue = S.ecran?.vue, ici = vue === "demandes";
  try {
    const c = await api("compte"), b = document.getElementById("compte");
    if (b) { const n = c.decider || c.nouvelles || c.route; b.hidden = !n; b.textContent = n; b.classList.toggle("urgent", c.decider > 0); b.classList.toggle("bonne", !c.decider && c.nouvelles > 0); b.title = c.decider ? "À toi de décider" : c.nouvelles ? "Du nouveau dans tes demandes" : "En route"; }
    const total = c.decider + (c.nouvelles || 0); if (relire && (ici || vue === "accueil" && (c.route || total !== vus)) && !document.querySelector(".liseuse")) await S.vues[vue].rafraichir(); vus = total;
    suivi = setTimeout(suivre, ici ? 3000 : c.route ? 6000 : 30000);
  } catch { suivi = setTimeout(suivre, 30000); }
}
