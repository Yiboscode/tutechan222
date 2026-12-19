package cn.jianyun.mall;

import org.junit.jupiter.api.Test;
import org.springframework.context.annotation.ClassPathScanningCandidateComponentProvider;
import org.springframework.core.type.filter.AnnotationTypeFilter;
import org.springframework.stereotype.Controller;
import org.springframework.util.ReflectionUtils;
import org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerMapping;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashSet;
import java.util.Set;
import java.util.TreeSet;
import java.util.regex.Pattern;

import static org.assertj.core.api.Assertions.assertThat;

/** Check the compiled MVC mappings without connecting to a database or calling any payment provider. */
class ApiRoutesTest {
    private static final String PREFIX = "/mall-api";
    private static final Pattern TABLE_ROW = Pattern.compile("^\\| `((?:GET|POST|PATCH|PUT|DELETE) /[^`]+)` \\|");
    private static final Set<String> ADDITIONS = Set.of(
            "GET /admin/paper-tickets/art/{}",
            "POST /orders/settlement",
            "GET /work/me",
            "GET /work/files",
            "GET /work/files/{}",
            "POST /work/files",
            "POST /work/files/{}/remove",
            "GET /work/flows",
            "PUT /work/flows/{}",
            "GET /work/inbox",
            "GET /work/summary",
            "GET /work/riders",
            "GET /work/deliveries",
            "POST /work/deliveries/{}",
            "GET /work/deliveries/{}/receipt",
            "GET /work/staff",
            "PUT /work/staff/{}",
            "GET /work/budget",
            "PUT /work/budget",
            "POST /merchant-applications",
            "GET /merchant-applications/mine",
            "GET /merchant-applications/{}",
            "POST /merchant-applications/{}/resubmit",
            "GET /admin/merchant-applications",
            "POST /admin/merchant-applications/{}/decision",
            "POST /work/applications/preview",
            "GET /work/applications",
            "GET /work/applications/{}",
            "POST /work/applications",
            "POST /work/applications/{}/decision"
    );

    // Python and Java use different names for the same path parameters.
    private static String normalize(String route) {
        return route.replaceAll("\\{[^}]+}", "{}");
    }

    private static Set<String> legacyContract() throws IOException {
        Set<String> result = new TreeSet<>();
        for (String line : Files.readAllLines(Path.of("docs", "接口迁移清单.md"))) {
            var row = TABLE_ROW.matcher(line);
            if (row.find()) assertThat(result.add(normalize(row.group(1)))).as(line).isTrue();
        }
        assertThat(result).hasSize(156);
        return result;
    }

    // Ask Spring to merge type and method annotations, including array-valued paths and aliases.
    private static class Mappings extends RequestMappingHandlerMapping {
        Set<String> collect() throws ClassNotFoundException {
            var scanner = new ClassPathScanningCandidateComponentProvider(false);
            scanner.addIncludeFilter(new AnnotationTypeFilter(Controller.class));
            Set<String> result = new TreeSet<>();
            for (var bean : scanner.findCandidateComponents("cn.jianyun.mall")) {
                Class<?> type = Class.forName(bean.getBeanClassName(), false, getClass().getClassLoader());
                for (var method : ReflectionUtils.getUniqueDeclaredMethods(type)) {
                    var info = getMappingForMethod(method, type);
                    if (info == null) continue;
                    assertThat(info.getMethodsCondition().getMethods()).as(method.toString()).isNotEmpty();
                    for (var verb : info.getMethodsCondition().getMethods()) {
                        for (String path : info.getPatternValues()) {
                            assertThat(path).as(method.toString()).startsWith(PREFIX + "/");
                            String key = verb + " " + normalize(path.substring(PREFIX.length()));
                            assertThat(result.add(key)).as("Duplicate route %s", key).isTrue();
                        }
                    }
                }
            }
            return result;
        }
    }

    @Test
    void productionControllersKeepAllLegacyMethodsAndPaths() throws Exception {
        assertThat(new Mappings().collect()).containsAll(legacyContract());
    }

    @Test
    void orderPreviewTicketAssetsAndMobileEndpointsAreRegistered() throws Exception {
        Set<String> routes = new HashSet<>(new Mappings().collect());
        routes.removeAll(legacyContract());
        assertThat(routes).containsExactlyInAnyOrderElementsOf(ADDITIONS);
    }
}
