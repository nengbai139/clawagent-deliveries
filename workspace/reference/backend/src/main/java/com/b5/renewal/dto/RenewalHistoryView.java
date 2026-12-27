package com.b5.renewal.dto;

import java.util.List;

public record RenewalHistoryView(Long memberId, long total, List<RenewalOrderView> orders) {
}
