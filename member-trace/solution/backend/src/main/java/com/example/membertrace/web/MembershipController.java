package com.example.membertrace.web;

import com.example.membertrace.dto.TransitionRequest;
import com.example.membertrace.dto.TransitionResult;
import com.example.membertrace.model.MembershipOpLog;
import com.example.membertrace.model.MembershipRecord;
import com.example.membertrace.service.MembershipService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api")
public class MembershipController {

    private final MembershipService membershipService;

    public MembershipController(MembershipService membershipService) {
        this.membershipService = membershipService;
    }

    @GetMapping("/health")
    public ApiResponse<Map<String, Object>> health() {
        return ApiResponse.ok(Map.of("status", "UP", "service", "member-trace"));
    }

    @GetMapping("/membership/records")
    public ApiResponse<List<MembershipRecord>> records(
            @RequestParam(required = false) String status,
            @RequestParam(required = false) String keyword) {
        return ApiResponse.ok(membershipService.listRecords(status, keyword));
    }

    @GetMapping("/membership/records/{id}/logs")
    public ApiResponse<List<MembershipOpLog>> logs(@PathVariable("id") long id) {
        return ApiResponse.ok(membershipService.listLogs(id));
    }

    @PostMapping("/membership/transition")
    public ApiResponse<TransitionResult> transition(@RequestBody(required = false) TransitionRequest request) {
        RequestValidator.validateTransition(request);
        return ApiResponse.ok(membershipService.transition(request));
    }
}
