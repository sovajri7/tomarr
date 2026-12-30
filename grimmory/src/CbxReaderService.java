package org.booklore.service.reader;

import com.github.benmanes.caffeine.cache.Cache;
import com.github.benmanes.caffeine.cache.Caffeine;
import org.booklore.exception.ApiError;
import org.booklore.model.dto.response.CbxPageDimension;
import org.booklore.model.dto.response.CbxPageInfo;
import org.booklore.model.entity.BookEntity;
import org.booklore.model.entity.BookFileEntity;
import org.booklore.model.enums.BookFileType;
import org.booklore.repository.BookRepository;
import org.booklore.service.ArchiveService;
import org.booklore.util.ArchiveUtils;
import org.booklore.util.FileUtils;
import org.springframework.stereotype.Service;

import javax.imageio.ImageIO;
import javax.imageio.ImageReader;
import javax.imageio.stream.ImageInputStream;
import java.io.ByteArrayInputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.IntStream;

@Service
public class CbxReaderService {

    private static final org.slf4j.Logger log = org.slf4j.LoggerFactory.getLogger(CbxReaderService.class);
    /** Dimensions déjà lues, une petite fiche par volume : la relecture est immédiate, même après un redémarrage. */
    private static final Path MEMOIRE = Path.of(System.getProperty("ouverture.memoire", "/app/data/cache/pages"));

