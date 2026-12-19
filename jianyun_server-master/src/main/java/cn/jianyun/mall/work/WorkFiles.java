package cn.jianyun.mall.work;

import org.springframework.transaction.support.TransactionTemplate;
import cn.jianyun.mall.utils.Api;
import lombok.RequiredArgsConstructor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.env.Environment;
import org.springframework.core.io.FileSystemResource;
import org.springframework.http.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.*;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.dao.DataStore.uid;
import static cn.jianyun.mall.utils.Api.*;

/** Owner-only office files. Storage paths are never client input and never part of the public static tree. */
@Service
@RequiredArgsConstructor
public class WorkFiles {
    static final long MIB = 1024L * 1024;
    static final long PER_ACCOUNT = 512 * MIB;
    static final int MAX_FILES = 200;
    private static final Logger LOG = LoggerFactory.getLogger(WorkFiles.class);
    private final WorkDirectory directory;
    private final TransactionTemplate transaction;
    private final JdbcTemplate jdbc;
    private final Environment env;

    private String owner(Map<String,Object> user) {
        require(!env.getProperty("liyun.preview.enabled", Boolean.class, false), "PREVIEW", "预览站不保存个人文件", 403);
        require("admin".equals(user.get("role")) || !directory.staff(user).duties().isEmpty(),
                "FORBIDDEN", "请先开通办公岗位", 403);
        return user.get("id").toString();
    }

    private Path directory() throws IOException {
        Path base = Path.of(env.getProperty("MALL_MEDIA_ROOT", "../runtime/media"));
        Path root = Files.createDirectories(base).toRealPath();
        Path dir = Files.createDirectories(root.resolve("office-files")).toRealPath();
        if (!root.equals(dir.getParent()) || !dir.equals(root.resolve("office-files"))) throw new IOException();
        return dir;
    }

    private static Path file(Path dir, String id) {
        require(id != null && id.matches("wf_[0-9a-f]{32}"), "NOT_FOUND", "文件不存在", 404);
        Path file = dir.resolve(id);
        require(Files.isRegularFile(file, LinkOption.NOFOLLOW_LINKS), "NOT_FOUND", "文件不存在", 404);
        return file;
    }

    static String format(String name, byte[] h) {
        String ext = name.substring(name.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT);
        String prefix = HexFormat.of().formatHex(h);
        boolean ok = switch(ext) {
            case "png" -> prefix.startsWith("89504e470d0a1a0a");
            case "jpg", "jpeg" -> prefix.startsWith("ffd8ff");
            case "webp" -> prefix.matches("52494646.{8}57454250.*");
            case "gif" -> prefix.startsWith("474946383761") || prefix.startsWith("474946383961");
            case "pdf" -> prefix.startsWith("255044462d");
            case "docx","xlsx","pptx" -> prefix.startsWith("504b0304");
            case "mp4", "mov" -> prefix.matches(".{8}66747970.*");
            case "txt","csv" -> !new String(h, StandardCharsets.ISO_8859_1).contains("\0");
            default -> false;
        };
        require(ok, "FILE_FORMAT", "不支持此格式，或文件内容与扩展名不符", 400);
        return ext;
    }

    public Map<String,Object> list(Map<String,Object> user) {
        String account = owner(user);
        var files = jdbc.queryForList("""
            SELECT id, filename AS name, file_size AS bytes, sha256, created_at
            FROM work_files WHERE owner_id=? ORDER BY created_at DESC,id DESC LIMIT 200
            """,account);
        long used = files.stream().mapToLong(f -> ((Number) f.get("bytes")).longValue()).sum();
        return map("items",files, "used",used, "quota",PER_ACCOUNT, "max_files", MAX_FILES);
    }

