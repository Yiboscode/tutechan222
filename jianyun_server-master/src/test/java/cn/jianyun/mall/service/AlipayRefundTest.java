package cn.jianyun.mall.service;

import cn.jianyun.mall.utils.Api;
import com.fasterxml.jackson.databind.node.JsonNodeFactory;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.NullAndEmptySource;
import org.junit.jupiter.params.provider.ValueSource;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class AlipayRefundTest {
    private static final String SUBMIT = "alipay.trade.refund";
    private static final String QUERY = "alipay.trade.fastpay.refund.query";
    private static final Map<String, String> LOOKUP = Map.of("out_trade_no", "A1", "out_request_no", "R1");

    private static ObjectNode receipt() {
        return JsonNodeFactory.instance.objectNode().put("code", "10000").put("out_trade_no", "A1")
                .put("trade_no", "T1").put("fund_change", "Y").put("refund_fee", "0.01");
    }

    private static ObjectNode confirmation() {
        return JsonNodeFactory.instance.objectNode().put("code", "10000").put("out_trade_no", "A1")
                .put("trade_no", "T1").put("out_request_no", "R1")
                .put("refund_status", "REFUND_SUCCESS").put("refund_amount", "0.01");
    }

    private static String refund(ObjectNode receipt, ObjectNode query) {
        return AlipayGateway.submitRefund("A1", "T1", 1L, "R1", "退款", (method, body) -> {
            if (SUBMIT.equals(method)) return receipt;
            assertThat(method).isEqualTo(QUERY);
            assertThat(body).isEqualTo(LOOKUP);
            assertThat(query).as("unexpected refund query").isNotNull();
            return query;
        });
    }

    @Test void directOneCentRefundRequiresFundsToChangeAndUsesTheOriginalPayment() {
        String result = AlipayGateway.submitRefund("A1", "T1", 1L, "R1", "退款", (method, body) -> {
            assertThat(method).isEqualTo(SUBMIT);
            assertThat(body).isEqualTo(Map.of("out_trade_no", "A1", "out_request_no", "R1",
                    "refund_amount", "0.01", "refund_reason", "退款"));
            return receipt();
        });
        assertThat(result).isEqualTo("T1:R1");
    }

    @ParameterizedTest
    @CsvSource({"code,40004", "trade_no,T2", "out_trade_no,A2", "out_request_no,R2",
            "fund_change,UNKNOWN", "refund_fee,0.00", "refund_fee,0.001", "refund_fee,-0.01"})
    void inconsistentReceiptIsNotSuccess(String field, String value) {
        assertThatThrownBy(() -> refund(receipt().put(field, value), null)).isInstanceOf(Api.Error.class);
    }

    @Test void missingAmountCannotBeInferredFromTheRequestedAmount() {
        ObjectNode response = receipt();
        response.remove("refund_fee");
        assertThatThrownBy(() -> refund(response, null)).isInstanceOf(Api.Error.class);
    }

    @ParameterizedTest
    @NullAndEmptySource
    @ValueSource(strings = {"N"})
    void noClearFundsChangeRequiresConfirmationOfThisRequest(String change) {
        ObjectNode response = receipt();
        if (change == null) response.remove("fund_change");
        else response.put("fund_change", change);
        assertThatThrownBy(() -> refund(response, confirmation().put("refund_status", "PROCESSING")))
                .isInstanceOf(Api.Error.class);
        assertThat(refund(response, confirmation())).isEqualTo("T1:R1");
    }

    @Test void largerCumulativeRefundIsNotTheAmountOfThisPartialRefund() {
        ObjectNode cumulative = receipt().put("refund_fee", "6.51");
        assertThatThrownBy(() -> refund(cumulative, confirmation().put("refund_amount", "6.51")))
                .isInstanceOf(Api.Error.class);
        assertThat(refund(cumulative, confirmation())).isEqualTo("T1:R1");
    }

    @ParameterizedTest
    @CsvSource({"code,40004", "refund_status,REFUND_FAIL", "trade_no,T2", "out_trade_no,A2",
            "out_request_no,R2", "refund_amount,0.02", "refund_amount,0.010", "refund_amount,1e-2"})
    void queryMustMatchTheRequestIncludingTheAmount(String field, String value) {
        assertThatThrownBy(() -> refund(receipt().put("fund_change", "N"), confirmation().put(field, value)))
                .isInstanceOf(Api.Error.class);
    }

    @Test void retryKeepsTheSameNumberAndAmountAfterAnInconclusiveQuery() {
        List<Map<String, String>> submissions = new ArrayList<>();
        java.util.function.Supplier<String> retry = () ->
                AlipayGateway.submitRefund("A1", "T1", 1L, "R1", "退款", (method, body) -> {
                    if (SUBMIT.equals(method)) {
                        submissions.add(body);
                        return receipt().put("fund_change", "N");
                    }
                    assertThat(method).isEqualTo(QUERY);
                    assertThat(body).isEqualTo(LOOKUP);
                    return submissions.size() == 1 ? JsonNodeFactory.instance.objectNode().put("code", "10000")
                            : confirmation();
                });
        assertThatThrownBy(() -> retry.get()).isInstanceOf(Api.Error.class);
        assertThat(retry.get()).isEqualTo("T1:R1");
        assertThat(submissions).hasSize(2);
        assertThat(submissions.get(0)).isEqualTo(submissions.get(1));
    }
}
