package cn.jianyun.mall.service;

import cn.jianyun.mall.mapper.MediaMapper;
import cn.jianyun.mall.model.Media;
import cn.jianyun.mall.mapper.MediaReadMapper;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.work.WorkAttachments;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.core.io.FileSystemResource;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;

import static cn.jianyun.mall.utils.Api.require;

@Service
public class MediaDownloadService {
    private static final Map<String, String> EXTENSIONS = Map.of("image/jpeg", ".jpg", "image/png", ".png",
            "image/webp", ".webp", "application/pdf", ".pdf", "video/mp4", ".mp4");
    private final MediaReadMapper mapper;
    private final MediaMapper mediaMapper;
    private final SessionService auth;
    private final WorkAttachments attachments;

    public MediaDownloadService(MediaReadMapper mapper, MediaMapper mediaMapper, SessionService auth, WorkAttachments attachments) {
        this.attachments = attachments;
        this.mediaMapper = mediaMapper;
        this.mapper = mapper;
        this.auth = auth;
    }

    public ResponseEntity<FileSystemResource> download(String id, HttpServletRequest request, HttpServletResponse response) {
        Media media = mediaMapper.selectById(id);
        require(media != null, "NOT_FOUND", "媒体不存在", 404);
        boolean work = WorkAttachments.KINDS.contains(media.getKind());
        boolean visible = !work && !"license".equals(media.getKind()) && mapper.isPublic(id) != null;
        if (work) {
            attachments.requireViewer(auth.current(request,response),id);
        } else if (!visible) {
            Map<String, Object> user = auth.current(request, response);
            require("admin".equals(user.get("role")) || user.get("id").equals(media.getUserId()),
                    "FORBIDDEN", "该文件为私有材料", 403);
        }
        Path file = resolve(media.getPath());
        String mime = media.getMime();
        require(EXTENSIONS.containsKey(mime), "NOT_FOUND", "媒体格式无效", 404);
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.parseMediaType(mime));
        response.setHeader("Cache-Control", visible ? "public, max-age=600" : "private, no-store");
        headers.set("Content-Security-Policy", "sandbox; default-src 'none'");
        if ("license".equals(media.getKind()) || mime.equals("application/pdf")) {
            headers.setContentDisposition(ContentDisposition.attachment().filename(id + EXTENSIONS.get(mime)).build());
        }
        return ResponseEntity.ok().headers(headers).body(new FileSystemResource(file));
    }

    private Path resolve(String stored) {
        try {
            Path root = Path.of(System.getenv().getOrDefault("MALL_MEDIA_ROOT", "../runtime/media")).toRealPath();
            Path path = Path.of(stored).toRealPath();
            require(root.equals(path.getParent()) && Files.isRegularFile(path), "NOT_FOUND", "媒体文件缺失", 404);
            return path;
        } catch (IOException e) {
            throw new Api.Error("NOT_FOUND", "媒体文件缺失", 404);
        }
    }
}
