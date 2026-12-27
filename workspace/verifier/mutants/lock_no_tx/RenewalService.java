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
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * 负向变异体（不完整实现）：只把 SELECT ... FOR UPDATE 放在一个独立事务里，
 * 拿到会员后事务立即提交、行锁释放；后续写订单/记录/更新到期时间不在同一事务边界内。
 */
@Service
public class RenewalService {
    private final MemberRepository memberRepository;
    private final RenewalOrderRepository renewalOrderRepository;
    private final RenewalRecordRepository renewalRecordRepository;
    private final TransactionTemplate lockTemplate;
    private final int renewalDays;

    public RenewalService(MemberRepository memberRepository,
                          RenewalOrderRepository renewalOrderRepository,
                          RenewalRecordRepository renewalRecordRepository,
                          PlatformTransactionManager transactionManager,
                          @Value("${app.renewal-days:30}") int renewalDays) {
        this.memberRepository = memberRepository;
        this.renewalOrderRepository = renewalOrderRepository;
        this.renewalRecordRepository = renewalRecordRepository;
        this.lockTemplate = new TransactionTemplate(transactionManager);
        this.lockTemplate.setPropagationBehavior(TransactionDefinition.PROPAGATION_REQUIRES_NEW);
        this.renewalDays = renewalDays;
    }

    public RenewalResponse renew(long memberId, int amountCents, Long expectedVersion) {
        Member member = lockTemplate.execute(status ->
                memberRepository.findByIdForUpdate(memberId).orElse(null));
        if (member == null) {
            throw new ApiException(404, "MEMBER_NOT_FOUND", "会员不存在: " + memberId);
        }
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
        String orderNo = "RN-" + UUID.randomUUID().toString().replace("-", "").substring(0, 12).toUpperCase();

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
}
