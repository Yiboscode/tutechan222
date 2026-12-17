package cn.jianyun.mall.work;

import cn.jianyun.mall.service.Locations;

import java.util.Map;

import static cn.jianyun.mall.utils.Api.*;

public final class DeliveryPolicy {
    private DeliveryPolicy() {}

    /** Distance can only be compared when destination and sign-in use the same datum. */
    public static Integer distance(Map<String,Object> address, Map<String,Object> check, int maxMeters) {
        Locations.coordinates(check);
        require(check.get("latitude") instanceof Number, "LOCATION", "请先获取当前位置");
        String system = string(check,"coord_system",5,5);
        require("gcj02".equals(system) || "wgs84".equals(system), "LOCATION", "定位坐标系不支持");
        if (!(address.get("latitude") instanceof Number lat) || !(address.get("longitude") instanceof Number lng)
                || address.get("coord_system") == null || address.get("coord_system").toString().isBlank()) return null;
        require(system.equals(address.get("coord_system")), "LOCATION", "请按收货地址坐标系重新定位");
        double start = Math.toRadians(lat.doubleValue());
        double end = Math.toRadians(((Number)check.get("latitude")).doubleValue());
        double delta = Math.toRadians(((Number)check.get("longitude")).doubleValue() - lng.doubleValue());
        double h = Math.pow(Math.sin((start-end)/2),2) + Math.cos(start)*Math.cos(end)*Math.pow(Math.sin(delta/2),2);
        int meters = (int)Math.round(12742000 * Math.asin(Math.sqrt(Math.min(1,h))));
        require(meters <= maxMeters,"DISTANCE","距收货点 " + meters + " 米，超出签到范围，请核对地址或上报异常",409);
        return meters;
    }

    public static int units(Object items) {
        long total = 0;
        for (Object item : (java.util.List<?>) items) total += number(((Map<?,?>) item).get("quantity"));
        return Math.toIntExact(total);
    }

    public static void at(String actual, String expected) {
        require(expected.equals(actual),"STEP","请按配送流程操作，或刷新任务进度",409);
    }
}
