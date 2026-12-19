package cn.jianyun.mall.front;

import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.work.WorkFiles;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.core.io.FileSystemResource;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.util.Map;
import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequiredArgsConstructor
@RequestMapping("/mall-api/work/files")
public class WorkFileController {
    private final SessionService auth;
    private final WorkFiles files;

    @GetMapping
    ApiResponse<Map<String,Object>> list(HttpServletRequest req, HttpServletResponse res) {
        res.setHeader("Cache-Control","private, no-store");
        return data(files.list(auth.current(req,res)));
    }

    @PostMapping(consumes=MediaType.MULTIPART_FORM_DATA_VALUE)
    ApiResponse<Map<String,Object>> upload(@RequestParam("file") MultipartFile file, HttpServletRequest req, HttpServletResponse res) {
        return data(files.save(auth.current(req,res),file));
    }

    @GetMapping("/{id}")
    ResponseEntity<FileSystemResource> download(@PathVariable String id, HttpServletRequest req, HttpServletResponse res) {
        return files.download(auth.current(req,res),id);
    }

    @PostMapping("/{id}/remove")
    ApiResponse<Map<String,Object>> remove(@PathVariable String id, HttpServletRequest req, HttpServletResponse res) {
        return data(files.remove(auth.current(req,res),id));
    }
}
