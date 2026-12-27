package com.b5.renewal.service;

import com.b5.renewal.dto.RenewalResponse;
import com.b5.renewal.exception.ApiException;
import com.b5.renewal.model.Member;
import com.b5.renewal.model.RenewalOrder;
import com.b5.renewal.model.RenewalRecord;
import com.b5.renewal.repository.MemberRepository;
import com.b5.renewal.repository.RenewalOrderRepository;
import com.b5.renewal.repository.RenewalRecordRepository;
import java.time.LocalDateTime;
import java.util.Map;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * 参考解：把「校验会员 -> 写续费订单 -> 写续费记录 -> 更新到期时间」四步
 * 放进同一个 @Transactional 事务，并在事务内用 SELECT ... FOR UPDATE 锁住会员行。
 */
@Service
public class RenewalService {
    private final MemberRepository memberRepository;
    private final RenewalOrderRepository renewalOrderRepository;
    private final RenewalRecordRepository renewalRecordRepository;
    private final int renewalDays;

    public RenewalService(MemberRepository memberRepository,
                          RenewalOrderRepository renewalOrderRepository,
                          RenewalRecordRepository renewalRecordRepository,
                          @Value("${app.renewal-days:30}") int renewalDays) {
        this.memberRepository = memberRepository;
        this.renewalOrderRepository = renewalOrderRepository;
        this.renewalRecordRepository = renewalRecordRepository;
        this.renewalDays = renewalDays;
    }

    @Transactional
    public RenewalResponse renew(long memberId, int amountCents, Long expectedVersion) {
        // 行级锁覆盖到事务提交：同一会员的并发续费串行化，避免到期时间丢失更新。
        Member member = memberRepository.findByIdForUpdate(memberId)
                .orElseThrow(() -> new ApiException(404, "MEMBER_NOT_FOUND", "会员不存在: " + memberId));

        if (!"ACTIVE".equals(member.getStatus())) {
            throw new ApiException(422, "MEMBER_INACTIVE", "会员状态不可续费: " + member.getStatus());
        }
        if (expectedVersion != null && !expectedVersion.equals(member.getVersion())) {
            throw new ApiException(409, "RENEWAL_CONFLICT", "会员信息已更新，请刷新后重试",
                    Map.of("currentVersion", member.getVersion()));
        }

        LocalDateTime now = LocalDateTime.now().withNano(0);
        LocalDateTime before = member.getExpiresAt();
        LocalDateTime after = before.plusDays(renewalDays);
        String orderNo = newOrderNo();

        RenewalOrder order = new RenewalOrder();
        order.setOrderNo(orderNo);
        order.setMemberId(memberId);
        order.setAmountCents(amountCents);
        order.setExpiresAtBefore(before);
        order.setExpiresAtAfter(after);
        order.setStatus("PAID");
        order.setCreatedAt(now);
        renewalOrderRepository.save(order);

        RenewalRecord record = new RenewalRecord();
        record.setOrderId(order.getId());
        record.setMemberId(memberId);
        record.setExpiresAtBefore(before);
        record.setExpiresAtAfter(after);
        record.setRenewedAt(now);
        renewalRecordRepository.save(record);

        member.setExpiresAt(after);
        member.setVersion(member.getVersion() + 1);
        memberRepository.save(member);

        return new RenewalResponse(orderNo, memberId, amountCents, before, after, member.getVersion(), "PAID");
    }

    private static String newOrderNo() {
        return "RN-" + UUID.randomUUID().toString().replace("-", "").substring(0, 12).toUpperCase();
    }
}
