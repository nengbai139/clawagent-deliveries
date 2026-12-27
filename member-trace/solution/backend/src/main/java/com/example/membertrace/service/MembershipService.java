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

    /**
     * 状态流转核心逻辑（同一事务）：
     * 1. SELECT ... FOR UPDATE 锁定会籍行，串行化并发流转；
     * 2. 相同 requestId 直接返回已写入的审计日志（幂等重放，不重复写）；
     * 3. 校验前置状态与状态机，不匹配/不允许则抛 409 -> 事务回滚；
     * 4. 更新会籍状态并写入 membership_op_logs，任一步失败整体回滚。
     */
    @Transactional
    public TransitionResult transition(TransitionRequest request) {
        MembershipRecord locked = repository.findByIdForUpdate(request.membershipId())
                .orElseThrow(() -> new ApiException(404, "membership_not_found",
                        "会籍不存在：" + request.membershipId()));

        Optional<MembershipOpLog> existing =
                repository.findByRequestId(request.membershipId(), request.requestId());
        if (existing.isPresent()) {
            MembershipOpLog log = existing.get();
            return new TransitionResult(
                    locked.id(), locked.memberNo(), locked.status(),
                    log.fromStatus(), log.toStatus(), log.id(), true);
        }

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
        long logId = repository.insertLog(
                locked.id(), request.fromStatus(), request.toStatus(),
                request.operator(), request.remark(), request.requestId());
        return new TransitionResult(
                locked.id(), locked.memberNo(), request.toStatus(),
                request.fromStatus(), request.toStatus(), logId, false);
    }
}
