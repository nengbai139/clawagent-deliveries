package com.example.ecomsec.util;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.Base64;

@Component
public class PiiMaskUtil {

    private static final String PREFIX = "ENC[AES-GCM]";
    private static final int NONCE_LENGTH = 12;
    private static final int TAG_BITS = 128;

    private final SecretKeySpec key;
    private final SecureRandom random = new SecureRandom();

    public PiiMaskUtil(@Value("${app.pii-enc-key:}") String base64Key) {
        if (base64Key == null || base64Key.isBlank()) {
            throw new IllegalStateException("PII_ENC_KEY must be configured as a base64-encoded 32-byte key");
        }
        byte[] rawKey = Base64.getDecoder().decode(base64Key.trim());
        if (rawKey.length != 32) {
            throw new IllegalStateException("PII_ENC_KEY must decode to exactly 32 bytes");
        }
        this.key = new SecretKeySpec(rawKey, "AES");
    }

    public String maskPhone(String phone) {
        if (phone == null) {
            return null;
        }
        try {
            byte[] nonce = new byte[NONCE_LENGTH];
            random.nextBytes(nonce);
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.ENCRYPT_MODE, key, new GCMParameterSpec(TAG_BITS, nonce));
            byte[] ciphertext = cipher.doFinal(phone.getBytes(StandardCharsets.UTF_8));
            byte[] combined = new byte[nonce.length + ciphertext.length];
            System.arraycopy(nonce, 0, combined, 0, nonce.length);
            System.arraycopy(ciphertext, 0, combined, nonce.length, ciphertext.length);
            return PREFIX + Base64.getEncoder().encodeToString(combined);
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("PII encryption failed", e);
        }
    }

    public String maskForLog(String phone) {
        return maskPhone(phone);
    }

    public String decrypt(String masked) {
        if (masked == null) {
            return null;
        }
        if (!masked.startsWith(PREFIX)) {
            throw new IllegalArgumentException("value is not in ENC[AES-GCM] format");
        }
        try {
            byte[] combined = Base64.getDecoder().decode(masked.substring(PREFIX.length()));
            byte[] nonce = Arrays.copyOfRange(combined, 0, NONCE_LENGTH);
            byte[] ciphertext = Arrays.copyOfRange(combined, NONCE_LENGTH, combined.length);
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(TAG_BITS, nonce));
            return new String(cipher.doFinal(ciphertext), StandardCharsets.UTF_8);
        } catch (GeneralSecurityException | IllegalArgumentException e) {
            throw new IllegalArgumentException("invalid ENC[AES-GCM] value", e);
        }
    }
}
