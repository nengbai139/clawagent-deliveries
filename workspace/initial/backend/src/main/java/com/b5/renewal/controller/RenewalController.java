package com.b5.renewal.controller;

import com.b5.renewal.dto.RenewalRequest;
import com.b5.renewal.dto.RenewalResponse;
import com.b5.renewal.exception.ApiException;
import com.b5.renewal.service.RenewalService;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api")
public class RenewalController {
    private final RenewalService renewalService;

    public RenewalController(RenewalService renewalService) {
        this.renewalService = renewalService;
    }

    @PostMapping("/renewals")
    public RenewalResponse renew(@RequestBody(required = false) RenewalRequest request) {
        if (request == null || request.memberId() == null) {
            throw new ApiException(422, "INVALID_MEMBER_ID", "缺少会员 ID");
        }
        if (request.amountCents() == null || request.amountCents() <= 0) {
            throw new ApiException(422, "INVALID_AMOUNT", "续费金额必须大于 0");
        }
        return renewalService.renew(request.memberId(), request.amountCents(), request.expectedVersion());
    }
}
