package cn.jianyun.mall.front;

import cn.jianyun.mall.request.MediaUploadRequest;
import cn.jianyun.mall.service.MediaUploadService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.CatalogResponses.MediaVo;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.*;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api")
@RequiredArgsConstructor
public class MediaUploadController {
    private final MediaUploadService service;
    private final SessionService auth;

    @PostMapping(value = "/media", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    ApiResponse<MediaVo> upload(@ModelAttribute MediaUploadRequest body, HttpServletRequest request, HttpServletResponse response) {
        return data(service.upload(auth.current(request, response), body));
    }
}
