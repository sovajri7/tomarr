package rapide;

import java.io.IOException;
import java.io.OutputStream;
import java.util.Arrays;

/** Ne garde que le début de ce qu'on y écrit, puis arrête l'extraction. */
public final class Debut extends OutputStream {
    public static final class Assez extends IOException { Assez() { super("assez lu", null); } }
    private final byte[] t;
    private int n;
    public Debut(int taille) { t = new byte[taille]; }
    @Override public void write(int b) throws IOException { if (n == t.length) throw new Assez(); t[n++] = (byte) b; }
    @Override public void write(byte[] b, int de, int lon) throws IOException {
        int k = Math.min(lon, t.length - n);
        System.arraycopy(b, de, t, n, k); n += k;
        if (k < lon) throw new Assez();
    }
    public byte[] octets() { return Arrays.copyOf(t, n); }
}
