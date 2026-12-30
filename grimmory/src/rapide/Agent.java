package rapide;

import java.lang.classfile.ClassFile;
import java.lang.classfile.ClassModel;
import java.lang.classfile.MethodModel;
import java.lang.classfile.Attributes;
import java.lang.classfile.constantpool.ClassEntry;
import java.lang.classfile.constantpool.MemberRefEntry;
import java.lang.instrument.ClassFileTransformer;
import java.lang.instrument.Instrumentation;
import java.security.MessageDigest;
import java.security.ProtectionDomain;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;

/**
 * Ouverture et enregistrement rapides des mangas dans Grimmory (défaut connu : grimmory-tools/grimmory, ticket 3479).
 * Remplace deux classes au chargement :
 *  - si c'est exactement celle pour laquelle ce module a été écrit ;
 *  - ou, pour la lecture seulement (elle ne modifie aucun livre), si la nouvelle se branche de la même façon :
 *    mêmes méthodes, mêmes annotations.
 * Dans les deux cas, tout ce que la version rapide appelle doit encore exister.
 * Sinon il n'y touche pas et Grimmory démarre normalement, avec son code d'origine.
 */
public final class Agent {
    private static final Map<String, Boolean> CIBLES = Map.of(  // vrai : peut s'adapter à une classe modifiée
            "org/booklore/service/reader/CbxReaderService", true,
            "org/booklore/service/metadata/writer/CbxMetadataWriter", false);

    public static void premain(String options, Instrumentation inst) {
        try { dire("Lien Tomarr", Bouton.poser(inst), null); } catch (Throwable t) { dire("Lien Tomarr", "inactif, " + t, null); }
        CIBLES.forEach((cible, souple) -> {
            String court = cible.substring(cible.lastIndexOf('/') + 1);
            try {
                String attendue = new String(lire("/correctif/" + court + ".txt")).trim();
                byte[] neuve = lire("/correctif/" + court + ".bin");
                inst.addTransformer(new ClassFileTransformer() {
                    @Override
                    public byte[] transform(ClassLoader l, String nom, Class<?> c, ProtectionDomain d, byte[] octets) {
                        if (!cible.equals(nom)) return null;
                        try {
                            String vue = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(octets));
                            boolean meme = vue.equals(attendue);
                            if (!meme && !souple) return dire(court, "inactif, Grimmory a changé cette partie, son code d'origine est utilisé", null);
                            String ecart = ecart(meme ? null : octets, neuve, l);
                            return ecart == null ? dire(court, meme ? "actif" : "actif (Grimmory a changé cette partie, mais elle se branche de la même façon)", neuve)
                                    : dire(court, "inactif, Grimmory a changé cette partie (" + ecart + "), son code d'origine est utilisé", null);
                        } catch (Throwable t) {
                            return dire(court, "inactif, " + t, null);
                        }
                    }
                });
            } catch (Throwable t) {
                dire(court, "inactif, " + t, null);
            }
        });
    }

    private static byte[] dire(String court, String quoi, byte[] rendu) {
        System.out.println("[ouverture-rapide] " + court + " : " + quoi);
        return rendu;
    }

    private static byte[] lire(String nom) throws java.io.IOException {
        try (var in = Agent.class.getResourceAsStream(nom)) { return in.readAllBytes(); }
    }

    /** Ce qui empêche de mettre la version rapide à la place de cette classe (null : c'est celle attendue), ou null si rien ne s'y oppose. */
    static String ecart(byte[] sienne, byte[] neuve, ClassLoader l) {
        ClassModel b = ClassFile.of().parse(neuve), a = sienne == null ? b : ClassFile.of().parse(sienne);
        if (!prises(a).equals(prises(b))) {
            var plus = prises(a); plus.removeAll(prises(b));
            var moins = prises(b); moins.removeAll(prises(a));
            return ("nouveau " + plus + ", disparu " + moins).replaceAll("\\s+", " ");
        }
        Map<String, ClassModel> lues = new HashMap<>();
        lues.put(b.thisClass().asInternalName(), b);
        for (var e : b.constantPool()) {
            if (e instanceof ClassEntry x && !fourni(x.asInternalName()) && lue(x.asInternalName(), l, lues) == null) return "il manque " + x.asInternalName();
            if (e instanceof MemberRefEntry m && !fourni(m.owner().asInternalName()) && !existe(m.owner().asInternalName(), m.name().stringValue(), m.type().stringValue(), l, lues))
                return "il manque " + m.owner().asInternalName() + "." + m.name().stringValue();
        }
        return null;
    }

    /** Tout ce par quoi le reste de Grimmory tient cette classe. */
    private static Set<String> prises(ClassModel m) {
        Set<String> r = new TreeSet<>();
        r.add("extends " + m.superclass().map(ClassEntry::asInternalName).orElse(""));
        m.interfaces().forEach(i -> r.add("implements " + i.asInternalName()));
        m.findAttribute(Attributes.runtimeVisibleAnnotations()).ifPresent(x -> x.annotations().forEach(n -> r.add("@" + n)));
        for (MethodModel f : m.methods()) {
            if (f.flags().has(java.lang.reflect.AccessFlag.PRIVATE) || f.flags().has(java.lang.reflect.AccessFlag.SYNTHETIC)) continue;
            String n = f.methodName().stringValue() + f.methodType().stringValue();
            r.add(n);
            f.findAttribute(Attributes.runtimeVisibleAnnotations()).ifPresent(x -> x.annotations().forEach(k -> r.add(n + " @" + k)));
        }
        return r;
    }

    private static boolean fourni(String nom) {
        return nom.startsWith("[") || nom.startsWith("java/") || nom.startsWith("javax/") || nom.startsWith("jdk/") || nom.startsWith("rapide/");
    }

    private static ClassModel lue(String nom, ClassLoader l, Map<String, ClassModel> lues) {
        return lues.computeIfAbsent(nom, n -> {
            try (var in = l.getResourceAsStream(n + ".class")) { return in == null ? null : ClassFile.of().parse(in.readAllBytes()); }
            catch (java.io.IOException e) { return null; }
        });
    }

    private static boolean existe(String classe, String nom, String type, ClassLoader l, Map<String, ClassModel> lues) {
        if (fourni(classe)) return true;  // hérité de Java : on n'ira pas plus loin
        ClassModel m = lue(classe, l, lues);
        if (m == null) return false;
        for (var f : m.methods()) if (f.methodName().equalsString(nom) && f.methodType().equalsString(type)) return true;
        for (var f : m.fields()) if (f.fieldName().equalsString(nom) && f.fieldType().equalsString(type)) return true;
        for (var i : m.interfaces()) if (!fourni(i.asInternalName()) && existe(i.asInternalName(), nom, type, l, lues)) return true;
        String mere = m.superclass().map(ClassEntry::asInternalName).orElse(null);
        if (mere == null) return false;
        if (!mere.equals("java/lang/Object")) return existe(mere, nom, type, l, lues);
        return Set.of("toString", "hashCode", "equals", "getClass").contains(nom) || m.interfaces().stream().anyMatch(i -> fourni(i.asInternalName()));
    }
}