    private static final String[] SUPPORTED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".heic", ".gif", ".bmp"};
    private static final int MAX_CACHE_ENTRIES = 50;
    private static final Pattern NUMERIC_PATTERN = Pattern.compile("(\\d+)|(\\D+)");
    private static final Set<String> SYSTEM_FILES = Set.of(".ds_store", "thumbs.db", "desktop.ini");
    private static final Pattern DIGIT_PATTERN = Pattern.compile("\\d+");
    /** Bytes to read from a non-ZIP archive entry for image-header dimension detection. */
    private static final int DIMENSION_PREFIX_BYTES = 64 * 1024;

    private final BookRepository bookRepository;
    private final Cache<String, CachedArchiveMetadata> archiveCache = Caffeine.newBuilder()
            .maximumSize(MAX_CACHE_ENTRIES)
            .expireAfterAccess(Duration.ofMinutes(30))
            .build();

    private final ArchiveService archiveService;

    public CbxReaderService(BookRepository bookRepository, ArchiveService archiveService) {
        this.bookRepository = bookRepository;
        this.archiveService = archiveService;
    }

    private record CachedArchiveMetadata(List<String> imageEntries, List<CbxPageDimension> pageDimensions, long lastModified) {
        CachedArchiveMetadata {
            imageEntries = List.copyOf(imageEntries);
            pageDimensions = pageDimensions != null ? List.copyOf(pageDimensions) : null;
        }
    }

    public List<Integer> getAvailablePages(Long bookId) {
        return getAvailablePages(bookId, null);
    }

    public List<Integer> getAvailablePages(Long bookId, String bookType) {
        Path cbxPath = getBookPath(bookId, bookType);
        try {
            CachedArchiveMetadata metadata = getCachedMetadata(cbxPath);
            List<String> imageEntries = metadata.imageEntries();
            return IntStream.rangeClosed(1, imageEntries.size())
                    .boxed()
                    .toList();
        } catch (IOException e) {
            log.error("Failed to read archive for book {}", bookId, e);
            throw ApiError.FILE_READ_ERROR.createException("Failed to read archive: " + e.getMessage());
        }
    }

    public List<CbxPageInfo> getPageInfo(Long bookId) {
        return getPageInfo(bookId, null);
    }

    public List<CbxPageInfo> getPageInfo(Long bookId, String bookType) {
        Path cbxPath = getBookPath(bookId, bookType);
        try {
            List<String> imageEntries = getImageEntriesFromArchiveCached(cbxPath);
            List<CbxPageInfo> pageInfoList = new ArrayList<>();
            for (int i = 0; i < imageEntries.size(); i++) {
                String entryPath = imageEntries.get(i);
                String displayName = extractDisplayName(entryPath);
                pageInfoList.add(CbxPageInfo.builder()
                        .pageNumber(i + 1)
                        .displayName(displayName)
                        .build());
            }
            return pageInfoList;
        } catch (IOException e) {
            log.error("Failed to read archive for book {}", bookId, e);
            throw ApiError.FILE_READ_ERROR.createException("Failed to read archive: " + e.getMessage());
        }
    }

    public List<CbxPageDimension> getPageDimensions(Long bookId, String bookType) {
        Path cbxPath = getBookPath(bookId, bookType);
        try {
            CachedArchiveMetadata metadata = getCachedMetadata(cbxPath);
            if (metadata.pageDimensions() != null) {
                return metadata.pageDimensions();
            }

            List<CbxPageDimension> dimensions = readDimensionsStreaming(cbxPath, metadata.imageEntries());

            CachedArchiveMetadata updatedMetadata = new CachedArchiveMetadata(metadata.imageEntries(), dimensions, metadata.lastModified());
            archiveCache.put(cbxPath.toString(), updatedMetadata);
            retenir(cbxPath, updatedMetadata);

            return dimensions;
        } catch (IOException e) {
            log.error("Failed to read page dimensions for book {}", bookId, e);
            throw ApiError.FILE_READ_ERROR.createException("Failed to read page dimensions: " + e.getMessage());
        }
    }

    /**
     * Reads image dimensions for all pages using only image headers (a few KB
     * per page) instead of loading the full image.
     */
    private List<CbxPageDimension> readDimensionsStreaming(Path cbxPath, List<String> imageEntries) {
        List<CbxPageDimension> dimensions = new ArrayList<>(imageEntries.size());
        Map<String, byte[]> debuts = lireDebuts(cbxPath, imageEntries);
        for (int i = 0; i < imageEntries.size(); i++) {
            int pageNumber = i + 1;
            String entryName = imageEntries.get(i);
            try {
                byte[] prefix = debuts.get(entryName);
                if (prefix == null) prefix = archiveService.getEntryBytesPrefix(cbxPath, entryName, DIMENSION_PREFIX_BYTES);
                try (ImageInputStream iis = new javax.imageio.stream.MemoryCacheImageInputStream(new ByteArrayInputStream(prefix))) {
                    dimensions.add(readDimensionFromImageStream(iis, pageNumber));
                    continue;
                }
            } catch (Exception e) {
                log.warn("Failed to read dimensions for page {} via bounded prefix (entry: {}): {}", pageNumber, entryName, e.getMessage());
            }
            dimensions.add(fallbackDimension(pageNumber));
        }
        return dimensions;
    }

    /**
     * Le début de chaque image, en n'ouvrant l'archive qu'une fois (l'original la rouvre à chaque page).
     * Ce qui manque ici, pour quelque raison que ce soit, est relu à la manière d'origine.
     */
    private Map<String, byte[]> lireDebuts(Path chemin, List<String> noms) {
        Map<String, byte[]> r = new HashMap<>(noms.size() * 2);
        try {
            var type = ArchiveUtils.detectArchiveType(chemin);
            if (type == ArchiveUtils.ArchiveType.ZIP) {
                try (var z = org.apache.commons.compress.archivers.zip.ZipFile.builder().setPath(chemin).get()) {
                    for (String nom : noms) {
                        var e = z.getEntry(nom);
                        if (e == null) continue;
                        try (InputStream in = z.getInputStream(e)) { r.put(nom, in.readNBytes(DIMENSION_PREFIX_BYTES)); }
                    }
                }
            }
            if (type == ArchiveUtils.ArchiveType.RAR) {
                try (var a = new com.github.junrar.Archive(chemin.toFile())) {
                    if (a.getMainHeader().isSolid()) return r;  // les pages y dépendent les unes des autres
                    Set<String> voulus = new HashSet<>(noms);
                    for (var h : a.getFileHeaders()) {
                        if (h.isDirectory() || !voulus.contains(h.getFileName()) || r.containsKey(h.getFileName())) continue;
                        var debut = new rapide.Debut(DIMENSION_PREFIX_BYTES);
                        try { a.extractFile(h, debut); } catch (Exception assez) { if (debut.octets().length < DIMENSION_PREFIX_BYTES) continue; }
                        r.put(h.getFileName(), debut.octets());
                    }
                }
            }
            if (type == ArchiveUtils.ArchiveType.SEVEN_ZIP) {
                try (var z = new org.apache.commons.compress.archivers.sevenz.SevenZFile.Builder().setPath(chemin).get()) {
                    Set<String> voulus = new HashSet<>(noms);
                    for (var e = z.getNextEntry(); e != null; e = z.getNextEntry()) {
                        if (!e.hasStream() || !voulus.contains(e.getName()) || r.containsKey(e.getName())) continue;
                        byte[] t = new byte[DIMENSION_PREFIX_BYTES]; int n = 0;
                        for (int k; n < t.length && (k = z.read(t, n, t.length - n)) > 0; ) n += k;
                        r.put(e.getName(), Arrays.copyOf(t, n));
                    }
                }
            }
        } catch (Exception | LinkageError e) {
            log.warn("Lecture groupée impossible pour {} ({}), retour à la lecture page par page", chemin.getFileName(), e.toString());
        }
        return r;
    }

    private static Path fiche(Path chemin) throws Exception {
        byte[] h = java.security.MessageDigest.getInstance("SHA-256").digest(chemin.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
        return MEMOIRE.resolve(HexFormat.of().formatHex(h, 0, 16) + ".txt");
    }

    private static String entete(Path chemin, long modifie, int pages) throws IOException {
        return "1 " + modifie + " " + Files.size(chemin) + " " + pages;
    }

    private void retenir(Path chemin, CachedArchiveMetadata m) {
        try {
            var s = new StringBuilder(entete(chemin, m.lastModified(), m.imageEntries().size()));
            for (int i = 0; i < m.imageEntries().size(); i++) {
                var d = m.pageDimensions().get(i);
                String nom = m.imageEntries().get(i);
                if (d.getWidth() <= 0 || nom.indexOf('\n') >= 0 || nom.indexOf('\r') >= 0) return;  // lecture incomplète : on ne la fige pas
                s.append('\n').append(d.getWidth()).append(' ').append(d.getHeight()).append(' ').append(nom);
            }
            Files.createDirectories(MEMOIRE);
            Path t = Files.createTempFile(MEMOIRE, "neuf", ".tmp");
            Files.writeString(t, s);
            Files.move(t, fiche(chemin), java.nio.file.StandardCopyOption.REPLACE_EXISTING, java.nio.file.StandardCopyOption.ATOMIC_MOVE);
        } catch (Exception e) {
            log.debug("Dimensions non gardées pour {} : {}", chemin.getFileName(), e.toString());
        }
    }

    /** Ce qu'on avait retenu de ce volume, ou null s'il a changé depuis. */
    private static CachedArchiveMetadata rappeler(Path chemin, long modifie) {
        try {
            Path f = fiche(chemin);
            if (!Files.exists(f)) return null;
            List<String> l = Files.readAllLines(f);
            if (l.size() < 2 || !l.get(0).equals(entete(chemin, modifie, l.size() - 1))) return null;
            List<String> noms = new ArrayList<>(l.size());
            List<CbxPageDimension> dims = new ArrayList<>(l.size());
            for (int i = 1; i < l.size(); i++) {
                String[] x = l.get(i).split(" ", 3);
                int w = Integer.parseInt(x[0]), h = Integer.parseInt(x[1]);
                noms.add(x[2]);
                dims.add(CbxPageDimension.builder().pageNumber(i).width(w).height(h).wide(w > h).build());
            }
            return new CachedArchiveMetadata(noms, dims, modifie);
        } catch (Exception e) {
            return null;
        }
    }

    private CbxPageDimension readDimensionFromImageStream(ImageInputStream iis, int pageNumber) throws IOException {
        Iterator<ImageReader> readers = ImageIO.getImageReaders(iis);
        if (readers.hasNext()) {
            ImageReader reader = readers.next();
            try {
                reader.setInput(iis, true, true);
                int width = reader.getWidth(0);
                int height = reader.getHeight(0);
                return CbxPageDimension.builder()
                        .pageNumber(pageNumber)
                        .width(width)
                        .height(height)
                        .wide(width > height)
                        .build();
            } finally {
                reader.dispose();
            }
        }
        return fallbackDimension(pageNumber);
    }

    private static CbxPageDimension fallbackDimension(int pageNumber) {
        return CbxPageDimension.builder()
                .pageNumber(pageNumber)
                .width(0)
                .height(0)
                .wide(false)
                .build();
    }

    private String extractDisplayName(String entryPath) {
        String fileName = baseName(entryPath);
        int lastDotIndex = fileName.lastIndexOf('.');
        if (lastDotIndex > 0) {
            return fileName.substring(0, lastDotIndex);
        }
        return fileName;
    }

    public void streamPageImage(Long bookId, int page, OutputStream outputStream) throws IOException {
        streamPageImage(bookId, null, page, outputStream);
    }

    public void streamPageImage(Long bookId, String bookType, int page, OutputStream outputStream) throws IOException {
        Path cbxPath = getBookPath(bookId, bookType);
        CachedArchiveMetadata metadata = getCachedMetadata(cbxPath);
        validatePageRequest(bookId, page, metadata.imageEntries());

        String entryName = metadata.imageEntries().get(page - 1);
        archiveService.transferEntryTo(cbxPath, entryName, outputStream);
    }

    private Path getBookPath(Long bookId, String bookType) {
        BookEntity bookEntity = bookRepository.findByIdForStreaming(bookId).orElseThrow(() -> ApiError.BOOK_NOT_FOUND.createException(bookId));
        if (bookType != null) {
            BookFileType requestedType = BookFileType.fromName(bookType)
                    .orElseThrow(() -> ApiError.INVALID_INPUT.createException("Invalid book type: " + bookType));
            BookFileEntity bookFile = bookEntity.getBookFiles().stream()
                    .filter(bf -> bf.getBookType() == requestedType)
                    .min(Comparator.comparingLong(BookFileEntity::getId))
                    .orElseThrow(() -> ApiError.FILE_NOT_FOUND.createException("No file of type " + bookType + " found for book"));
            return bookFile.getFullFilePath();
        }
        return FileUtils.getBookFullPath(bookEntity);
    }

    private void validatePageRequest(Long bookId, int page, List<String> imageEntries) throws FileNotFoundException {
        if (imageEntries.isEmpty()) {
            throw new FileNotFoundException("No image files found for book: " + bookId);
        }
        if (page < 1 || page > imageEntries.size()) {
            throw new FileNotFoundException("Page " + page + " out of range [1-" + imageEntries.size() + "]");
        }
    }

    private CachedArchiveMetadata getCachedMetadata(Path cbxPath) throws IOException {
        String cacheKey = cbxPath.toString();
        long currentModified = Files.getLastModifiedTime(cbxPath).toMillis();
        CachedArchiveMetadata cached = archiveCache.getIfPresent(cacheKey);
        if (cached != null && cached.lastModified() == currentModified) {
            log.debug("Cache hit for archive: {}", cbxPath.getFileName());
            return cached;
        }
        log.debug("Cache miss for archive: {}, scanning...", cbxPath.getFileName());
        CachedArchiveMetadata newMetadata = rappeler(cbxPath, currentModified);
        if (newMetadata == null) newMetadata = scanArchiveMetadata(cbxPath);
        archiveCache.put(cacheKey, newMetadata);
        return newMetadata;
    }

    private List<String> getImageEntriesFromArchiveCached(Path cbxPath) throws IOException {
        return getCachedMetadata(cbxPath).imageEntries();
    }

    private CachedArchiveMetadata scanArchiveMetadata(Path cbxPath) throws IOException {
        long lastModified = Files.getLastModifiedTime(cbxPath).toMillis();

        List<String> entries = getImageEntries(cbxPath);
        return new CachedArchiveMetadata(entries, null, lastModified);
    }

    private List<String> getImageEntries(Path cbxPath) throws IOException {
        try {
            return archiveService.streamEntryNames(cbxPath)
                    .filter(this::isImageFile)
                    .sorted(CbxReaderService::sortNaturally)
                    .toList();

        } catch (Exception e) {
            throw new IOException("Failed to read archive: " + e.getMessage(), e);
        }
    }

    private boolean isImageFile(String name) {
        if (!isContentEntry(name)) {
            return false;
        }
        String lower = name.toLowerCase().replace('\\', '/');
        for (String extension : SUPPORTED_IMAGE_EXTENSIONS) {
            if (lower.endsWith(extension)) {
                return true;
            }
        }
        return false;
    }

    private boolean isContentEntry(String name) {
        if (name == null || name.isEmpty()) {
            return false;
        }
        String normalized = name.replace('\\', '/');
        if (normalized.startsWith("__MACOSX/") || normalized.contains("/__MACOSX/")) {
            return false;
        }
        // Prevent path traversal: reject any entry whose path contains ".." as a component.
        // Checks split-by-/ to catch "foo/..", ".." alone, and not just "../" (with trailing slash).
        for (String component : normalized.split("/", -1)) {
            if ("..".equals(component)) {
                return false;
            }
        }
        String baseName = baseName(normalized).toLowerCase();
        if (baseName.startsWith("._") || !baseName.isEmpty() && baseName.charAt(0) == '.') {
            return false;
        }
        return !SYSTEM_FILES.contains(baseName);
    }

    private String baseName(String path) {
        if (path == null || path.isEmpty()) {
            return "";
        }
        int slash = Math.max(path.lastIndexOf('/'), path.lastIndexOf('\\'));
        return slash >= 0 ? path.substring(slash + 1) : path;
    }

    private static int sortNaturally(String s1, String s2) {
        Matcher m1 = NUMERIC_PATTERN.matcher(s1);
        Matcher m2 = NUMERIC_PATTERN.matcher(s2);
        while (m1.find() && m2.find()) {
            String part1 = m1.group();
            String part2 = m2.group();
            if (DIGIT_PATTERN.matcher(part1).matches() && DIGIT_PATTERN.matcher(part2).matches()) {
                // un code-barres à 13 chiffres dans un nom de page ne tient pas dans un entier : l'original refuse alors tout le volume
                int cmp = new java.math.BigInteger(part1).compareTo(new java.math.BigInteger(part2));
                if (cmp != 0) return cmp;
            } else {
                int cmp = part1.compareToIgnoreCase(part2);
                if (cmp != 0) return cmp;
            }
        }
        return s1.compareToIgnoreCase(s2);
    }
}
