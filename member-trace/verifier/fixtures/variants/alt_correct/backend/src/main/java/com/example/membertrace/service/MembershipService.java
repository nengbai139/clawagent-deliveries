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
import java.util.Optional;

/**
 * 不同正确实现（verifier 变体样例）：流程与参考解等价（锁行 → 幂等 → 校验 → 更新 → 写审计），
 * 但拆分校验/执行步骤并改用条件更新方法。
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
        MembershipRecord current = repository.lockById(request.membershipId())
                .orElseThrow(() -> new ApiException(404, "membership_not_found",
                        "会籍不存在：" + request.membershipId()));

        Optional<MembershipOpLog> replay =
                repository.findLog(request.membershipId(), request.requestId());
        if (replay.isPresent()) {
            MembershipOpLog log = replay.get();
            return new TransitionResult(current.id(), current.memberNo(), current.status(),
                    log.fromStatus(), log.toStatus(), log.id(), true);
        }

        assertTransitionAllowed(current.status(), request.fromStatus(), request.toStatus());

        int changed = repository.casStatus(current.id(), request.fromStatus(), request.toStatus());
        if (changed != 1) {
            throw new ApiException(409, "concurrent_update", "会籍状态更新冲突");
        }
        long logId = repository.addLog(current.id(), request.fromStatus(), request.toStatus(),
                request.operator(), request.remark(), request.requestId());
        return new TransitionResult(current.id(), current.memberNo(), request.toStatus(),
                request.fromStatus(), request.toStatus(), logId, false);
    }

    private static void assertTransitionAllowed(String currentStatus, String fromStatus, String toStatus) {
        if (!currentStatus.equals(fromStatus)) {
            throw new ApiException(409, "status_mismatch",
                    "当前状态 " + currentStatus + " 与请求 fromStatus=" + fromStatus + " 不一致");
        }
        if (!TransitionRules.isAllowed(fromStatus, toStatus)) {
            throw new ApiException(409, "invalid_transition",
                    "状态机不允许 " + fromStatus + " -> " + toStatus);
        }
    }
}
