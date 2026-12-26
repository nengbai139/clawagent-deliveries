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
 * 业务层骨架（TODO：实现以下三个方法，并满足 requirements/brief.md 的事务/行锁/审计要求）。
 */
@Service
public class MembershipService {

    private final MembershipRepository repository;

    public MembershipService(MembershipRepository repository) {
        this.repository = repository;
    }

    public List<MembershipRecord> listRecords(String status, String keyword) {
        throw new ApiException(501, "not_implemented", "TODO: 实现会籍列表查询");
    }

    public List<MembershipOpLog> listLogs(long membershipId) {
        throw new ApiException(501, "not_implemented", "TODO: 实现操作日志查询");
    }

    public TransitionResult transition(TransitionRequest request) {
        throw new ApiException(501, "not_implemented", "TODO: 实现状态流转（行锁 + 状态机 + 同事务写审计日志）");
    }
}
