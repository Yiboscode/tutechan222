package cn.jianyun.mall.utils;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;

import static cn.jianyun.mall.utils.Api.require;

@Component
@RequiredArgsConstructor
public class MediaTools {
    private static final List<String> LOCAL_VIDEO = List.of("-protocol_whitelist", "file", "-format_whitelist",
            "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm");
    private static final Semaphore VIDEO_SLOTS = new Semaphore(2);
    private final ObjectMapper json;

    public record Video(double duration, long size) {}

    public boolean available() { return probe() != null && encoder(probe()) != null; }

    private static Path probe() { return executable("FFPROBE", "ffprobe", null); }
    private static Path encoder(Path probe) { return executable("FFMPEG", "ffmpeg", probe); }

    public Video video(Path path, byte[] header, long low, long high, long limit) throws IOException {
        Path probe = probe();
        Path encoder = encoder(probe);
        require(probe != null, "FFPROBE_UNAVAILABLE", "视频校验组件尚未配置，未接受该文件", 503);
        require(encoder != null, "FFMPEG_UNAVAILABLE", "视频跨端转码组件尚未配置，未接受该文件", 503);
        require(matches(header, 4, "ftyp") || header.length >= 4 && header[0] == 0x1a && header[1] == 0x45
                && (header[2] & 255) == 0xdf && (header[3] & 255) == 0xa3, "VIDEO_CONTAINER", "仅支持MP4或WebM容器");
        require(VIDEO_SLOTS.tryAcquire(), "VIDEO_BUSY", "视频处理繁忙，请稍后重试", 503);
        Path converted = path.resolveSibling(path.getFileName() + ".normalizing.mp4");
        try {
            JsonNode before = metadata(probe, path, LOCAL_VIDEO);
            List<JsonNode> streams = streams(before, "video");
            require(streams.size() == 1 && resolution(streams.get(0), 3840, 2160), "VIDEO_INVALID",
                    "视频须有单一画面且分辨率不超过3840×2160");
            double duration = duration(probe, path, before);
            require(low <= duration && duration <= high, "VIDEO_DURATION", "视频时长须在" + low + "至" + high + "秒之间");
            List<String> command = new ArrayList<>(List.of(encoder.toString(), "-hide_banner", "-loglevel", "error", "-nostdin",
                    "-threads", "2", "-fflags", "+genpts"));
            command.addAll(LOCAL_VIDEO);
            command.addAll(List.of("-i", path.toString(), "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
                    "-vf", "scale=w='min(1920,iw)':h='min(1920,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
                    "-filter_threads", "1", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                    "-r", "30", "-threads", "2", "-c:a", "aac", "-b:a", "128k", "-ac", "2", "-ar", "48000",
                    "-movflags", "+faststart", "-f", "mp4", "-n", converted.toString()));
            require(run(command, 90, null, "VIDEO_TRANSCODE_TIMEOUT", "视频转码超时，文件未保存，请降低分辨率后重试", 422) == 0
                    && Files.isRegularFile(converted), "VIDEO_TRANSCODE", "视频转码失败，文件未保存", 422);
            long size = Files.size(converted);
            require(size > 0 && size <= limit, "FILE_SIZE", "转码后视频超过允许大小，文件未保存", 413);
            JsonNode output = metadata(probe, converted, LOCAL_VIDEO);
            streams = streams(output, "video");
            require(streams.size() == 1 && "h264".equals(streams.get(0).path("codec_name").asText())
                            && "yuv420p".equals(streams.get(0).path("pix_fmt").asText()) && resolution(streams.get(0), 1920, 1920)
                            && streams(output, "audio").stream().allMatch(audio -> "aac".equals(audio.path("codec_name").asText())),
                    "VIDEO_OUTPUT", "视频输出格式未通过跨端兼容检查", 422);
            double actual = duration(probe, converted, output);
            require(low <= actual && actual <= high && Math.abs(actual - duration) <= 0.5, "VIDEO_DURATION", "转码后视频时长异常，文件未保存", 422);
            Files.move(converted, path, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
            return new Video(actual, size);
        } finally {
            try { Files.deleteIfExists(converted); } finally { VIDEO_SLOTS.release(); }
        }
    }

    public void webp(Path path) throws IOException {
        Path probe = probe();
        Path decoder = executable("DWEBP", "dwebp", null);
        Path encoder = executable("CWEBP", "cwebp", null);
        require(probe != null && decoder != null && encoder != null, "MEDIA_INVALID", "文件校验失败，未保存");
        List<String> formats = List.of("-protocol_whitelist", "file", "-format_whitelist", "webp_pipe");
        JsonNode input = inspect(probe, path, formats, List.of("-show_entries", "stream=codec_type,width,height,codec_name"),
                "图片无法解码", "MEDIA_INVALID");
        List<JsonNode> streams = streams(input, "video");
        require(streams.size() == 1 && "webp".equals(streams.get(0).path("codec_name").asText())
                        && pixels(streams.get(0)) > 0 && pixels(streams.get(0)) <= 20_000_000,
                "IMAGE_INVALID", "图片须为JPEG/PNG/WebP且不超过2000万像素");
        Path intermediate = path.resolveSibling(path.getFileName() + ".decoded.png");
        Path output = path.resolveSibling(path.getFileName() + ".normalizing.webp");
        try {
            require(run(List.of(decoder.toString(), path.toString(), "-o", intermediate.toString()), 25, null,
                            "MEDIA_INVALID", "文件校验失败，未保存", 400) == 0,
                    "MEDIA_INVALID", "文件校验失败，未保存");
            require(run(List.of(encoder.toString(), "-quiet", "-lossless", "-metadata", "none", intermediate.toString(), "-o", output.toString()), 25,
                            null, "MEDIA_INVALID", "文件校验失败，未保存", 400) == 0,
                    "MEDIA_INVALID", "文件校验失败，未保存");
            Files.move(output, path, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
        } finally {
            try { Files.deleteIfExists(output); } finally { Files.deleteIfExists(intermediate); }
        }
    }

    private JsonNode metadata(Path probe, Path file, List<String> formats) throws IOException {
        return inspect(probe, file, formats, List.of("-show_entries", "format=duration:stream=codec_type,width,height,codec_name,pix_fmt"),
                "视频格式无法解码", "VIDEO_INVALID");
    }

    private double duration(Path probe, Path file, JsonNode data) throws IOException {
        double duration = data.path("format").path("duration").asDouble(0);
        if (Double.isFinite(duration) && duration > 0) return duration;
        JsonNode samples = inspect(probe, file, LOCAL_VIDEO, List.of("-select_streams", "v:0", "-read_intervals", "%+#5001",
                "-show_entries", "packet=pts_time,dts_time,duration_time"), "无法读取视频帧时间", "VIDEO_INVALID").path("packets");
        require(samples.isArray() && samples.size() > 0 && samples.size() <= 5000, "VIDEO_FRAMES", "视频帧数过多或无可读取的视频帧");
        double earliest = Double.POSITIVE_INFINITY;
        double latest = Double.NEGATIVE_INFINITY;
        for (JsonNode sample : samples) {
            double start = sample.path("pts_time").asDouble(sample.path("dts_time").asDouble(Double.NaN));
            double length = sample.path("duration_time").asDouble(0);
            if (Double.isFinite(start) && Double.isFinite(length) && length >= 0) {
                earliest = Math.min(earliest, start);
                latest = Math.max(latest, start + length);
            }
        }
        require(latest > earliest, "VIDEO_DURATION", "视频帧时间无效");
        return latest - earliest;
    }

    private JsonNode inspect(Path probe, Path file, List<String> formats, List<String> options, String error, String code) throws IOException {
        Path result = Files.createTempFile(file.getParent(), "probe-", ".json");
        try {
            List<String> command = new ArrayList<>(List.of(probe.toString(), "-v", "error"));
            command.addAll(formats);
            command.addAll(options);
            command.addAll(List.of("-of", "json", file.toString()));
            require(run(command, 25, result, "MEDIA_INVALID", "文件校验失败，未保存", 400) == 0, code, error);
            return json.readTree(result.toFile());
        } finally {
            Files.deleteIfExists(result);
        }
    }

    private static int run(List<String> command, int timeout, Path output, String code, String message, int status) throws IOException {
        Process process = new ProcessBuilder(command).redirectError(ProcessBuilder.Redirect.DISCARD)
                .redirectOutput(output == null ? ProcessBuilder.Redirect.DISCARD : ProcessBuilder.Redirect.to(output.toFile())).start();
        try {
            require(process.waitFor(timeout, TimeUnit.SECONDS), code, message, status);
            return process.exitValue();
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new IOException("Media process interrupted", exception);
        } finally {
            if (process.isAlive()) process.destroyForcibly();
        }
    }

    private static List<JsonNode> streams(JsonNode data, String type) {
        List<JsonNode> matches = new ArrayList<>();
        for (JsonNode stream : data.path("streams")) {
            if (type.equals(stream.path("codec_type").asText())) matches.add(stream);
        }
        return matches;
    }

    private static boolean resolution(JsonNode data, int maxX, int maxY) {
        int width = data.path("width").asInt();
        int height = data.path("height").asInt();
        return width > 0 && height > 0 && width <= maxX && height <= maxY;
    }

    private static long pixels(JsonNode data) { return (long) data.path("width").asInt() * data.path("height").asInt(); }

    public static boolean matches(byte[] bytes, int start, String value) {
        if (bytes.length < start + value.length()) return false;
        for (int index = 0; index < value.length(); index++) {
            if (bytes[start + index] != value.charAt(index)) return false;
        }
        return true;
    }

    private static Path executable(String variable, String command, Path sibling) {
        String configured = System.getenv(variable);
        if (configured != null && !configured.isEmpty()) return executable(Path.of(configured));
        if (sibling != null && executable(sibling.resolveSibling(command)) != null) return sibling.resolveSibling(command);
        for (String dir : System.getenv().getOrDefault("PATH", "").split(File.pathSeparator)) {
            if (dir.isEmpty()) continue;
            Path path = executable(Path.of(dir).resolve(command));
            if (path != null) return path;
        }
        return null;
    }

    private static Path executable(Path path) { return Files.isRegularFile(path) && Files.isExecutable(path) ? path.toAbsolutePath() : null; }
}
