package com.b5.renewal.service;

import com.b5.renewal.dto.MemberView;
import com.b5.renewal.dto.RenewalHistoryView;
import com.b5.renewal.dto.RenewalOrderView;
import com.b5.renewal.exception.ApiException;
import com.b5.renewal.model.Member;
import com.b5.renewal.model.RenewalOrder;
import com.b5.renewal.repository.MemberRepository;
import com.b5.renewal.repository.RenewalOrderRepository;
import com.b5.renewal.repository.RenewalRecordRepository;
import java.util.List;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class MemberService {
    private final MemberRepository memberRepository;
    private final RenewalOrderRepository renewalOrderRepository;
    private final RenewalRecordRepository renewalRecordRepository;

    public MemberService(MemberRepository memberRepository,
                         RenewalOrderRepository renewalOrderRepository,
                         RenewalRecordRepository renewalRecordRepository) {
        this.memberRepository = memberRepository;
        this.renewalOrderRepository = renewalOrderRepository;
        this.renewalRecordRepository = renewalRecordRepository;
    }

    @Transactional(readOnly = true)
    public MemberView getMember(long memberId) {
        Member member = memberRepository.findById(memberId)
                .orElseThrow(() -> new ApiException(404, "MEMBER_NOT_FOUND", "会员不存在: " + memberId));
        return new MemberView(
                member.getId(),
                member.getName(),
                member.getStatus(),
                member.getExpiresAt(),
                member.getVersion(),
                renewalOrderRepository.countByMemberId(memberId),
                renewalRecordRepository.countByMemberId(memberId));
    }

    @Transactional(readOnly = true)
    public RenewalHistoryView getHistory(long memberId) {
        if (!memberRepository.existsById(memberId)) {
            throw new ApiException(404, "MEMBER_NOT_FOUND", "会员不存在: " + memberId);
        }
        List<RenewalOrderView> orders = renewalOrderRepository.findByMemberIdOrderByIdAsc(memberId).stream()
                .map(this::toView)
                .toList();
        return new RenewalHistoryView(memberId, orders.size(), orders);
    }

    private RenewalOrderView toView(RenewalOrder order) {
        return new RenewalOrderView(
                order.getOrderNo(),
                order.getAmountCents(),
                order.getExpiresAtBefore(),
                order.getExpiresAtAfter(),
                order.getCreatedAt());
    }
}
