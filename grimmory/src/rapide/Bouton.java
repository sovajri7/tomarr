package rapide;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.lang.instrument.Instrumentation;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.jar.JarFile;
import java.util.jar.JarOutputStream;
import java.util.zip.ZipEntry;

/**
 * Le lien « Tomarr » dans le menu de Grimmory.
 * Au démarrage, la page d'accueil de la version installée est lue telle quelle, on y ajoute une ligne, et la copie est placée
 * devant l'originale dans la recherche des ressources. Rien n'est écrit dans Grimmory, et une mise à jour repart de sa propre page.
 */
final class Bouton {
    private static final String AVANT = "BOOT-INF/classes/static/", SCRIPT = "tomarr-bouton.js";

    static String poser(Instrumentation inst) throws Exception {
        String chemin = System.getProperty("java.class.path", "").split(File.pathSeparator)[0];
        if (!chemin.endsWith(".jar")) return "inactif, Grimmory ne démarre plus de la même façon";
        Map<String, byte[]> pages = new LinkedHashMap<>();
        try (JarFile app = new JarFile(chemin)) {
            byte[] index = lire(app, "index.html"), carte = lire(app, "ngsw.json");
            if (index == null) return "inactif, page d'accueil introuvable";
            String page = new String(index, StandardCharsets.UTF_8);
            int ou = page.lastIndexOf("</body>");
            if (ou < 0 || lire(app, SCRIPT) != null) return "inactif, la page d'accueil a changé";
            byte[] neuve = (page.substring(0, ou) + "<script src=\"" + SCRIPT + "\" defer></script>" + page.substring(ou)).getBytes(StandardCharsets.UTF_8);
            pages.put("index.html", neuve);
            if (carte != null) {  // le navigateur vérifie l'empreinte de chaque page gardée hors ligne
                String c = new String(carte, StandardCharsets.UTF_8), vieille = sha1(index);
                if (!c.contains(vieille)) return "inactif, les empreintes des pages ont changé";
                pages.put("ngsw.json", c.replace(vieille, sha1(neuve)).getBytes(StandardCharsets.UTF_8));
            }
        }
        String adresse = adresse();
        if (adresse.isEmpty()) return "éteint, TOMARR_ADRESSE est vide";
        try (var in = Bouton.class.getResourceAsStream("/correctif/bouton.js")) {
            pages.put(SCRIPT, new String(in.readAllBytes(), StandardCharsets.UTF_8).replace("@ADRESSE@", adresse).getBytes(StandardCharsets.UTF_8));
        }
        Path t = Files.createTempFile("tomarr-bouton", ".jar");
        t.toFile().deleteOnExit();
        var tout = new ByteArrayOutputStream();
        try (JarOutputStream z = new JarOutputStream(tout)) {
            for (var e : pages.entrySet()) { z.putNextEntry(new ZipEntry("static/" + e.getKey())); z.write(e.getValue()); z.closeEntry(); }
        }
        Files.write(t, tout.toByteArray());
        inst.appendToSystemClassLoaderSearch(new JarFile(t.toFile()));
        return "actif, vers " + adresse;
    }

    /** L'adresse de Tomarr : celle du fichier data/tomarr.txt s'il existe, sinon celle de la variable TOMARR_ADRESSE. Vide : pas de lien. */
    private static String adresse() throws IOException {
        Path f = Path.of("/app/data/tomarr.txt");
        String a = Files.isReadable(f) ? Files.readString(f) : System.getenv("TOMARR_ADRESSE");
        a = a == null ? "" : a.trim();
        if (!a.isEmpty() && !a.matches("https?://[A-Za-z0-9.:/_-]+")) throw new IOException("adresse de Tomarr illisible");
        return a;
    }

    private static byte[] lire(JarFile j, String nom) throws IOException {
        var e = j.getEntry(AVANT + nom);
        if (e == null) return null;
        try (var in = j.getInputStream(e)) { return in.readAllBytes(); }
    }

    private static String sha1(byte[] b) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-1").digest(b));
    }
}
