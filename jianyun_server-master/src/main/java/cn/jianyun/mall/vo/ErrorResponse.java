package cn.jianyun.mall.vo;

public record ErrorResponse(Detail error) {
    public ErrorResponse(String code, String message) { this(new Detail(code, message)); }

    public record Detail(String code, String message) {}
}
