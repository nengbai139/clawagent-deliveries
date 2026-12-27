package com.b5.renewal.controller;

import com.b5.renewal.dto.MemberView;
import com.b5.renewal.dto.RenewalHistoryView;
import com.b5.renewal.service.MemberService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/members")
public class MemberController {
    private final MemberService memberService;

    public MemberController(MemberService memberService) {
        this.memberService = memberService;
    }

    @GetMapping("/{memberId}")
    public MemberView getMember(@PathVariable long memberId) {
        return memberService.getMember(memberId);
    }

    @GetMapping("/{memberId}/renewals")
    public RenewalHistoryView getHistory(@PathVariable long memberId) {
        return memberService.getHistory(memberId);
    }
}
