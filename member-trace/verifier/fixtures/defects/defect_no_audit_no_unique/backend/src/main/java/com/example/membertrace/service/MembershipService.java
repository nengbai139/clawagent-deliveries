package com.example.membertrace.service;

import com.example.membertrace.dto.TransitionRequest;
import com.example.membertrace.dto.TransitionResult;
import com.example.membertrace.model.MembershipOpLog;
import com.example.membertrace.model.MembershipRecord;
import com.example.membertrace.repository.MembershipRepository;
import com.example.membertrace.web.ApiException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

/**
 * 故意缺陷样例 B（仅供 verifier 回归验证）：状态流转更新了会员状态，但漏写审计日志，且无幂等处理。
 */
@Service
public class MembershipService {

    private final MembershipRepository repository;

    public MembershipService(MembershipRepository repository) {
        this.repository = repository;
    }

    @Transactional(readOnly = true)
    public List<MembershipRecord> listRecords(String status, String keyword) {
        if (status != null && !status.isBlank() && !TransitionRules.isStatus(status)) {
            throw new ApiException(400, "validation_error", "status 取值非法：" + status);
        }
        return repository.findAll(status, keyword);
    }

    @Transactional(readOnly = true)
    public List<MembershipOpLog> listLogs(long membershipId) {
        if (repository.findById(membershipId).isEmpty()) {
            throw new ApiException(404, "membership_not_found", "会籍不存在：" + membershipId);
        }
        return repository.findLogs(membershipId);
    }

    @Transactional
    public TransitionResult transition(TransitionRequest request) {
        MembershipRecord locked = repository.findByIdForUpdate(request.membershipId())
                .orElseThrow(() -> new ApiException(404, "membership_not_found",
                        "会籍不存在：" + request.membershipId()));
        if (!locked.status().equals(request.fromStatus())) {
            throw new ApiException(409, "status_mismatch",
                    "当前状态为 " + locked.status() + "，与请求 fromStatus=" + request.fromStatus() + " 不一致");
        }
        if (!TransitionRules.isAllowed(request.fromStatus(), request.toStatus())) {
            throw new ApiException(409, "invalid_transition",
                    "不允许从 " + request.fromStatus() + " 流转到 " + request.toStatus());
        }
        int updated = repository.updateStatus(locked.id(), request.toStatus());
        if (updated != 1) {
            throw new ApiException(409, "concurrent_update", "会籍状态更新冲突");
        }
        // 缺陷：漏写 membership_op_logs
        return new TransitionResult(
                locked.id(), locked.memberNo(), request.toStatus(),
                request.fromStatus(), request.toStatus(), 0L, false);
    }
}
