package cn.jianyun.mall.dao;

import cn.jianyun.mall.mapper.BankCardMapper;
import cn.jianyun.mall.mapper.PaymentChallengeMapper;
import cn.jianyun.mall.mapper.PaymentTradeMapper;
import cn.jianyun.mall.model.BankCard;
import cn.jianyun.mall.model.PaymentChallenge;
import cn.jianyun.mall.model.PaymentTrade;
import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Repository;

import java.util.List;

@Repository
@RequiredArgsConstructor
public class PaymentDao {
    private final BankCardMapper cards;
    private final PaymentChallengeMapper challenges;
    private final PaymentTradeMapper trades;

    private LambdaQueryWrapper<BankCard> userCards(String user, String status) {
        return Wrappers.<BankCard>lambdaQuery().eq(BankCard::getUserId, user).eq(BankCard::getStatus, status);
    }

    public void deletePendingCards(String user, long cutoff) {
        cards.delete(userCards(user, "pending").lt(BankCard::getCreatedAt, cutoff));
    }

    public List<BankCard> activeCards(String user) {
        return cards.selectList(userCards(user, "active").orderByDesc(BankCard::getCreatedAt));
    }

    public long activeCardCount(String user) {
        return cards.selectCount(userCards(user, "active"));
    }

    public boolean activeCardExists(String user, String bank, String last4) {
        return cards.exists(userCards(user, "active").eq(BankCard::getBankName, bank).eq(BankCard::getCardLast4, last4));
    }

    public BankCard card(String user, String id, boolean active) {
        return cards.selectOne(Wrappers.<BankCard>lambdaQuery().eq(BankCard::getUserId, user).eq(BankCard::getId, id)
                .eq(active, BankCard::getStatus, "active").last(active ? "" : "FOR UPDATE"));
    }

    public void insert(BankCard card) { cards.insert(card); }
    public void update(BankCard card) { cards.updateById(card); }

    public long recentChallenges(String user, long cutoff) {
        return challenges.selectCount(Wrappers.<PaymentChallenge>lambdaQuery()
                .eq(PaymentChallenge::getUserId, user).ge(PaymentChallenge::getCreatedAt, cutoff));
    }

    public PaymentChallenge challenge(String id, String user, String purpose, String entity) {
        return challenges.selectOne(Wrappers.<PaymentChallenge>lambdaQuery().eq(PaymentChallenge::getId, id)
                .eq(PaymentChallenge::getUserId, user).eq(PaymentChallenge::getPurpose, purpose)
                .eq(PaymentChallenge::getEntityId, entity).last("FOR UPDATE"));
    }

    public void insert(PaymentChallenge challenge) { challenges.insert(challenge); }
    public void update(PaymentChallenge challenge) { challenges.updateById(challenge); }

    public PaymentTrade trade(String number, String order, String provider, boolean lock) {
        return trades.selectOne(Wrappers.<PaymentTrade>lambdaQuery().eq(PaymentTrade::getOutTradeNo, number)
                .eq(order != null, PaymentTrade::getOrderId, order).eq(provider != null, PaymentTrade::getProvider, provider)
                .last(lock ? "FOR UPDATE" : ""));
    }

    public PaymentTrade latestAlipay(String order, boolean paid) {
        return trades.selectOne(Wrappers.<PaymentTrade>lambdaQuery().eq(PaymentTrade::getOrderId, order)
                .eq(PaymentTrade::getProvider, "alipay").eq(paid, PaymentTrade::getStatus, "paid")
                .orderByDesc(PaymentTrade::getCreatedAt).last("LIMIT 1"));
    }

    public void insert(PaymentTrade trade) { trades.insert(trade); }

    public void updateTrade(String id, String status, String reference, String payload, long at) {
        trades.update(null, Wrappers.<PaymentTrade>lambdaUpdate().eq(PaymentTrade::getId, id)
                .set(status != null, PaymentTrade::getStatus, status)
                .set(status != null, PaymentTrade::getProviderReference, reference)
                .set(payload != null, PaymentTrade::getResponse, payload).set(PaymentTrade::getUpdatedAt, at));
    }
}
