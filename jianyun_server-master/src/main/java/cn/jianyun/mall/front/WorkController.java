package cn.jianyun.mall.front;

import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.work.WorkDirectory;
import cn.jianyun.mall.work.FlowRoutes;
import cn.jianyun.mall.platform.OrderEvents;
import cn.jianyun.mall.work.WorkAttachments;
import cn.jianyun.mall.work.MobileDelivery;
import cn.jianyun.mall.work.WorkService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequiredArgsConstructor
@RequestMapping("/mall-api/work")
public class WorkController {
    private final WorkService service;
    private final WorkDirectory directory;
    private final SessionService auth;
    private final MobileDelivery delivery;
    private final WorkAttachments attachments;
    private final FlowRoutes flows;
    private final OrderEvents events;

    @GetMapping("/flows")
    ApiResponse<Map<String,Object>> flows(HttpServletRequest request,HttpServletResponse response) {
        auth.admin(request,response);
        return data(flows.rules());
    }

    @PutMapping("/flows/{kind}")
    ApiResponse<Map<String,Object>> saveFlow(@PathVariable String kind,@RequestBody Map<String,Object> body,
                                             HttpServletRequest request,HttpServletResponse response) {
        return data(flows.update(auth.admin(request,response),kind,body));
    }

    @GetMapping("/inbox")
    ApiResponse<List<Map<String,Object>>> inbox(HttpServletRequest request,HttpServletResponse response) {
        return data(events.inbox(auth.current(request,response).get("id").toString()));
    }

    @GetMapping("/deliveries/{id}/receipt")
    ApiResponse<Map<String,Object>> receipt(@PathVariable String id, HttpServletRequest request,HttpServletResponse response) {
        return data(attachments.receipt(auth.current(request,response),id));
    }

    @GetMapping("/riders")
    ApiResponse<List<Map<String,Object>>> riders(HttpServletRequest request,HttpServletResponse response) {
        return data(delivery.riders(auth.current(request,response)));
    }

    @GetMapping("/deliveries")
    ApiResponse<List<Map<String,Object>>> deliveries(@RequestParam String tab,@RequestParam(defaultValue="1") int page,
            @RequestParam(defaultValue="all") String filter,
            @RequestParam(name="order_id",defaultValue="") String orderId,
            @RequestParam(name="page_size",defaultValue="30") int size,HttpServletRequest request,HttpServletResponse response) {
        return data(delivery.tasks(auth.current(request,response),tab,filter,page,size,orderId));
    }

    @PostMapping("/deliveries/{id}")
    ApiResponse<Map<String,Object>> event(@PathVariable String id,@RequestBody Map<String,Object> body,
                                          HttpServletRequest request,HttpServletResponse response) {
        return data(delivery.act(auth.current(request,response),id,body));
    }

    @GetMapping("/me")
    ApiResponse<Map<String,Object>> me(HttpServletRequest request,HttpServletResponse response) {
        return data(directory.me(auth.current(request,response)));
    }

    @GetMapping("/summary")
    ApiResponse<Map<String,Object>> summary(@RequestParam(defaultValue="false") boolean dashboard,
                                               HttpServletRequest request, HttpServletResponse response) {
        return data(service.summary(auth.current(request, response),dashboard));
    }

    @GetMapping("/staff")
    ApiResponse<Map<String,Object>> find(@RequestParam String username,HttpServletRequest request,HttpServletResponse response) {
        auth.admin(request,response);
        return data(directory.find(username));
    }

    @PutMapping("/staff/{id}")
    ApiResponse<Map<String,Object>> assign(@PathVariable String id,@RequestBody Map<String,Object> body,
                                            HttpServletRequest request,HttpServletResponse response) {
        return data(directory.assign((String)auth.admin(request,response).get("id"),id,body));
    }

    @GetMapping("/budget")
    ApiResponse<Map<String,Object>> balance(@RequestParam(name="city_id") String city,
                                            @RequestParam String department,@RequestParam String period,
                                            HttpServletRequest request,HttpServletResponse response) {
        auth.admin(request,response);
        return data(directory.balance(city,department,period));
    }

    @PutMapping("/budget")
    ApiResponse<Map<String,Object>> budget(@RequestBody Map<String,Object> body,HttpServletRequest request,
                                           HttpServletResponse response) {
        return data(directory.budget(auth.admin(request,response),body));
    }

    @GetMapping("/applications")
    ApiResponse<List<Map<String,Object>>> list(@RequestParam(defaultValue="pending") String tab,
             @RequestParam(name="q",defaultValue="") String query,
                                              @RequestParam(defaultValue="") String kind,
             @RequestParam(defaultValue="1") int page,@RequestParam(name="page_size",defaultValue="30") int size,
             HttpServletRequest request,HttpServletResponse response) {
        return data(service.list(auth.current(request,response),tab,page,size,query,kind));
    }

    @GetMapping("/applications/{id}")
    ApiResponse<Map<String,Object>> detail(@PathVariable String id,HttpServletRequest request,HttpServletResponse response) {
        return data(service.detail(auth.current(request,response),id));
    }

    @PostMapping("/applications/preview")
    ApiResponse<Map<String,Object>> preview(@RequestBody Map<String,Object> input,HttpServletRequest request,
                                            HttpServletResponse response) {
        return data(service.preview(auth.current(request,response), input));
    }

    @PostMapping("/applications")
    ApiResponse<Map<String,Object>> create(@RequestBody Map<String,Object> input,HttpServletRequest request,
                                          HttpServletResponse response) {
        return data(service.submit(auth.current(request,response),input));
    }

    @PostMapping("/applications/{id}/decision")
    ApiResponse<Map<String,Object>> decide(@PathVariable String id,@RequestBody Map<String,Object> input,
                                           HttpServletRequest request,HttpServletResponse response) {
        return data(service.decide(auth.current(request,response),id,input));
    }
}
