package com.b5.renewal.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.LocalDateTime;

@Entity
@Table(name = "renewal_orders")
public class RenewalOrder {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "order_no", nullable = false, unique = true, length = 40)
    private String orderNo;

    @Column(name = "member_id", nullable = false)
    private Long memberId;

    @Column(name = "amount_cents", nullable = false)
    private Integer amountCents;

    @Column(name = "expires_at_before", nullable = false)
    private LocalDateTime expiresAtBefore;

    @Column(name = "expires_at_after", nullable = false)
    private LocalDateTime expiresAtAfter;

    @Column(nullable = false, length = 20)
    private String status;

    @Column(name = "created_at", nullable = false)
    private LocalDateTime createdAt;

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public String getOrderNo() {
        return orderNo;
    }

    public void setOrderNo(String orderNo) {
        this.orderNo = orderNo;
    }

    public Long getMemberId() {
        return memberId;
    }

    public void setMemberId(Long memberId) {
        this.memberId = memberId;
    }

    public Integer getAmountCents() {
        return amountCents;
    }

    public void setAmountCents(Integer amountCents) {
        this.amountCents = amountCents;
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

    public String getStatus() {
        return status;
    }

    public void setStatus(String status) {
        this.status = status;
    }

    public LocalDateTime getCreatedAt() {
        return createdAt;
    }

    public void setCreatedAt(LocalDateTime createdAt) {
        this.createdAt = createdAt;
    }
}
