package cn.jianyun.mall.service;

import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.springframework.mock.env.MockEnvironment;
import org.springframework.mock.web.MockHttpServletResponse;

import static org.assertj.core.api.Assertions.assertThat;

class ProfileSafetyTest {
    @ParameterizedTest
    @CsvSource({
            "test,true,true",
            "test,false,false",
            "prod,true,false",
            "prod,false,false",
            "test+prod,true,false",
            "staging,true,false"
    })
    void simulatedPaymentsRequireOnlyTestAndExplicitFlag(String profiles, boolean flag, boolean sandbox) {
        var environment = new MockEnvironment().withProperty("mall.sandbox-enabled", Boolean.toString(flag));
        environment.setActiveProfiles(profiles.split("[+]"));
        var service = new SessionService(null, null, environment);
        var response = new MockHttpServletResponse();
        service.cookie(response, "local-profile-check", 60);
        assertThat(service.development()).isEqualTo(sandbox);
        assertThat(response.getHeader("Set-Cookie")).contains("HttpOnly");
        if (!sandbox) assertThat(response.getHeader("Set-Cookie")).contains("Secure");
    }
}
