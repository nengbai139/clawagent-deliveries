package com.example.membertrace.service;

import com.example.membertrace.dto.TransitionRequest;
import com.example.membertrace.dto.TransitionResult;
import com.example.membertrace.model.MembershipOpLog;
import com.example.membertrace.model.MembershipRecord;
import com.example.membertrace.repository.MembershipRepository;
import com.example.membertrace.web.ApiException;
import org.springframework.stereotype.Service;

import java.util.List;

/**
 * 故意缺陷样例 A（仅供 verifier 回归验证）：transition 直接硬编码返回成功，不碰数据库。
 */
@Service
public class MembershipService {

    private final MembershipRepository repository;

    public MembershipService(MembershipRepository repository) {
        this.repository = repository;
    }

    public List<MembershipRecord> listRecords(String status, String keyword) {
        return repository.findAll(status, keyword);
    }

    public List<MembershipOpLog> listLogs(long membershipId) {
        if (repository.findById(membershipId).isEmpty()) {
            throw new ApiException(404, "membership_not_found", "会籍不存在：" + membershipId);
        }
        return repository.findLogs(membershipId);
    }

    public TransitionResult transition(TransitionRequest request) {
        // 缺陷：硬编码成功，不更新状态、不校验流转、不写日志
        return new TransitionResult(
                request.membershipId(), "HARDCODED", request.toStatus(),
                request.fromStatus(), request.toStatus(), 1L, false);
    }
}