    public Map<String,Object> save(Map<String,Object> user, MultipartFile input) {
        String account = owner(user);
        require(input != null && !input.isEmpty(), "FILE_EMPTY", "请选择有内容的文件", 400);
        String name = textValue(input.getOriginalFilename(),"文件名",3,150);
        require(!name.matches("(?s).*[\\\\/:*?\"<>|\\p{Cc}\\p{Cf}].*") && !name.startsWith(".") && name.contains("."),
                "FILE_NAME","文件名不符合要求",400);
        String id = uid("wf_");
        Path candidate = null;
        boolean committed = false;
        try (InputStream src = new BufferedInputStream(input.getInputStream())) {
            src.mark(64);
            String ext = format(name, src.readNBytes(32));
            src.reset();
            long size = input.getSize();
            long limit = Set.of("mp4","mov").contains(ext) ? 100 * MIB : 12 * MIB;
            require(size > 0 && size <= limit, "FILE_SIZE","视频最大 100 MB，其他文件最大 12 MB",413);
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            Path target = directory().resolve(id);
            long bytes = 0;
            try (var out = Files.newOutputStream(target, StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE)) {
                candidate = target;
                byte[] buffer = new byte[65536];
                for (int n; (n=src.read(buffer))!=-1; ) {
                    bytes += n;
                    require(bytes <= size,"FILE_SIZE","文件长度不符",400);
                    out.write(buffer,0,n);
                    digest.update(buffer,0,n);
                }
            }
            require(bytes == size,"FILE_SIZE","文件未完整接收",400);
            String sha = HexFormat.of().formatHex(digest.digest());
            var result = transaction.execute(status -> {
                // Serialize only the short accounting step. Never hold a database lock while receiving bytes.
                require(!jdbc.queryForList("SELECT id FROM users WHERE id=? AND active=1 FOR UPDATE",account).isEmpty(),
                        "FORBIDDEN","账号已停用",403);
                require("admin".equals(user.get("role")) || !directory.lockStaff(user,false).duties().isEmpty(),
                        "FORBIDDEN","当前账号已无办公岗位",403);
                var existing = jdbc.queryForList("""
                     SELECT id,filename AS name,file_size AS bytes,sha256,created_at
                     FROM work_files WHERE owner_id=? AND sha256=?""",account,sha);
                if (!existing.isEmpty()) return existing.get(0);
                var totals = jdbc.queryForMap("SELECT COUNT(*) AS n,COALESCE(SUM(file_size),0) AS used FROM work_files WHERE owner_id=?",account);
                require(((Number)totals.get("n")).intValue() < MAX_FILES
                        && ((Number)totals.get("used")).longValue()+size <= PER_ACCOUNT,
                        "FILE_QUOTA","文件区空间不足，请整理后再上传",409);
                long at = now();
                jdbc.update("INSERT INTO work_files(id,owner_id,filename,file_size,sha256,created_at) VALUES (?,?,?,?,?,?)",
                        id,account,name,size,sha,at);
                return map("id",id,"name",name,"bytes",size,"sha256",sha,"created_at",at);
            });
            committed = id.equals(result.get("id"));
            return result;
        } catch (IOException | NoSuchAlgorithmException ex) {
            throw new Api.Error("FILE_STORE","服务器未能保存文件，请稍后重试",503);
        } finally {
            if (!committed && candidate != null) cleanup(candidate);
        }
    }

    private static void cleanup(Path path) {
        try { Files.deleteIfExists(path); }
        catch (IOException ex) { LOG.warn("Private file cleanup pending, id={}", path.getFileName()); }
    }

    public ResponseEntity<FileSystemResource> download(Map<String,Object> user, String id) {
        String account = owner(user);
        var rows = jdbc.queryForList("SELECT filename,file_size FROM work_files WHERE owner_id=? AND id=?",account,id);
        require(!rows.isEmpty(),"NOT_FOUND","文件不存在",404);
        try {
            Path path = file(directory(),id);
            require(Files.size(path) == ((Number)rows.get(0).get("file_size")).longValue(),
                    "FILE_INVALID","服务器文件不完整",503);
            String name = rows.get(0).get("filename").toString();
            return ResponseEntity.ok().cacheControl(CacheControl.noStore().cachePrivate())
                   .header("Content-Security-Policy","sandbox; default-src 'none'")
                   .header(HttpHeaders.CONTENT_DISPOSITION, ContentDisposition.attachment().filename(name,StandardCharsets.UTF_8).build().toString())
                   .contentType(MediaType.APPLICATION_OCTET_STREAM).body(new FileSystemResource(path));
        } catch (IOException ex) {
            throw new Api.Error("FILE_STORE","文件区暂不可用",503);
        }
    }

    public Map<String,Object> remove(Map<String,Object> user, String id) {
        String account = owner(user);
        try {
            require(id.matches("wf_[0-9a-f]{32}"),"NOT_FOUND","文件不存在",404);
            Path candidate = directory().resolve(id);
            require(jdbc.update("DELETE FROM work_files WHERE owner_id=? AND id=?",account,id)==1,
                    "NOT_FOUND","文件不存在",404);
            cleanup(candidate);
            return map("id",id);
        } catch (IOException ex) {
            throw new Api.Error("FILE_STORE","文件区暂不可用",503);
        }
    }
}
