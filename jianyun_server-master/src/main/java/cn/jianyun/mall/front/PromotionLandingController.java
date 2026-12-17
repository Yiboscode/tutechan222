package cn.jianyun.mall.front;

import cn.jianyun.mall.service.PromotionCodes;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.Arrays;

@RestController
@RequestMapping("/mall-api")
public class PromotionLandingController {
    @GetMapping("/qr/{prefix}/{code}")
    ResponseEntity<String> landing(@PathVariable String prefix, @PathVariable String code) {
        String title = PromotionCodes.valid(code)
                ? Arrays.stream(PromotionCodes.Kind.values()).filter(kind -> kind.prefix.equals(prefix))
                        .map(kind -> kind.title).findFirst().orElse("二维码无效")
                : "二维码无效";
        String html = """
                <!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
                <title>澧沄臻品商城</title><style>body{margin:0;font:16px/1.7 -apple-system,'PingFang SC','Microsoft YaHei',sans-serif;background:#f4f5f7;color:#1d2129}
                main{max-width:420px;margin:18vh auto;padding:32px 28px;background:#fff;border-radius:16px;text-align:center}h1{font-size:20px;margin:0 0 12px}p{color:#4e5969;margin:6px 0}</style></head>
                <body><main><h1>澧沄臻品商城</h1><p>%s</p><p>请使用<strong>微信</strong>扫描此二维码，打开小程序继续。</p></main></body></html>
                """.formatted(title);
        return ResponseEntity.ok().contentType(MediaType.parseMediaType("text/html;charset=UTF-8"))
                .header("Cache-Control", "public, max-age=300").header("Referrer-Policy", "no-referrer")
                .header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
                .body(html);
    }
}
