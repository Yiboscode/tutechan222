package cn.jianyun.mall.request;

import cn.jianyun.mall.service.Locations;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.node.ObjectNode;

import static cn.jianyun.mall.utils.Api.*;

public final class StoreManagementRequests {
    private StoreManagementRequests() {}

    public record Point(Double latitude, Double longitude, String system) {}

    public static final class Profile extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Profile(ObjectNode fields) { super(fields); }

        public void validate() { allowOnly("name", "phone", "address", "description", "latitude", "longitude", "coord_system", "note", "service"); }
        public boolean has(String key) { return supplied(key); }
        public String name() { return text("name", 1, 200); }
        public String phone() { return cn.jianyun.mall.utils.Api.phone(selectedFields("phone")); }
        public String profile(String key) { return text(key, 0, 2000); }

        public Point point() {
            Object latitude = value("latitude");
            Object longitude = value("longitude");
            Locations.coordinates(map("latitude", latitude, "longitude", longitude));
            Object system = value("coord_system");
            require(system == null || "".equals(system) || "wgs84".equals(system) || "gcj02".equals(system),
                    "COORD_SYSTEM", "坐标系只能是 wgs84 或 gcj02");
            return new Point(latitude == null ? null : ((Number) latitude).doubleValue(),
                    longitude == null ? null : ((Number) longitude).doubleValue(), "".equals(system) ? null : (String) system);
        }
    }

    public static final class Followup extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Followup(ObjectNode fields) { super(fields); }

        public String note() { return text("note", 1, 2000); }
    }
}
