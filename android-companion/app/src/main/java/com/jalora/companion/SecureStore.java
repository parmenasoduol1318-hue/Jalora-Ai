package com.jalora.companion;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

final class SecureStore {
    private static final String PREFERENCES = "jalora_companion";
    private static final String KEY_ALIAS = "jalora_device_token_v1";
    private static final String TOKEN = "device_token";
    private static final String TOKEN_IV = "device_token_iv";
    private static final String BASE_URL = "backend_base_url";
    private static final String PENDING_RESULT = "pending_command_result";
    private static final String PENDING_RESULT_IV = "pending_command_result_iv";
    private static final String ALLOW_PRIVATE_LAN_HTTP = "allow_private_lan_http";
    private static final String CONNECTION_STATUS = "connection_status";
    private static final String LOCATION_REPORTING_ENABLED = "location_reporting_enabled";

    private final SharedPreferences preferences;

    SecureStore(Context context) {
        preferences = context.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE);
    }

    String getBaseUrl() {
        return preferences.getString(BASE_URL, "");
    }

    void saveBaseUrl(String value) throws IOException {
        if (!preferences.edit().putString(BASE_URL, value).commit()) {
            throw new IOException("Could not save the backend address.");
        }
    }

    boolean allowPrivateLanHttp() {
        return preferences.getBoolean(ALLOW_PRIVATE_LAN_HTTP, false);
    }

    void saveAllowPrivateLanHttp(boolean allow) throws IOException {
        if (!preferences.edit().putBoolean(ALLOW_PRIVATE_LAN_HTTP, allow).commit()) {
            throw new IOException("Could not save the local-network connection setting.");
        }
    }

    String getConnectionStatus() {
        return preferences.getString(CONNECTION_STATUS, "");
    }

    void saveConnectionStatus(String value) throws IOException {
        if (!preferences.edit().putString(CONNECTION_STATUS, value).commit()) {
            throw new IOException("Could not save the connection status.");
        }
    }

    boolean locationReportingEnabled() {
        return preferences.getBoolean(LOCATION_REPORTING_ENABLED, false);
    }

    void saveLocationReportingEnabled(boolean enabled) throws IOException {
        if (!preferences.edit().putBoolean(LOCATION_REPORTING_ENABLED, enabled).commit()) {
            throw new IOException("Could not save the location permission scope.");
        }
    }

    String getToken() throws GeneralSecurityException, IOException {
        return decrypt(TOKEN, TOKEN_IV);
    }

    String getPendingResult() throws GeneralSecurityException, IOException {
        return decrypt(PENDING_RESULT, PENDING_RESULT_IV);
    }

    private String decrypt(String valueKey, String ivKey)
            throws GeneralSecurityException, IOException {
        String encodedValue = preferences.getString(valueKey, null);
        String encodedIv = preferences.getString(ivKey, null);
        if (encodedValue == null || encodedIv == null) return "";
        byte[] iv = Base64.decode(encodedIv, Base64.NO_WRAP);
        byte[] ciphertext = Base64.decode(encodedValue, Base64.NO_WRAP);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(
                Cipher.DECRYPT_MODE,
                getOrCreateKey(),
                new GCMParameterSpec(128, iv)
        );
        return new String(cipher.doFinal(ciphertext), StandardCharsets.UTF_8);
    }

    void saveToken(String token) throws GeneralSecurityException, IOException {
        encrypt(TOKEN, TOKEN_IV, token);
    }

    void savePendingResult(String result) throws GeneralSecurityException, IOException {
        encrypt(PENDING_RESULT, PENDING_RESULT_IV, result);
    }

    private void encrypt(String valueKey, String ivKey, String value)
            throws GeneralSecurityException, IOException {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey());
        byte[] ciphertext = cipher.doFinal(value.getBytes(StandardCharsets.UTF_8));
        boolean saved = preferences.edit()
                .putString(valueKey, Base64.encodeToString(ciphertext, Base64.NO_WRAP))
                .putString(ivKey, Base64.encodeToString(
                        cipher.getIV(), Base64.NO_WRAP
                ))
                .commit();
        if (!saved) throw new IOException("Could not securely save the device token.");
    }

    void clearToken() throws IOException {
        if (!preferences.edit()
                .remove(TOKEN)
                .remove(TOKEN_IV)
                .remove(LOCATION_REPORTING_ENABLED)
                .commit()) {
            throw new IOException("Could not remove the device token.");
        }
    }

    void clearPendingResult() throws IOException {
        if (!preferences.edit()
                .remove(PENDING_RESULT)
                .remove(PENDING_RESULT_IV)
                .commit()) {
            throw new IOException("Could not clear the pending device result.");
        }
    }

    private SecretKey getOrCreateKey() throws GeneralSecurityException, IOException {
        KeyStore keyStore = KeyStore.getInstance("AndroidKeyStore");
        keyStore.load(null);
        java.security.Key existing = keyStore.getKey(KEY_ALIAS, null);
        if (existing instanceof SecretKey) return (SecretKey) existing;

        KeyGenerator generator = KeyGenerator.getInstance(
                KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore"
        );
        generator.init(new KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT
        )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build());
        return generator.generateKey();
    }
}
