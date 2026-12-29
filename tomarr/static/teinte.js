/* avant tout affichage : la teinte choisie la dernière fois */
try { document.documentElement.dataset.theme = localStorage.getItem("tomarr-teinte") || "sombre"; } catch { document.documentElement.dataset.theme = "sombre"; }
/* qui est là ? demandé tout de suite, pendant que le reste se charge */
window.tomarrEtat = fetch("/api/etat").catch(() => null);
