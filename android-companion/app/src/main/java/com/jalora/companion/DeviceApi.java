package com.jalora.companion;

import android.net.Uri;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.regex.Pattern;

final class DeviceApi {
    private static final String TAG = "JaloraDeviceApi";
    private static final Pattern SENSITIVE_ERROR_FIELD = Pattern.compile(
            "(?i)(pairing[_ -]?code|pair_code|device[_ -]?token|access[_ -]?token"
                    + "|refresh[_ -]?token|authorization|password|secret|bearer)\\s*[:=]"
    );
    private static volatile boolean allowPrivateLanHttp;

    private DeviceApi() {}

    static final class ApiResponse {
        final int statusCode;
        final JSONObject body;

        ApiResponse(int statusCode, JSONObject body) {
            this.statusCode = statusCode;
            this.body = body;
        }
    }

    static final class ApiException extends IOException {
        final int statusCode;
        final String errorCode;
        final String safeDetails;

        ApiException(int statusCode, String errorCode, String safeDetails) {
            super("HTTP " + statusCode + " (" + errorCode + "): " + safeDetails);
            this.statusCode = statusCode;
            this.errorCode = errorCode;
            this.safeDetails = safeDetails;
        }
    }

    private static final class HttpResponse {
        final int statusCode;
        final String body;

        HttpResponse(int statusCode, String body) {
            this.statusCode = statusCode;
            this.body = body;
        }
    }

    static String normalizeBaseUrl(String value) throws IOException {
        return normalizeBaseUrl(value, allowPrivateLanHttp);
    }

    static String normalizeBaseUrl(
            String value,
            boolean allowInsecurePrivateLan
    ) throws IOException {
        Uri uri = Uri.parse(value.trim());
        String scheme = uri.getScheme();
        String host = uri.getHost();
        if (host == null || uri.getUserInfo() != null || uri.getQuery() != null
                || uri.getFragment() != null
                || (uri.getPath() != null && !uri.getPath().isEmpty()
                    && !"/".equals(uri.getPath()))) {
            throw new IOException("Enter a backend origin without a path or credentials.");
        }
        boolean localHttp = "http".equalsIgnoreCase(scheme)
                && ("localhost".equalsIgnoreCase(host)
                    || "127.0.0.1".equals(host)
                    || "::1".equals(host));
        boolean privateLanHttp = "http".equalsIgnoreCase(scheme)
                && BuildConfig.DEBUG
                && allowInsecurePrivateLan
                && isPrivateIpv4(host);
        if (!"https".equalsIgnoreCase(scheme) && !localHttp && !privateLanHttp) {
            throw new IOException(
                    "Use HTTPS for Jalora, or explicitly enable debug-only HTTP "
                            + "for a trusted private Wi-Fi IP address."
            );
        }
        return uri.buildUpon().path("").clearQuery().fragment(null).build()
                .toString().replaceAll("/+$", "");
    }

    static void setAllowPrivateLanHttp(boolean allow) {
        allowPrivateLanHttp = BuildConfig.DEBUG && allow;
    }

    private static boolean isPrivateIpv4(String host) {
        if (host == null || !host.matches("\\d{1,3}(?:\\.\\d{1,3}){3}")) {
            return false;
        }
        try {
            String[] octets = host.split("\\.");
            int first = Integer.parseInt(octets[0]);
            int second = Integer.parseInt(octets[1]);
            for (String octet : octets) {
                if (Integer.parseInt(octet) > 255) return false;
            }
            return first == 10
                    || (first == 172 && second >= 16 && second <= 31)
                    || (first == 192 && second == 168);
        } catch (NumberFormatException error) {
            return false;
        }
    }

    static JSONObject get(String baseUrl, String path, String token) throws IOException {
        return getResponse(baseUrl, path, token).body;
    }

    static ApiResponse getResponse(String baseUrl, String path, String token)
            throws IOException {
        return parseObjectResponse(
                request(baseUrl, path, token, "GET", null),
                "GET",
                path
        );
    }

    static JSONObject post(
            String baseUrl, String path, String token, JSONObject body
    ) throws IOException {
        return postResponse(baseUrl, path, token, body).body;
    }

