package cn.jianyun.mall.admin;

import cn.jianyun.mall.request.PaperTicketRequests;
import cn.jianyun.mall.service.PaperTicketService;
import cn.jianyun.mall.service.PromotionCodes;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.PaperTicketResponses.*;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.io.IOException;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api/admin")
@RequiredArgsConstructor
public class PaperTicketAdminController {
    private final PaperTicketService service;
    private final SessionService auth;

    @GetMapping("/paper-tickets/options")
    ApiResponse<Options> options(HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        return data(service.options());
    }

    @PostMapping("/paper-tickets/batches")
    ApiResponse<Batch> create(@RequestBody PaperTicketRequests.Batch body, HttpServletRequest request, HttpServletResponse response) {
        return data(service.create(admin(request, response), body));
    }

    @GetMapping("/paper-tickets/batches")
    ApiResponse<PageVo<Batch>> batches(@RequestParam(name = "store_id", defaultValue = "") String storeId,
                                       @RequestParam(defaultValue = "1") int page, @RequestParam(name = "page_size", defaultValue = "20") int size,
                                       HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        return data(service.batches(storeId, page, size));
    }

    @GetMapping("/paper-tickets")
    ApiResponse<PageVo<Ticket>> tickets(@RequestParam(name = "batch_id", defaultValue = "") String batchId,
                                          @RequestParam(defaultValue = "") String status, @RequestParam(defaultValue = "") String q,
                                          @RequestParam(defaultValue = "1") int page, @RequestParam(name = "page_size", defaultValue = "50") int size,
                                          HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        return data(service.tickets(batchId, status, q, page, size));
    }

    @PostMapping("/paper-tickets/{ticketId}/void")
    ApiResponse<Ticket> voidTicket(@PathVariable String ticketId, @RequestBody PaperTicketRequests.VoidTicket body,
                                    HttpServletRequest request, HttpServletResponse response) {
        return data(service.voidTicket(admin(request, response), ticketId, body.reason()));
    }

    @PostMapping("/paper-tickets/batches/{batchId}/void")
    ApiResponse<Batch> voidBatch(@PathVariable String batchId, @RequestBody PaperTicketRequests.VoidTicket body,
                                  HttpServletRequest request, HttpServletResponse response) {
        return data(service.voidBatch(admin(request, response), batchId, body.reason()));
    }

    @GetMapping("/paper-tickets/{ticketId}/qr")
    ResponseEntity<byte[]> image(@PathVariable String ticketId, HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        PromotionCodes.CodeImage image = service.image(ticketId);
        return ResponseEntity.ok().contentType(MediaType.parseMediaType(image.mime()))
                .header("Cache-Control", "private, max-age=3600").body(image.data());
    }

    @GetMapping("/paper-tickets/batches/{batchId}/export.csv")
    ResponseEntity<String> export(@PathVariable String batchId, HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        PaperTicketService.Export result = service.export(batchId);
        return ResponseEntity.ok().contentType(MediaType.parseMediaType("text/csv;charset=UTF-8"))
                .header("Cache-Control", "no-store").header("Content-Disposition", "attachment; filename=\"" + result.name() + "\"")
                .body(result.csv());
    }

    @GetMapping(value = "/paper-tickets/art/{asset:mascot|waves}", produces = MediaType.IMAGE_PNG_VALUE)
    ResponseEntity<byte[]> ticketArtwork(@PathVariable String asset, HttpServletRequest request,
                                         HttpServletResponse response) throws IOException {
        admin(request, response);
        var art = new ClassPathResource("paper-tickets/" + asset + ".png");
        return ResponseEntity.ok().contentType(MediaType.IMAGE_PNG)
                .header("Cache-Control", "private, max-age=3600").body(art.getContentAsByteArray());
    }

    @GetMapping("/paper-tickets/batches/{batchId}/print")
    ResponseEntity<String> print(@PathVariable String batchId, @RequestParam(defaultValue = "ticket") String layout,
                                   HttpServletRequest request, HttpServletResponse response) throws IOException {
        PaperTicketService.PrintPage page = service.print(admin(request, response), batchId, layout);
        return ResponseEntity.ok().contentType(MediaType.parseMediaType("text/html;charset=UTF-8"))
                .header("Cache-Control", "no-store").header("X-Frame-Options", "DENY")
                .header("Content-Security-Policy", "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; script-src 'nonce-"
                        + page.nonce() + "'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
                .body(page.html());
    }

    private String admin(HttpServletRequest request, HttpServletResponse response) {
        return (String) auth.admin(request, response).get("id");
    }
}
