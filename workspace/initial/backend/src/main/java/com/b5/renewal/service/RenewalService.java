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

/**
 * 初始 workspace 的续费服务（含缺陷）：
 * 1) 四步操作（读会员、写订单、写续费记录、更新到期时间）没有事务边界；
 * 2) 读会员未加行级锁，并发续费会互相覆盖到期时间；
 * 3) 会员状态校验放在写订单/记录之后，失败时留下脏数据。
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

    public RenewalResponse renew(long memberId, int amountCents, Long expectedVersion) {
        // 步骤 1：读取会员（无锁、独立事务）
        Member member = memberRepository.findById(memberId)
                .orElseThrow(() -> new ApiException(404, "MEMBER_NOT_FOUND", "会员不存在: " + memberId));

        if (expectedVersion != null && !expectedVersion.equals(member.getVersion())) {
            throw new ApiException(409, "RENEWAL_CONFLICT", "会员信息已更新，请刷新后重试",
                    Map.of("currentVersion", member.getVersion()));
        }

        LocalDateTime now = LocalDateTime.now().withNano(0);
        LocalDateTime before = member.getExpiresAt();
        LocalDateTime after = before.plusDays(renewalDays);
        String orderNo = newOrderNo();

        // 步骤 2：写入续费订单（独立提交）
        RenewalOrder order = new RenewalOrder();
        order.setOrderNo(orderNo);
        order.setMemberId(memberId);
        order.setAmountCents(amountCents);
        order.setExpiresAtBefore(before);
        order.setExpiresAtAfter(after);
        order.setStatus("PAID");
        order.setCreatedAt(now);
        renewalOrderRepository.save(order);

        // 步骤 3：写入续费记录（独立提交）
        RenewalRecord record = new RenewalRecord();
        record.setOrderId(order.getId());
        record.setMemberId(memberId);
        record.setExpiresAtBefore(before);
        record.setExpiresAtAfter(after);
        record.setRenewedAt(now);
        renewalRecordRepository.save(record);

        // 状态校验放错位置：订单/记录已经落库，抛出异常也不会回滚
        if (!"ACTIVE".equals(member.getStatus())) {
            throw new ApiException(422, "MEMBER_INACTIVE", "会员状态不可续费: " + member.getStatus());
        }

        // 步骤 4：更新会员到期时间（基于过期快照，并发互相覆盖）
        member.setExpiresAt(after);
        member.setVersion(member.getVersion() + 1);
        memberRepository.save(member);

        return new RenewalResponse(orderNo, memberId, amountCents, before, after, member.getVersion(), "PAID");
    }

    private static String newOrderNo() {
        return "RN-" + UUID.randomUUID().toString().replace("-", "").substring(0, 12).toUpperCase();
    }
}
