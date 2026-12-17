package cn.jianyun.mall.front;

import cn.jianyun.mall.service.MediaDownloadService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.http.ResponseEntity;
import org.springframework.core.io.FileSystemResource;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api/media")
public class MediaDownloadController {
    private final MediaDownloadService service;

    public MediaDownloadController(MediaDownloadService service) {
        this.service = service;
    }

    @GetMapping("/{id}")
    ResponseEntity<FileSystemResource> download(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        return service.download(id, request, response);
    }
}
