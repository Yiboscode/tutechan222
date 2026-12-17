package cn.jianyun.mall.common;

import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.vo.ErrorResponse;
import jakarta.servlet.http.HttpServletRequest;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.servlet.NoHandlerFoundException;
import org.springframework.web.servlet.resource.NoResourceFoundException;

@RestControllerAdvice
public class ApiErrors {
    @ExceptionHandler(Api.Error.class)
    ResponseEntity<ErrorResponse> business(Api.Error error) {
        return error(error.status(), error.code(), error.getMessage());
    }

    @ExceptionHandler({MethodArgumentTypeMismatchException.class, HttpMessageNotReadableException.class})
    ResponseEntity<ErrorResponse> validation() {
        return error(422, "VALIDATION", "请求字段类型或格式无效");
    }

    @ExceptionHandler(org.springframework.web.multipart.MaxUploadSizeExceededException.class)
    ResponseEntity<ErrorResponse> uploadLimit() {
        return error(413, "FILE_SIZE", "上传请求超过允许大小");
    }

    @ExceptionHandler(org.springframework.web.HttpMediaTypeNotSupportedException.class)
    ResponseEntity<ErrorResponse> mediaType() {
        return validation();
    }

    @ExceptionHandler({NoHandlerFoundException.class, NoResourceFoundException.class})
    ResponseEntity<ErrorResponse> missing() {
        return error(404, "HTTP_ERROR", "Not Found");
    }

    @ExceptionHandler(HttpRequestMethodNotSupportedException.class)
    ResponseEntity<ErrorResponse> method(HttpRequestMethodNotSupportedException exception) {
        return ResponseEntity.status(405).headers(exception.getHeaders())
                .body(new ErrorResponse("HTTP_ERROR", "Method Not Allowed"));
    }

    @ExceptionHandler(DataIntegrityViolationException.class)
    ResponseEntity<ErrorResponse> conflict() {
        return error(409, "CONFLICT", "账号、小区绑定或记录已存在，或关联对象无效");
    }

    @ExceptionHandler(DataAccessException.class)
    ResponseEntity<ErrorResponse> database(DataAccessException exception) {
        LoggerFactory.getLogger(getClass()).warn("Database request failed ({})", exception.getClass().getSimpleName());
        return error(503, "DATABASE_UNAVAILABLE", "数据库暂时无法处理请求，请稍后重试");
    }

    @ExceptionHandler(Exception.class)
    ResponseEntity<ErrorResponse> unexpected(Exception exception, HttpServletRequest request) {
        LoggerFactory.getLogger(getClass()).error("Unhandled mall request at {}", request.getRequestURI(), exception);
        return error(500, "INTERNAL", "服务暂时无法完成请求，请联系管理员");
    }

    public static ResponseEntity<ErrorResponse> error(int status, String code, String message) {
        return ResponseEntity.status(status).body(new ErrorResponse(code, message));
    }
}
