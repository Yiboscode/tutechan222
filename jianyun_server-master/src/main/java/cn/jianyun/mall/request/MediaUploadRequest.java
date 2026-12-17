package cn.jianyun.mall.request;

import lombok.Getter;
import lombok.Setter;
import org.springframework.web.multipart.MultipartFile;

@Getter
@Setter
public final class MediaUploadRequest {
    private MultipartFile file;
    private String kind = "image";
}
