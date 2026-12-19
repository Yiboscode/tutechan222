package cn.jianyun.mall.mapper;

import cn.jianyun.mall.model.Order;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;
import java.util.Map;

@Mapper
public interface OrderWorkflowMapper {
    long redeemedWaterQuantity(@Param("user") Object user);

    List<Map<String, Object>> paidTickets(@Param("user") Object user);

    String availableGiftProduct(@Param("city") Object city);

    List<Map<String, Object>> expiredOrders(@Param("now") long now);

    Integer hasExpiredOrder(@Param("now") long now);

    int queueProfitSharing(@Param("id") Object id, @Param("orderId") Object orderId, @Param("now") long now);

    Integer hasCommunityStore(@Param("store") Object store, @Param("city") Object city, @Param("community") Object community);

    String lockInventoryActor(@Param("actor") Object actor);

    Long lockProductStock(@Param("productId") Object productId);

    Map<String, Object> approvedProduct(@Param("productId") Object productId, @Param("lock") boolean lock);

    Order findOrder(@Param("id") Object id, @Param("lock") boolean lock);

    long countOrders(@Param("role") String role, @Param("owner") Object owner,
                     @Param("status") String status, @Param("kind") String kind);

    List<Map<String, Object>> orderRows(@Param("role") String role, @Param("owner") Object owner,
                          @Param("status") String status, @Param("kind") String kind,
                          @Param("limit") int limit, @Param("offset") long offset);

    long countRefunds(@Param("role") String role, @Param("owner") Object owner, @Param("status") String status);

    List<Map<String, Object>> refundOrders(@Param("role") String role, @Param("owner") Object owner,
                                            @Param("status") String status, @Param("limit") int limit,
                                            @Param("offset") long offset);

    String findRuleSnapshot(@Param("orderId") Object orderId);

    List<Map<String, Object>> orderExtras(@Param("ids") List<String> ids);

    List<Map<String, Object>> findRefunds(@Param("ids") List<String> ids);

    List<Map<String, Object>> logisticsEvents(@Param("ids") List<String> ids);

    long redeemedTicketCount(@Param("orderId") Object orderId);

    Long voidedTicketCount(@Param("orderId") Object orderId);

    List<Map<String, Object>> completedWaterOrders(@Param("userId") Object userId);

    long claimedGiftCount(@Param("userId") Object userId);

    String activeAddressCity(@Param("addressId") Object addressId, @Param("userId") Object userId);

    List<Map<String, Object>> followups(@Param("ids") List<String> ids);

    int cancelOrder(@Param("orderId") Object orderId);

    int releaseGiftClaim(@Param("orderId") Object orderId);

    Integer paymentReferenceExists(@Param("provider") String provider, @Param("reference") String reference);

    int confirmPayment(@Param("paidAt") long paidAt, @Param("reference") String reference,
                       @Param("provider") String provider, @Param("id") String id);

    int linkLatePaymentRefund(@Param("id") String id, @Param("refundId") String refundId);

    Integer sandboxReferenceExists(@Param("reference") String reference);

    int confirmSandboxPayment(@Param("paidAt") long paidAt,
                              @Param("reference") String reference,
                              @Param("orderId") Object orderId);

    int increaseSalesCount(@Param("quantity") Object quantity, @Param("productId") Object productId);

    Map<String, Object> profitSharingRoute(@Param("orderId") Object orderId);

    Map<String, Object> profitSharingReceiver(@Param("ownerType") Object ownerType, @Param("ownerId") Object ownerId);

    int insertProfitSharingOrder(@Param("orderId") Object orderId,
                                 @Param("mode") String mode,
                                 @Param("merchantId") String merchantId,
                                 @Param("maxBps") Object maxBps,
                                 @Param("approvalReference") Object approvalReference,
                                 @Param("snapshot") String snapshot,
                                 @Param("outOrderNo") Object outOrderNo,
                                 @Param("status") Object status,
                                 @Param("updatedAt") long updatedAt);

    Integer settlementExists(@Param("orderId") Object orderId);

    int insertSettlement(@Param("orderId") Object orderId,
                         @Param("allocations") String allocations,
                         @Param("amount") long amount,
                         @Param("createdAt") long createdAt);

    int completeOrder(@Param("settledAt") long settledAt,
                      @Param("receivedAt") long receivedAt,
                      @Param("completedAt") long completedAt,
                      @Param("orderId") Object orderId);

    int completeGiftClaim(@Param("orderId") Object orderId);

    int insertLedgerEntry(@Param("id") String id,
                          @Param("eventKey") Object eventKey,
                          @Param("orderId") Object orderId,
                          @Param("ownerType") Object ownerType,
                          @Param("ownerId") Object ownerId,
                          @Param("amount") Object amount,
                          @Param("kind") Object kind,
                          @Param("note") String note,
                          @Param("createdAt") long createdAt);

    Map<String, Object> findProfitSharingOrder(@Param("orderId") Object orderId);

    int insertProfitSharingLine(@Param("orderId") Object orderId,
                                @Param("ownerType") Object ownerType,
                                @Param("ownerId") Object ownerId,
                                @Param("receiverType") Object receiverType,
                                @Param("account") Object account,
                                @Param("amount") Object amount,
                                @Param("status") Object status);

    int queueProfitSharingOrder(@Param("updatedAt") long updatedAt, @Param("orderId") Object orderId);


    int insertInventoryEntry(@Param("id") String id,
                             @Param("productId") Object productId,
                             @Param("delta") long delta,
                             @Param("beforeStock") Object beforeStock,
                             @Param("afterStock") long afterStock,
                             @Param("reason") String reason,
                             @Param("actorId") Object actorId,
                             @Param("orderId") Object orderId,
                             @Param("createdAt") long createdAt);

    Map<String, Object> checkoutDestination(@Param("addressId") Object addressId, @Param("userId") Object userId);


    int insertRuleSnapshot(@Param("orderId") Object orderId, @Param("rules") String rules);

    int reserveGiftClaim(@Param("orderId") Object orderId, @Param("userId") Object userId);

    String lockCartOwner(@Param("userId") Object userId);

    Long lockCartQuantity(@Param("userId") Object userId, @Param("productId") Object productId);

    int reduceCartItem(@Param("userId") Object userId, @Param("productId") Object productId,
                       @Param("quantity") long quantity);

    int removeCartItem(@Param("userId") Object userId, @Param("productId") Object productId);

    Map<String, Object> findIdempotency(@Param("scope") String scope,
                                        @Param("userId") Object userId,
                                        @Param("key") Object key);

    int claimCheckout(@Param("scope") String scope, @Param("userId") Object userId, @Param("key") Object key,
                      @Param("hash") String hash, @Param("createdAt") long createdAt);

    int saveCheckout(@Param("scope") String scope, @Param("userId") Object userId, @Param("key") Object key,
                     @Param("hash") String hash, @Param("response") String response);

    int insertIdempotency(@Param("scope") String scope,
                          @Param("userId") Object userId,
                          @Param("key") Object key,
                          @Param("hash") String hash,
                          @Param("response") String response,
                          @Param("createdAt") long createdAt);

    String leveledReferrerId(@Param("userId") Object userId);

    int saveReview(@Param("review") String review, @Param("orderId") Object orderId);
}