    static ApiResponse postResponse(
            String baseUrl, String path, String token, JSONObject body
    ) throws IOException {
        return parseObjectResponse(
                request(baseUrl, path, token, "POST", body),
                "POST",
                path
        );
    }

    private static ApiResponse parseObjectResponse(
            HttpResponse response, String method, String path
    ) throws IOException {
        try {
            return new ApiResponse(response.statusCode, new JSONObject(response.body));
        } catch (org.json.JSONException error) {
            Log.w(TAG, "HTTP " + method + " " + path + " status="
                    + response.statusCode + " detail=invalid_json_response");
            throw new IOException(
                    "Jalora returned an invalid JSON response (HTTP "
                            + response.statusCode + ").",
                    error
            );
        }
    }

    private static HttpResponse request(
            String baseUrl, String path, String token, String method, JSONObject body
    ) throws IOException {
        String normalized = normalizeBaseUrl(baseUrl);
        HttpURLConnection connection = null;
        try {
            connection = (HttpURLConnection) new URL(
                    normalized + path
            ).openConnection();
            connection.setRequestMethod(method);
            connection.setConnectTimeout(10000);
            connection.setReadTimeout(15000);
            connection.setRequestProperty("Accept", "application/json");
            if (token != null && !token.isEmpty()) {
                connection.setRequestProperty("Authorization", "Bearer " + token);
            }
            if (body != null) {
                connection.setDoOutput(true);
                connection.setRequestProperty(
                        "Content-Type", "application/json; charset=utf-8"
                );
                try (OutputStream output = connection.getOutputStream()) {
                    output.write(body.toString().getBytes(StandardCharsets.UTF_8));
                }
            }
            int status = connection.getResponseCode();
            InputStream stream = status >= 200 && status < 300
                    ? connection.getInputStream()
                    : connection.getErrorStream();
            String response = readFully(stream);
            if (status < 200 || status >= 300) {
                ApiException error = apiException(status, response);
                Log.w(TAG, "HTTP " + method + " " + path + " status=" + status
                        + " error_code=" + error.errorCode
                        + " detail=" + error.safeDetails);
                throw error;
            }
            Log.i(TAG, "HTTP " + method + " " + path + " status=" + status);
            return new HttpResponse(status, response);
        } catch (ApiException error) {
            throw error;
        } catch (IOException error) {
            Log.w(TAG, "HTTP " + method + " " + path
                    + " status=unavailable detail="
                    + error.getClass().getSimpleName());
            throw new IOException(
                    "No HTTP response from Jalora ("
                            + error.getClass().getSimpleName() + ").",
                    error
            );
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    static JSONArray getArray(String baseUrl, String path, String token)
            throws IOException {
        try {
            HttpResponse response = request(baseUrl, path, token, "GET", null);
            return new JSONArray(response.body);
        } catch (org.json.JSONException error) {
            throw new IOException("Jalora returned an invalid command list.", error);
        }
    }

    private static ApiException apiException(int status, String responseBody) {
        String code = "HTTP_" + status;
        String details = "The server returned an HTTP error.";
        try {
            JSONObject response = new JSONObject(responseBody);
            JSONObject error = response.optJSONObject("error");
            if (error != null) {
                code = error.optString("code", code);
                details = error.optString("details", details);
            }
        } catch (org.json.JSONException ignored) {
            // Do not display or log an unstructured response body.
        }
        if (!code.matches("[A-Za-z0-9_.-]{1,80}")) code = "HTTP_" + status;
        details = safeDetails(details);
        return new ApiException(status, code, details);
    }

    private static String safeDetails(String details) {
        if (details == null || details.trim().isEmpty()) {
            return "The server returned an HTTP error.";
        }
        String normalized = details.replaceAll("\\p{Cntrl}", " ").trim();
        if (SENSITIVE_ERROR_FIELD.matcher(normalized).find()) {
            return "Sensitive error details were omitted.";
        }
        if (normalized.length() > 240) {
            normalized = normalized.substring(0, 240) + "...";
        }
        return normalized;
    }

    private static String readFully(InputStream stream) throws IOException {
        if (stream == null) return "";
        try (InputStream input = stream;
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[4096];
            int count;
            while ((count = input.read(buffer)) != -1) {
                output.write(buffer, 0, count);
            }
            return output.toString(StandardCharsets.UTF_8.name());
        }
    }
}
