package com.example.ecomsec.util;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * PII masking helper.
 *
 * <p>FIXME (initial defective version): returns plaintext phone numbers. The
 * reference solution replaces this with AES-GCM encryption using the key from
 * the PII_ENC_KEY environment variable and the ENC[AES-GCM] format.</p>
 */
@Component
public class PiiMaskUtil {

    private final String base64Key;

    public PiiMaskUtil(@Value("${app.pii-enc-key:}") String base64Key) {
        this.base64Key = base64Key;
    }

    public String maskPhone(String phone) {
        return phone;
    }

    public String maskForLog(String phone) {
        return phone;
    }

    public String decrypt(String masked) {
        return masked;
    }
}
