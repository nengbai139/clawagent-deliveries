package com.b5.renewal.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.LocalDateTime;

@Entity
@Table(name = "renewal_records")
public class RenewalRecord {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "order_id", nullable = false)
    private Long orderId;

    @Column(name = "member_id", nullable = false)
    private Long memberId;

    @Column(name = "expires_at_before", nullable = false)
    private LocalDateTime expiresAtBefore;

    @Column(name = "expires_at_after", nullable = false)
    private LocalDateTime expiresAtAfter;

    @Column(name = "renewed_at", nullable = false)
    private LocalDateTime renewedAt;

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public Long getOrderId() {
        return orderId;
    }

    public void setOrderId(Long orderId) {
        this.orderId = orderId;
    }

    public Long getMemberId() {
        return memberId;
    }

    public void setMemberId(Long memberId) {
        this.memberId = memberId;
    }

    public LocalDateTime getExpiresAtBefore() {
        return expiresAtBefore;
    }

    public void setExpiresAtBefore(LocalDateTime expiresAtBefore) {
        this.expiresAtBefore = expiresAtBefore;
    }

    public LocalDateTime getExpiresAtAfter() {
        return expiresAtAfter;
    }

    public void setExpiresAtAfter(LocalDateTime expiresAtAfter) {
        this.expiresAtAfter = expiresAtAfter;
    }

    public LocalDateTime getRenewedAt() {
        return renewedAt;
    }

    public void setRenewedAt(LocalDateTime renewedAt) {
        this.renewedAt = renewedAt;
    }
}
