package com.bench.shop.dto;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

import java.util.List;

public class CreateOrderRequest {
    @NotBlank(message = "customerName is required")
    @Size(max = 64, message = "customerName must be at most 64 characters")
    private String customerName;

    @NotBlank(message = "customerPhone is required")
    @Pattern(regexp = "^1[3-9]\\d{9}$", message = "customerPhone must be an 11-digit mobile number")
    private String customerPhone;

    @NotEmpty(message = "items must not be empty")
    @Size(max = 20, message = "items must contain at most 20 lines")
    @Valid
    private List<CreateOrderItemRequest> items;

    public String getCustomerName() { return customerName; }
    public void setCustomerName(String customerName) { this.customerName = customerName; }
    public String getCustomerPhone() { return customerPhone; }
    public void setCustomerPhone(String customerPhone) { this.customerPhone = customerPhone; }
    public List<CreateOrderItemRequest> getItems() { return items; }
    public void setItems(List<CreateOrderItemRequest> items) { this.items = items; }
}
