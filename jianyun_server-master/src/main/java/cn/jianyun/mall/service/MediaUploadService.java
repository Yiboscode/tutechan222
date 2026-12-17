package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.MediaMapper;
import cn.jianyun.mall.model.Media;
import cn.jianyun.mall.request.MediaUploadRequest;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.utils.MediaTools;
import cn.jianyun.mall.vo.CatalogResponses.MediaVo;
import cn.jianyun.mall.work.WorkAttachments;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import javax.imageio.*;
import javax.imageio.stream.ImageInputStream;
import javax.imageio.stream.ImageOutputStream;
import java.awt.image.BufferedImage;
import java.io.*;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.nio.file.StandardCopyOption;
import java.util.*;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class MediaUploadService {
    private static final long IMAGE_LIMIT = 10L * 1024 * 1024;
    private static final long VIDEO_LIMIT = 100L * 1024 * 1024;

    private final UploadRate rate = new UploadRate();
    private final MediaTools tools;
    private final DataStore db;
    private final MediaMapper mapper;
    private final WorkAttachments attachments;

    public MediaVo upload(Map<String, Object> user, MediaUploadRequest request) {
        String kind = request.getKind();
        MultipartFile file = request.getFile();
        query(file != null);
        boolean work = kind != null && WorkAttachments.KINDS.contains(kind);
        require(work || kind != null && Set.of("image", "video", "license").contains(kind), "MEDIA_KIND", "媒体类型无效");
        if (work) {
            attachments.requireUploader(user,kind);
        } else if (!"license".equals(kind)) {
            require(Set.of("merchant", "admin", "user").contains(user.get("role")), "FORBIDDEN", "当前角色无权执行此操作", 403);
        }
        String userId = (String) user.get("id");
        require(rate.allow(userId), "RATE_LIMIT", "上传过于频繁，请稍后再试", 429);
        boolean video = "video".equals(kind);
        long limit = video ? VIDEO_LIMIT : work ? 5L * 1024 * 1024 : IMAGE_LIMIT;
        require(file.getSize() <= limit, "FILE_SIZE", "文件超过允许大小", 413);
        require(!file.isEmpty(), "FILE_EMPTY", "文件为空");
        String id = uid("m_");
        Path path = null;
        boolean stored = false;
        try {
            Path root = Path.of(System.getenv().getOrDefault("MALL_MEDIA_ROOT", "../runtime/media"));
            Files.createDirectories(root);
            Path target = root.toRealPath().resolve(id);
            try (OutputStream output = Files.newOutputStream(target, StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE);
                 InputStream input = file.getInputStream()) {
                path = target;
                byte[] buffer = new byte[1024 * 1024];
                long size = 0;
                for (int read; (read = input.read(buffer)) != -1;) {
                    size += read;
                    require(size <= limit, "FILE_SIZE", "文件超过允许大小", 413);
                    output.write(buffer, 0, read);
                }
                require(size > 0, "FILE_EMPTY", "文件为空");
            }
            byte[] header;
            try (InputStream input = Files.newInputStream(target)) {
                header = input.readNBytes(32);
            }
            String mime;
            Double duration = null;
            if (work) {
                boolean png = header.length >= 8 && header[0] == (byte)0x89 && MediaTools.matches(header, 1, "PNG\r\n\u001a\n");
                require(png || (!WorkAttachments.SIGNATURE.equals(kind)
                        && header.length>2 && (header[0]&255)==255 && (header[1]&255)==216),
                        "MEDIA_INVALID","凭证请使用 JPEG 或 PNG 图片，手写签名请使用 PNG");
                mime = normalizeImage(target);
            } else if (video) {
                Map<String, Object> settings = db.settings();
                duration = tools.video(target, header, number(settings.get("video_min_seconds")),
                        number(settings.get("video_max_seconds")), limit).duration();
                mime = "video/mp4";
            } else if ("license".equals(kind) && MediaTools.matches(header, 0, "%PDF-")) {
                mime = "application/pdf";
            } else if (MediaTools.matches(header, 0, "RIFF") && MediaTools.matches(header, 8, "WEBP")) {
                tools.webp(target);
                mime = "image/webp";
            } else {
                mime = normalizeImage(target);
            }
            long size = Files.size(target);
            require(size > 0 && size <= limit, "FILE_SIZE", "处理后图片超过允许大小", 413);
            Media row = new Media();
            row.setId(id);
            row.setUserId(userId);
            row.setKind(kind);
            row.setMime(mime);
            row.setPath(target.toString());
            row.setSizeBytes(size);
            row.setDurationSeconds(duration);
            row.setCreatedAt(now());
            db.transaction(() -> {
                mapper.insert(row);
                db.audit(userId, "media.upload", "media", id, map("kind", kind, "size_bytes", size));
                return null;
            });
            stored = true;
            return new MediaVo(id, userId, kind, mime, size, duration, row.getCreatedAt(), "/mall-api/media/" + id);
        } catch (IOException | IllegalArgumentException exception) {
            throw new Api.Error("MEDIA_INVALID", "文件校验失败，未保存", 400);
        } finally {
            if (!stored && path != null) {
                try { Files.deleteIfExists(path); }
                catch (IOException exception) {
                    org.slf4j.LoggerFactory.getLogger(getClass()).warn("Could not remove failed upload {}", id);
                }
            }
        }
    }

    private static String normalizeImage(Path file) throws IOException {
        BufferedImage image;
        String format;
        try (ImageInputStream input = ImageIO.createImageInputStream(file.toFile())) {
            Iterator<ImageReader> readers = ImageIO.getImageReaders(input);
            require(readers.hasNext(), "MEDIA_INVALID", "文件校验失败，未保存");
            ImageReader reader = readers.next();
            try {
                reader.setInput(input);
                format = reader.getFormatName().toLowerCase(Locale.ROOT);
                require(Set.of("png", "jpeg").contains(format) && (long) reader.getWidth(0) * reader.getHeight(0) <= 20_000_000,
                        "IMAGE_INVALID", "图片须为JPEG/PNG/WebP且不超过2000万像素");
                image = reader.read(0);
            } finally {
                reader.dispose();
            }
        }
        int orientation = "jpeg".equals(format) ? jpegOrientation(file) : pngOrientation(file);
        image = orient(image, orientation);
        Path output = Files.createTempFile(file.getParent(), "image-", ".normalized");
        ImageWriter writer = ImageIO.getImageWritersByFormatName(format).next();
        try {
            try (ImageOutputStream stream = ImageIO.createImageOutputStream(output.toFile())) {
                writer.setOutput(stream);
                ImageWriteParam params = writer.getDefaultWriteParam();
                if ("jpeg".equals(format)) {
                    if (image.getColorModel().getColorSpace().getType() == java.awt.color.ColorSpace.TYPE_CMYK) {
                        BufferedImage rgb = new BufferedImage(image.getWidth(), image.getHeight(), BufferedImage.TYPE_INT_RGB);
                        rgb.setRGB(0, 0, image.getWidth(), image.getHeight(), image.getRGB(0, 0, image.getWidth(), image.getHeight(),
                                null, 0, image.getWidth()), 0, image.getWidth());
                        image = rgb;
                    }
                    params.setCompressionMode(ImageWriteParam.MODE_EXPLICIT);
                    params.setCompressionQuality(.85f);
                    if (params instanceof javax.imageio.plugins.jpeg.JPEGImageWriteParam jpeg) jpeg.setOptimizeHuffmanTables(true);
                }
                writer.write(null, new IIOImage(image, null, null), params);
            }
            Files.move(output, file, StandardCopyOption.REPLACE_EXISTING);
        } finally {
            writer.dispose();
            Files.deleteIfExists(output);
        }
        return "image/" + format;
    }

    private static int jpegOrientation(Path file) throws IOException {
        try (DataInputStream input = new DataInputStream(Files.newInputStream(file))) {
            if (input.readUnsignedShort() != 0xffd8) return 1;
            while (input.readUnsignedByte() == 0xff) {
                int marker = input.readUnsignedByte();
                while (marker == 0xff) marker = input.readUnsignedByte();
                if (marker == 0xda || marker == 0xd9) return 1;
                int count = input.readUnsignedShort() - 2;
                if (count < 0) return 1;
                if (marker == 0xe1) {
                    byte[] data = input.readNBytes(count);
                    if (data.length >= 6 && MediaTools.matches(data, 0, "Exif\0\0")) return orientation(data, 6);
                } else {
                    input.skipNBytes(count);
                }
            }
            return 1;
        } catch (EOFException ignored) {
            return 1;
        }
    }

    private static int pngOrientation(Path file) throws IOException {
        try (DataInputStream input = new DataInputStream(Files.newInputStream(file))) {
            input.skipNBytes(8);
            while (true) {
                int size = input.readInt();
                int kind = input.readInt();
                if (size < 0 || kind == 0x49454e44) return 1;
                if (kind == 0x65584966 && size <= IMAGE_LIMIT) return orientation(input.readNBytes(size), 0);
                input.skipNBytes(size + 4L);
            }
        } catch (EOFException ignored) {
            return 1;
        }
    }

    private static int orientation(byte[] data, int start) {
        if (start + 8 > data.length) return 1;
        ByteBuffer tiff = ByteBuffer.wrap(data, start, data.length - start).slice();
        short order = tiff.getShort(0);
        if (order != 0x4949 && order != 0x4d4d) return 1;
        tiff.order(order == 0x4949 ? ByteOrder.LITTLE_ENDIAN : ByteOrder.BIG_ENDIAN);
        if (tiff.getShort(2) != 42) return 1;
        int directory = tiff.getInt(4);
        if (directory < 8 || directory > tiff.limit() - 2) return 1;
        int fields = Short.toUnsignedInt(tiff.getShort(directory));
        for (int index = 0; index < fields; index++) {
            long offset = directory + 2L + index * 12L;
            if (offset > tiff.limit() - 12) return 1;
            int entry = (int) offset;
            if (tiff.getShort(entry) == 0x112 && tiff.getShort(entry + 2) == 3 && tiff.getInt(entry + 4) == 1) {
                return tiff.getShort(entry + 8);
            }
        }
        return 1;
    }

    private static BufferedImage orient(BufferedImage image, int orientation) {
        if (orientation < 2 || orientation > 8) return image;
        int width = image.getWidth(), height = image.getHeight();
        boolean swap = orientation >= 5;
        BufferedImage result = new BufferedImage(swap ? height : width, swap ? width : height,
                image.getColorModel().hasAlpha() ? BufferedImage.TYPE_INT_ARGB : BufferedImage.TYPE_INT_RGB);
        for (int y = 0; y < height; y++) {
            for (int x = 0; x < width; x++) {
                int tx = switch (orientation) {
                    case 2, 3 -> width - 1 - x;
                    case 5, 8 -> y;
                    case 6, 7 -> height - 1 - y;
                    default -> x;
                };
                int ty = switch (orientation) {
                    case 3, 4 -> height - 1 - y;
                    case 5, 6 -> x;
                    case 7, 8 -> width - 1 - x;
                    default -> y;
                };
                result.setRGB(tx, ty, image.getRGB(x, y));
            }
        }
        return result;
    }

    private static final class UploadRate {
        private final Map<String, Deque<Long>> users = new HashMap<>();
        private long lastCleanup;

        synchronized boolean allow(String user) {
            long now = System.nanoTime();
            long window = java.time.Duration.ofMinutes(1).toNanos();
            if (now - lastCleanup >= window) {
                users.values().removeIf(entries -> entries.isEmpty() || now - entries.getLast() >= window);
                lastCleanup = now;
            }
            Deque<Long> history = users.computeIfAbsent(user, ignored -> new ArrayDeque<>());
            while (!history.isEmpty() && now - history.getFirst() >= window) history.removeFirst();
            if (history.size() >= 30) return false;
            history.addLast(now);
            return true;
        }
    }
}
