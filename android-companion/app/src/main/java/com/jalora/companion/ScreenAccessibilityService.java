package com.jalora.companion;


import android.net.Uri;
import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.app.KeyguardManager;
import android.content.pm.ApplicationInfo;
import android.graphics.Bitmap;
import android.graphics.Path;
import android.graphics.Rect;
import android.hardware.HardwareBuffer;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.InputType;
import android.util.DisplayMetrics;
import android.util.Log;
import android.view.Display;
import android.util.Base64;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.security.GeneralSecurityException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.ThreadLocalRandom;
import java.util.UUID;

public final class ScreenAccessibilityService extends AccessibilityService {
    private static final String TAG = "JaloraScreenControl";
    private static final long HEARTBEAT_INTERVAL_MS = 15_000;
    private static final long MAX_RETRY_DELAY_MS = 60_000;
    private static final long POLL_INTERVAL_MS = 5_000;
    private static final int MAX_SCREENSHOT_EDGE = 1280;
    private static final int MAX_SCREENSHOT_BYTES = 300_000;

    interface ActionCallback {
        void onComplete(boolean success, String resultText);
    }

    private static volatile ScreenAccessibilityService instance;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private ExecutorService networkExecutor = Executors.newSingleThreadExecutor();
    private final Runnable pollTask = this::pollCommands;
    private final Runnable heartbeatTask = this::sendHeartbeat;
    private SecureStore secureStore;
    private volatile String backendUrl = "";
    private volatile String deviceToken = "";
    private boolean polling;
    private boolean screenCommandPolling;
    private boolean pollInFlight;
    private boolean heartbeatInFlight;
    private boolean hasPendingResult;
    private int pollFailures;
    private int heartbeatFailures;
    private long lastSuccessfulCommandPollAt;
    private String activeCommandId = "";
    private String activeTargetPackage = "";
    private String activeLauncherPackage = "";
    private String activeBeforeScreen = "";
    private final String workerId = UUID.randomUUID().toString();
    private String expectedTargetPackage = "";
    private String activeScreenshotBase64 = "";

    static ScreenAccessibilityService getInstance() {
        return instance;
    }

    String commandPollStatus() {
        if (!screenCommandPolling) {
            return "stopped; check the pairing scope and service status";
        }
        if (isDeviceLocked()) {
            return "paused while the phone is locked";
        }
        if (lastSuccessfulCommandPollAt == 0) {
            return pollFailures == 0
                    ? "waiting for the first successful poll"
                    : "no successful poll yet; retrying automatically";
        }
        long ageSeconds = Math.max(
                0, (System.currentTimeMillis() - lastSuccessfulCommandPollAt) / 1000
        );
        return ageSeconds > 45
                ? "last successful poll " + ageSeconds + " seconds ago; retrying"
                : "last successful poll " + ageSeconds + " seconds ago";
    }

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        instance = this;
        CompanionForegroundService.start(this);
        pollInFlight = false;
        heartbeatInFlight = false;
        pollFailures = 0;
        heartbeatFailures = 0;
        secureStore = new SecureStore(getApplicationContext());
        credentialsUpdated();
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        // Screen contents are read only in response to a paired-device task.
    }

    @Override
    public void onInterrupt() {
    }

    @Override
    public boolean onUnbind(android.content.Intent intent) {
        if (instance == this) instance = null;
        polling = false;
        screenCommandPolling = false;
        pollInFlight = false;
        heartbeatInFlight = false;
        handler.removeCallbacksAndMessages(null);
        networkExecutor.shutdownNow();
        clearActiveCommand();
        return super.onUnbind(intent);
    }

    @Override
    public void onDestroy() {
        if (instance == this) instance = null;
        polling = false;
        screenCommandPolling = false;
        pollInFlight = false;
        heartbeatInFlight = false;
        handler.removeCallbacksAndMessages(null);
        networkExecutor.shutdownNow();
        clearActiveCommand();
        super.onDestroy();
    }

    void credentialsUpdated() {
        if (secureStore == null) return;
        networkExecutor().execute(() -> {
            try {
                String loadedToken = secureStore.getToken();
                String loadedBaseUrl = secureStore.getBaseUrl();
                String savedResult = secureStore.getPendingResult();
                boolean allowPrivateLanHttp = secureStore.allowPrivateLanHttp();
                DeviceApi.setAllowPrivateLanHttp(allowPrivateLanHttp);
                String normalizedBase = loadedBaseUrl.isEmpty()
                        ? "" : DeviceApi.normalizeBaseUrl(
                                loadedBaseUrl, allowPrivateLanHttp
                        );
                handler.post(() -> {
                    deviceToken = loadedToken;
                    backendUrl = normalizedBase;
                    if (deviceToken.isEmpty()) {
                        polling = false;
                        screenCommandPolling = false;
                        hasPendingResult = false;
                        handler.removeCallbacks(pollTask);
                        handler.removeCallbacks(heartbeatTask);
                        saveConnectionStatus("This phone is not paired.");
                    } else if (backendUrl.isEmpty()) {
                        polling = false;
                        screenCommandPolling = false;
                        saveConnectionStatus(
                                "Paired, but no backend URL is configured. "
                                        + "Enter the backend address in Jalora Companion."
                        );
                    } else {
                        if (!polling) {
                            polling = true;
                            saveConnectionStatus(
                                    "Connecting to the configured Jalora backend."
                            );
                            handler.post(heartbeatTask);
                        }
                        if (!screenCommandPolling) {
                            screenCommandPolling = true;
                            handler.post(pollTask);
                        }
                    }
                    if (!savedResult.isEmpty() && !deviceToken.isEmpty()) {
                        hasPendingResult = true;
                        retrySavedResult(savedResult);
                    }
                });
            } catch (GeneralSecurityException | IOException error) {
                Log.e(TAG, "Could not load paired-device credentials.", error);
                handler.post(() -> saveConnectionStatus(
                        "Could not load the saved backend address or device credentials."
                ));
            }
        });
    }

    private void pollCommands() {
        if (!polling || !screenCommandPolling || deviceToken.isEmpty()) return;
        if (hasPendingResult) {
            schedulePoll(POLL_INTERVAL_MS);
            return;
        }
        if (isDeviceLocked() || pollInFlight) {
            schedulePoll(POLL_INTERVAL_MS);
            return;
        }
        pollInFlight = true;
        String base = backendUrl;
        String token = deviceToken;
        networkExecutor().execute(() -> {
            try {
                JSONArray commands = DeviceApi.getArray(
                        base, "/api/devices/screen-commands/target", token
                );
                JSONObject command = commands.length() == 0
                        ? null : commands.optJSONObject(0);
                handler.post(() -> {
                    pollInFlight = false;
                    pollFailures = 0;
                    lastSuccessfulCommandPollAt = System.currentTimeMillis();
                    if (command != null && !isDeviceLocked()) {
                        beginCommand(command);
                    } else {
                        schedulePoll(POLL_INTERVAL_MS);
                    }
                });
            } catch (IOException error) {
                int nextFailure = pollFailures + 1;
                handler.post(() -> {
                    pollInFlight = false;
                    if (statusCode(error) == 401) {
                        stopAfterAuthorizationFailure(
                                "The backend rejected this device token. Disconnect "
                                        + "and pair this phone again."
                        );
                        return;
                    }
                    if (statusCode(error) == 403) {
                        screenCommandPolling = false;
                        handler.removeCallbacks(pollTask);
                        saveConnectionStatus(
                                "The backend denied screen-control permission. "
                                        + "Check the pairing scope and pair again if needed."
                        );
                        return;
                    }
                    if (isPermanentFailure(error)) {
                        screenCommandPolling = false;
                        handler.removeCallbacks(pollTask);
                        saveConnectionStatus(
                                "The backend rejected screen polling (HTTP "
                                        + statusCode(error) + "). Check the app/API "
                                        + "version and pairing permission."
                        );
                        return;
                    }
                    pollFailures = nextFailure;
                    long delay = retryDelay(pollFailures);
                    Log.w(TAG, "Screen command polling failed; retry_ms=" + delay
                            + " reason=" + error.getMessage());
                    schedulePoll(delay);
                });
            }
        });
    }

    private void sendHeartbeat() {
        if (!polling || deviceToken.isEmpty() || heartbeatInFlight) return;
        heartbeatInFlight = true;
        String base = backendUrl;
        String token = deviceToken;
        networkExecutor().execute(() -> {
            try {
                JSONObject response = DeviceApi.post(
                        base, "/api/devices/heartbeat", token, new JSONObject()
                );
                if (!"online".equals(response.optString("reachability"))) {
                    throw new IOException("The backend did not confirm device reachability.");
                }
                String deviceId = response.optString("device_id", "");
                handler.post(() -> {
                    heartbeatInFlight = false;
                    heartbeatFailures = 0;
                    Log.i(TAG, "Device heartbeat succeeded device_id=" + deviceId);
                    saveConnectionStatus(
                            "Connected; the last device heartbeat succeeded."
                    );
                    scheduleHeartbeat(HEARTBEAT_INTERVAL_MS);
                });
            } catch (IOException error) {
                int nextFailure = heartbeatFailures + 1;
                handler.post(() -> {
                    heartbeatInFlight = false;
                    if (statusCode(error) == 401) {
                        stopAfterAuthorizationFailure(
                                "The backend rejected this device token. Disconnect "
                                        + "and pair this phone again."
                        );
                        return;
                    }
                    if (isPermanentFailure(error)) {
                        stopAfterAuthorizationFailure(
                                "The backend rejected the device heartbeat (HTTP "
                                        + statusCode(error) + "). Check the backend "
                                        + "URL and pair this phone again if needed."
                        );
                        return;
                    }
                    heartbeatFailures = nextFailure;
                    long delay = retryDelay(heartbeatFailures);
                    Log.w(TAG, "Device heartbeat failed; retry_ms=" + delay
                            + " reason=" + error.getMessage());
                    saveConnectionStatus(
                            "Backend unreachable; retrying the device heartbeat."
                    );
                    scheduleHeartbeat(delay);
                });
            }
        });
    }

    private void scheduleHeartbeat(long delayMillis) {
        if (polling) {
            handler.removeCallbacks(heartbeatTask);
            handler.postDelayed(heartbeatTask, delayMillis);
        }
    }

    private void schedulePoll(long delayMillis) {
        if (polling && screenCommandPolling) {
            handler.postDelayed(pollTask, delayMillis);
        }
    }

    private int statusCode(Exception error) {
        String message = error.getMessage();
        if (message == null) return -1;
        String marker = "Jalora request failed (";
        int start = message.indexOf(marker);
        if (start < 0) return -1;
        start += marker.length();
        int end = message.indexOf(')', start);
        if (end < 0) return -1;
        try {
            return Integer.parseInt(message.substring(start, end));
        } catch (NumberFormatException ignored) {
            return -1;
        }
    }

    private void stopAfterAuthorizationFailure(String status) {
        polling = false;
        screenCommandPolling = false;
        handler.removeCallbacks(pollTask);
        handler.removeCallbacks(heartbeatTask);
        saveConnectionStatus(status);
    }

    private void saveConnectionStatus(String status) {
        try {
            secureStore.saveConnectionStatus(status);
        } catch (IOException error) {
            Log.e(TAG, "Could not persist the companion connection status.", error);
        }
    }

    private long retryDelay(int failures) {
        long exponential = Math.min(
                MAX_RETRY_DELAY_MS,
                1_000L << Math.min(Math.max(failures - 1, 0), 6)
        );
        long jitter = ThreadLocalRandom.current().nextLong(250, 1_000);
        return Math.min(MAX_RETRY_DELAY_MS, exponential + jitter);
    }

    private void beginCommand(JSONObject command) {
        String commandId = command.optString("id");
        if (commandId.isEmpty() || !activeCommandId.isEmpty()) {
            Log.e(TAG, "Received a screen command without an ID or while another command is active.");
            schedulePoll(POLL_INTERVAL_MS);
            return;
        }
        activeCommandId = commandId;
        expectedTargetPackage = activePackageName();
        String action = command.optString("action");
        activeScreenshotBase64 = "";
        JSONObject commandPayload = command.optJSONObject("payload");
        final JSONObject requestedPayload = commandPayload == null
                ? new JSONObject() : commandPayload;
        activeTargetPackage = "";
        activeBeforeScreen = captureScreenText();
        authorizeCommand(commandId, action, requestedPayload, 0);
    }

    private void authorizeCommand(
            String commandId, String requestedAction, JSONObject requestedPayload, int attempt
    ) {
        String base = backendUrl;
        String token = deviceToken;
        networkExecutor().execute(() -> {
            try {
                JSONObject authorized = DeviceApi.post(
                        base,
                        "/api/devices/screen-commands/"
                                + Uri.encode(commandId) + "/decision",
                        token,
                        new JSONObject()
                                .put("approve", true)
                                .put("worker_id", workerId)
                );
                if (!"delivered".equals(authorized.optString("status"))) {
                    Log.e(TAG, "Command delivery was not acknowledged command_id=" + commandId);
                    handler.postDelayed(
                            () -> authorizeCommand(commandId, requestedAction,
                                    requestedPayload, attempt + 1),
                            retryDelay(attempt + 1)
                    );
                    return;
                }
                JSONObject resultPayload = authorized.optJSONObject("payload");
                final JSONObject payload = resultPayload == null
                        ? requestedPayload : resultPayload;
                final String action = authorized.optString("action", requestedAction);
                Log.i(TAG, "Command acknowledged command_id=" + commandId
                        + " status=delivered attempt=" + (attempt + 1));
                handler.post(() -> {
                    if (isDeviceLocked()) {
                        failBeforeExecution(
                                commandId, "Phone locked; no action was executed."
                        );
                        return;
                    }
                    handler.postDelayed(() -> {
                        if (!"launch_app".equals(action)
                                && !expectedTargetPackage.equals(activePackageName())) {
                            failBeforeExecution(
                                    commandId,
                                    "The foreground app changed before execution; no action was taken."
                            );
                            return;
                        }
                        if ("launch_app".equals(action)) {
                            activeTargetPackage = payload.optString("app_name", "");
                        }
                        updateCommandStage(commandId, "executing", 0, () ->
                                execute(action, payload, (success, resultText) ->
                                        onActionExecuted(commandId, action, payload,
                                                success, resultText))
                        );
                    }, 200);
                });
            } catch (IOException | org.json.JSONException error) {
                if (isPermanentFailure(error)) {
                    Log.e(TAG, "Command delivery was rejected command_id=" + commandId
                            + " reason=" + error.getMessage());
                    handler.post(() -> {
                        clearActiveCommand();
                        schedulePoll(POLL_INTERVAL_MS);
                    });
                    return;
                }
                long delay = retryDelay(attempt + 1);
                Log.w(TAG, "Command delivery retry command_id=" + commandId
                        + " attempt=" + (attempt + 1) + " retry_ms=" + delay
                        + " reason=" + error.getMessage());
                handler.postDelayed(
                        () -> authorizeCommand(commandId, requestedAction,
                                requestedPayload, attempt + 1),
                        delay
                );
            }
        });
    }

    private void updateCommandStage(
            String commandId, String stage, int attempt, Runnable onAcknowledged
    ) {
        networkExecutor().execute(() -> {
            try {
                JSONObject response = DeviceApi.post(
                        backendUrl,
                        "/api/devices/screen-commands/"
                                + Uri.encode(commandId) + "/stage",
                        deviceToken,
                        new JSONObject()
                                .put("stage", stage)
                                .put("worker_id", workerId)
                );
                if (!stage.equals(response.optString("status"))) {
                    throw new IOException("The backend did not acknowledge stage " + stage + ".");
                }
                handler.post(() -> {
                    Log.i(TAG, "Command stage acknowledged command_id=" + commandId
                            + " status=" + stage);
                    onAcknowledged.run();
                });
            } catch (IOException | org.json.JSONException error) {
                if (isPermanentFailure(error)) {
                    Log.e(TAG, "Command stage was rejected command_id=" + commandId
                            + " status=" + stage + " reason=" + error.getMessage());
                    handler.post(() -> {
                        clearActiveCommand();
                        schedulePoll(POLL_INTERVAL_MS);
                    });
                    return;
                }
                long delay = retryDelay(attempt + 1);
                Log.w(TAG, "Command stage retry command_id=" + commandId
                        + " status=" + stage + " attempt=" + (attempt + 1)
                        + " retry_ms=" + delay + " reason=" + error.getMessage());
                handler.postDelayed(
                        () -> updateCommandStage(commandId, stage, attempt + 1,
                                onAcknowledged),
                        delay
                );
            }
        });
    }

    private void failBeforeExecution(String commandId, String reason) {
        networkExecutor().execute(() -> {
            try {
                JSONObject response = DeviceApi.post(
                        backendUrl,
                        "/api/devices/screen-commands/"
                                + Uri.encode(commandId) + "/stage",
                        deviceToken,
                        new JSONObject()
                                .put("stage", "failed")
                                .put("worker_id", workerId)
                                .put("reason", reason)
                );
                if (!"failed".equals(response.optString("status"))) {
                    throw new IOException("The backend did not confirm command failure.");
                }
                handler.post(() -> {
                    Log.w(TAG, "Command failed before execution command_id=" + commandId
                            + " reason=" + reason);
                    clearActiveCommand();
                    schedulePoll(300);
                });
            } catch (IOException | org.json.JSONException error) {
                if (isPermanentFailure(error)) {
                    Log.e(TAG, "Pre-execution failure was rejected command_id="
                            + commandId + " reason=" + error.getMessage());
                    handler.post(() -> {
                        clearActiveCommand();
                        schedulePoll(POLL_INTERVAL_MS);
                    });
                    return;
                }
                Log.w(TAG, "Could not report pre-execution failure command_id="
                        + commandId + " reason=" + error.getMessage());
                handler.postDelayed(() -> failBeforeExecution(commandId, reason),
                        retryDelay(1));
            }
        });
    }

    private void onActionExecuted(
            String commandId,
            String action,
            JSONObject payload,
            boolean success,
            String resultText
    ) {
        updateCommandStage(commandId, "verifying", 0, () -> {
            String verification = verifyAction(action, payload, success, resultText);
            boolean verified = verification != null;
            String evidence = verified
                    ? verification
                    : !success && resultText != null && !resultText.trim().isEmpty()
                            ? resultText
                            : "The phone action could not be verified. It will not be "
                                    + "retried because it may already have taken effect.";
            reportResult(commandId, action, verified, evidence);
        });
    }

    private String verifyAction(
            String action, JSONObject payload, boolean actionAccepted, String resultText
    ) {
        if (!actionAccepted) return resultText;
        if ("inspect".equals(action)) {
            return resultText == null || resultText.trim().isEmpty()
                    ? null : "Screen inspection verified.\n" + resultText;
        }
        if ("brightness".equals(action)) {
            return brightnessMatches(payload.optInt("brightness", -1))
                    ? "The Android brightness setting was read back at the requested level."
                    : null;
        }
        String afterScreen = captureScreenText();
        if (afterScreen.isEmpty()) {
            return null;
        }
        if ("launch_app".equals(action)) {
            String visibleLabel = foregroundApplicationLabel();
            if (!normalizeLabel(activeTargetPackage).equals(normalizeLabel(visibleLabel))
                    || activeLauncherPackage.equals(activePackageName())) {
                return null;
            }
            return "Foreground app label verified: " + visibleLabel
                    + ".\nVisible screen:\n" + afterScreen;
        }
        if ("type".equals(action)) {
            String text = payload.optString("text", "");
            AccessibilityNodeInfo root = getRootInActiveWindow();
            AccessibilityNodeInfo focused = root == null
                    ? null : root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            CharSequence fieldText = focused == null || isSensitiveInput(focused)
                    ? null : focused.getText();
            if (text.isEmpty() || fieldText == null
                    || !text.contentEquals(fieldText)) {
                return null;
            }
            return "Typed text is visible in the updated screen.\n" + afterScreen;
        }
        if (activeBeforeScreen.equals(afterScreen)) {
            return null;
        }
        return "The accessible screen changed after the action.\n" + afterScreen;
    }

    private String captureScreenText() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return "";
        StringBuilder output = new StringBuilder();
        appendNode(root, output, 0, new int[] {0});
        return output.toString().trim();
    }

    private String foregroundApplicationLabel() {
        String packageName = activePackageName();
        if (packageName.isEmpty()) return "";
        try {
            ApplicationInfo info = getPackageManager().getApplicationInfo(packageName, 0);
            CharSequence label = getPackageManager().getApplicationLabel(info);
            return label == null ? "" : label.toString().trim();
        } catch (android.content.pm.PackageManager.NameNotFoundException error) {
            Log.w(TAG, "Foreground app label is unavailable for package " + packageName);
            return "";
        }
    }

    private void reportResult(
            String commandId,
            String action,
            boolean success,
            String resultText
    ) {
        JSONObject result;
        try {
            result = new JSONObject()
                    .put("command_id", commandId)
                    .put("success", success)
                    .put("worker_id", workerId)
                    .put("result_text", boundedResultText(resultText));
            if ("inspect".equals(action) && !activeScreenshotBase64.isEmpty()) {
                result.put("screen_image_base64", activeScreenshotBase64);
            }
        } catch (org.json.JSONException error) {
            Log.e(TAG, "Could not build the command result command_id=" + commandId, error);
            return;
        }
        hasPendingResult = true;
        try {
            secureStore.savePendingResult(result.toString());
        } catch (GeneralSecurityException | IOException error) {
            Log.e(TAG, "Could not persist the verified command result command_id="
                    + commandId, error);
            sendPendingResult(result, 0);
            return;
        }
        sendPendingResult(result, 0);
    }

    private void retrySavedResult(String rawResult) {
        try {
            JSONObject result = new JSONObject(rawResult);
            String commandId = result.optString("command_id", "");
            if (commandId.isEmpty()) {
                secureStore.clearPendingResult();
                hasPendingResult = false;
                return;
            }
            activeCommandId = commandId;
            sendPendingResult(result, 0);
        } catch (org.json.JSONException | IOException error) {
            Log.e(TAG, "The saved Android command result could not be recovered.", error);
        }
    }

    private void sendPendingResult(JSONObject result, int attempt) {
        String commandId = result.optString("command_id", "");
        String base = backendUrl;
        String token = deviceToken;
        networkExecutor().execute(() -> {
            try {
                JSONObject response = DeviceApi.post(
                        base,
                        "/api/devices/screen-commands/"
                                + Uri.encode(commandId) + "/result",
                        token,
                        result
                );
                String status = response.optString("status");
                if (!"completed".equals(status) && !"failed".equals(status)) {
                    throw new IOException("The backend did not confirm a terminal result.");
                }
                secureStore.clearPendingResult();
                handler.post(() -> {
                    hasPendingResult = false;
                    Log.i(TAG, "Command result acknowledged command_id=" + commandId
                            + " status=" + status);
                    clearActiveCommand();
                    schedulePoll(300);
                });
            } catch (IOException error) {
                if (isPermanentFailure(error)) {
                    Log.e(TAG, "Command result was rejected command_id=" + commandId
                            + " reason=" + error.getMessage());
                    handler.post(() -> {
                        clearActiveCommand();
                        schedulePoll(POLL_INTERVAL_MS);
                    });
                    return;
                }
                long delay = retryDelay(attempt + 1);
                Log.w(TAG, "Command result retry command_id=" + commandId
                        + " attempt=" + (attempt + 1) + " retry_ms=" + delay
                        + " reason=" + error.getMessage());
                handler.postDelayed(
                        () -> sendPendingResult(result, attempt + 1),
                        delay
                );
            }
        });
    }

    private String activePackageName() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        CharSequence packageName = root == null ? null : root.getPackageName();
        return packageName == null ? "" : packageName.toString();
    }

    private boolean isDeviceLocked() {
        KeyguardManager keyguard = (KeyguardManager) getSystemService(KEYGUARD_SERVICE);
        return keyguard != null && keyguard.isKeyguardLocked();
    }

    private void clearActiveCommand() {
        activeCommandId = "";
        activeScreenshotBase64 = "";
        activeTargetPackage = "";
        activeLauncherPackage = "";
        activeBeforeScreen = "";
        expectedTargetPackage = "";
    }

    private synchronized ExecutorService networkExecutor() {
        if (networkExecutor.isShutdown()) {
            networkExecutor = Executors.newSingleThreadExecutor();
        }
        return networkExecutor;
    }

    private String boundedResultText(String value) {
        String text = value == null ? "" : value;
        return text.length() <= 9_500 ? text : text.substring(0, 9_500);
    }

    private boolean isPermanentFailure(Exception error) {
        String message = error.getMessage();
        if (message == null || !message.contains("Jalora request failed (")) {
            return false;
        }
        int start = message.indexOf("Jalora request failed (")
                + "Jalora request failed (".length();
        int end = message.indexOf(')', start);
        if (end < 0) return false;
        try {
            int status = Integer.parseInt(message.substring(start, end));
            return status >= 400 && status < 500 && status != 408 && status != 429;
        } catch (NumberFormatException ignored) {
            return false;
        }
    }

    void execute(String action, JSONObject payload, ActionCallback callback) {
        switch (action) {
            case "launch_app":
                launchApp(payload.optString("app_name", ""), callback);
                return;
            case "inspect":
                inspect(callback);
                return;
            case "click":
                tap(payload.optInt("x", -1), payload.optInt("y", -1), callback);
                return;
            case "long_press":
                longPress(payload.optInt("x", -1), payload.optInt("y", -1), callback);
                return;
            case "type":
                type(payload.optString("text", ""), callback);
                return;
            case "scroll":
                scroll(
                        payload.optInt("x", -1),
                        payload.optInt("y", -1),
                        payload.optString("direction", ""),
                        payload.optInt("amount", 0),
                        callback
                );
                return;
            case "swipe":
                swipe(
                        payload.optInt("x", -1),
                        payload.optInt("y", -1),
                        payload.optString("direction", ""),
                        payload.optInt("amount", 0),
                        callback
                );
                return;
            case "key":
                pressKey(payload.optString("key", ""), callback);
                return;
            case "back":
                boolean accepted = performGlobalAction(GLOBAL_ACTION_BACK);
                callback.onComplete(
                        accepted,
                        accepted ? "Android Back action dispatched."
                                : "Android rejected the Back action."
                );
                return;
            case "switch_app":
                reportGlobalAction(
                        GLOBAL_ACTION_RECENTS, "App switcher", callback
                );
                return;
            case "notifications":
                reportGlobalAction(
                        GLOBAL_ACTION_NOTIFICATIONS, "Notifications", callback
                );
                return;
            case "quick_settings":
                reportGlobalAction(
                        GLOBAL_ACTION_QUICK_SETTINGS, "Quick Settings", callback
                );
                return;
            case "brightness":
                setBrightness(payload.optInt("brightness", -1), callback);
                return;
            default:
                callback.onComplete(false, "This screen action is not supported.");
        }
    }

    private void reportGlobalAction(
            int globalAction, String label, ActionCallback callback
    ) {
        boolean accepted = performGlobalAction(globalAction);
        callback.onComplete(
                accepted,
                accepted
                        ? "Android " + label + " action dispatched."
                        : "Android rejected the " + label + " action."
        );
    }

    private void inspect(ActionCallback callback) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        StringBuilder output = new StringBuilder();
        if (root != null) appendNode(root, output, 0, new int[] {0});
        final String accessibleText = output.toString().trim();
        captureScreenshot((image, explanation) -> {
            activeScreenshotBase64 = image == null ? "" : image;
            String evidence = accessibleText.isEmpty()
                    ? "No accessible text or controls were exposed."
                    : accessibleText;
            if (!explanation.isEmpty()) evidence += "\n" + explanation;
            callback.onComplete(!accessibleText.isEmpty() || image != null, evidence);
        });
    }

    private interface ScreenshotCallback {
        void onComplete(String base64Jpeg, String explanation);
    }

    private void captureScreenshot(ScreenshotCallback callback) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            callback.onComplete(null,
                    "A screenshot fallback requires Android 11 or later.");
            return;
        }
        if (hasSensitiveInput()) {
            callback.onComplete(null,
                    "Screenshot withheld because a credential field is visible.");
            return;
        }
        Display display = getDisplay();
        int displayId = display == null ? Display.DEFAULT_DISPLAY : display.getDisplayId();
        takeScreenshot(displayId, handler::post, new TakeScreenshotCallback() {
            @Override
            public void onSuccess(ScreenshotResult screenshot) {
                HardwareBuffer hardwareBuffer = screenshot.getHardwareBuffer();
                if (hardwareBuffer == null) {
                    callback.onComplete(null,
                            "Android returned an empty screenshot buffer.");
                    return;
                }
                Bitmap source = null;
                Bitmap scaled = null;
                try {
                    source = Bitmap.wrapHardwareBuffer(
                            hardwareBuffer, screenshot.getColorSpace()
                    );
                    if (source == null) {
                        callback.onComplete(null,
                                "Android returned an unreadable screenshot buffer.");
                        return;
                    }
                    float scale = Math.min(
                            1f,
                            (float) MAX_SCREENSHOT_EDGE
                                    / Math.max(source.getWidth(), source.getHeight())
                    );
                    int width = Math.max(1, Math.round(source.getWidth() * scale));
                    int height = Math.max(1, Math.round(source.getHeight() * scale));
                    scaled = Bitmap.createScaledBitmap(source, width, height, true);
                    ByteArrayOutputStream output = new ByteArrayOutputStream();
                    boolean encoded = false;
                    for (int quality = 78; quality >= 48; quality -= 10) {
                        output.reset();
                        if (!scaled.compress(Bitmap.CompressFormat.JPEG, quality, output)) {
                            break;
                        }
                        if (output.size() <= MAX_SCREENSHOT_BYTES) {
                            encoded = true;
                            break;
                        }
                    }
                    if (!encoded) {
                        callback.onComplete(null,
                                "Screenshot exceeded the 300 KB evidence limit.");
                        return;
                    }
                    callback.onComplete(
                            Base64.encodeToString(output.toByteArray(), Base64.NO_WRAP),
                            "A bounded screenshot was captured for visual interpretation."
                    );
                } catch (RuntimeException error) {
                    Log.w(TAG, "Android screenshot encoding failed.", error);
                    callback.onComplete(null,
                            "Android could not encode a screenshot; accessible text is provided.");
                } finally {
                    if (scaled != null && scaled != source) scaled.recycle();
                    if (source != null) source.recycle();
                    hardwareBuffer.close();
                }
            }

            @Override
            public void onFailure(int errorCode) {
                callback.onComplete(null,
                        "Android screenshot capture failed (code " + errorCode
                                + "); accessible text is provided.");
            }
        });
    }

    private boolean hasSensitiveInput() {
        return hasSensitiveInput(getRootInActiveWindow(), 0);
    }

    private boolean hasSensitiveInput(AccessibilityNodeInfo node, int depth) {
        if (node == null || depth > 30 || !node.isVisibleToUser()) return false;
        if (isSensitiveInput(node)) return true;
        for (int index = 0; index < node.getChildCount(); index++) {
            if (hasSensitiveInput(node.getChild(index), depth + 1)) return true;
        }
        return false;
    }

    private boolean isSensitiveInput(AccessibilityNodeInfo node) {
        if (node == null) return false;
        if (node.isPassword()) return true;
        if (node.isEditable()) {
            int inputClass = node.getInputType() & InputType.TYPE_MASK_CLASS;
            if (inputClass == InputType.TYPE_CLASS_NUMBER
                    || inputClass == InputType.TYPE_CLASS_PHONE) {
                return true;
            }
        }
        String metadata = normalizeLabel(node.getHintText()) + " "
                + normalizeLabel(node.getViewIdResourceName());
        if (!node.isEditable()) {
            metadata += " " + normalizeLabel(node.getContentDescription())
                    + " " + normalizeLabel(node.getText());
        }
        return metadata.matches(
                "(?s).*\\b(password|passcode|pin|otp|one[- ]time\\s+code|"
                        + "verification code|security code|code|cvv)\\b.*"
        );
    }

    private void launchApp(String appName, ActionCallback callback) {
        String target = normalizeLabel(appName);
        if (target.isEmpty()) {
            callback.onComplete(false, "Provide an app name to search on the launcher.");
            return;
        }
        activeTargetPackage = appName.trim();
        expectedTargetPackage = activePackageName();
        activeLauncherPackage = "";
        if (!performGlobalAction(GLOBAL_ACTION_HOME)) {
            callback.onComplete(false, "Android could not open the home screen.");
            return;
        }
        handler.postDelayed(
                () -> scanLauncher(target, appName, callback,
                        false, false, 0),
                700
        );
    }

    private void scanLauncher(
            String target,
            String appName,
            ActionCallback callback,
            boolean appDrawerOpened,
            boolean searchAttempted,
            int scrollAttempts
    ) {
        if (isDeviceLocked()) {
            callback.onComplete(false, "Phone locked; no app was opened.");
            return;
        }
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (activeLauncherPackage.isEmpty()) {
            activeLauncherPackage = activePackageName();
        }
        AccessibilityNodeInfo appNode = findLabelNode(root, target, 0);
        if (appNode != null) {
            activateLauncherNode(appNode, appName, callback);
            return;
        }
        if (!appDrawerOpened) {
            swipeLauncher(appName, callback, false, searchAttempted,
                    scrollAttempts, true);
            return;
        }
        if (!searchAttempted) {
            AccessibilityNodeInfo search = findEditableNode(root, 0);
            if (search != null) {
                enterLauncherSearch(search, target, appName, callback);
                return;
            }
            AccessibilityNodeInfo searchButton = findSearchButton(root, 0);
            if (searchButton != null && searchButton.performAction(
                    AccessibilityNodeInfo.ACTION_CLICK
            )) {
                handler.postDelayed(() -> searchLauncher(
                        target, appName, callback, scrollAttempts
                ), 500);
                return;
            }
        }
        if (scrollAttempts >= 8) {
            callback.onComplete(false,
                    "The app was not visible or searchable from the Android launcher.");
            return;
        }
        swipeLauncher(appName, callback, true, true,
                scrollAttempts + 1, false);
    }

    private void searchLauncher(
            String target,
            String appName,
            ActionCallback callback,
            int scrollAttempts
    ) {
        AccessibilityNodeInfo search = findEditableNode(getRootInActiveWindow(), 0);
        if (search != null) {
            enterLauncherSearch(search, target, appName, callback);
            return;
        }
        scanLauncher(target, appName, callback,
                true, true, scrollAttempts);
    }

    private void enterLauncherSearch(
            AccessibilityNodeInfo search,
            String target,
            String appName,
            ActionCallback callback
    ) {
        Bundle arguments = new Bundle();
        arguments.putCharSequence(
                AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, target
        );
        if (!search.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, arguments)) {
            scanLauncher(target, appName, callback,
                    true, true, 0);
            return;
        }
        handler.postDelayed(() -> scanLauncher(
                target, appName, callback, true, true, 0
        ), 700);
    }

    private void swipeLauncher(
            String appName,
            ActionCallback callback,
            boolean appDrawerOpened,
            boolean searchAttempted,
            int scrollAttempts,
            boolean openDrawer
    ) {
        DisplayMetrics metrics = getResources().getDisplayMetrics();
        float startY = openDrawer ? metrics.heightPixels * 0.82f
                : metrics.heightPixels * 0.78f;
        float endY = openDrawer ? metrics.heightPixels * 0.34f
                : metrics.heightPixels * 0.28f;
        Path path = new Path();
        path.moveTo(metrics.widthPixels * 0.5f, startY);
        path.lineTo(metrics.widthPixels * 0.5f, endY);
        dispatch(new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(path, 0, 420))
                .build(), (success, resultText) -> {
                    if (!success) {
                        callback.onComplete(false,
                                "Android could not open or scroll the app drawer: "
                                        + resultText);
                        return;
                    }
                    handler.postDelayed(() -> scanLauncher(
                            normalizeLabel(appName), appName, callback,
                            openDrawer || appDrawerOpened, searchAttempted, scrollAttempts
                    ), 650);
                }, "Launcher gesture dispatched.");
    }

    private void activateLauncherNode(
            AccessibilityNodeInfo node,
            String appName,
            ActionCallback callback
    ) {
        AccessibilityNodeInfo clickable = node;
        while (clickable != null && !clickable.isClickable()) {
            clickable = clickable.getParent();
        }
        if (clickable != null && clickable.performAction(
                AccessibilityNodeInfo.ACTION_CLICK
        )) {
            handler.postDelayed(
                    () -> verifyLaunch(appName, callback, 0), 700
            );
            return;
        }
        Rect bounds = new Rect();
        node.getBoundsInScreen(bounds);
        tap(bounds.centerX(), bounds.centerY(), (success, resultText) -> {
            if (!success) {
                callback.onComplete(false,
                        "Could not click the launcher icon for " + appName + ": " + resultText);
                return;
            }
            handler.postDelayed(
                    () -> verifyLaunch(appName, callback, 0), 700
            );
        });
    }

    private void verifyLaunch(
            String appName,
            ActionCallback callback,
            int attempt
    ) {
        String visibleLabel = foregroundApplicationLabel();
        boolean correctApp = normalizeLabel(appName).equals(normalizeLabel(visibleLabel));
        if (correctApp && !activeLauncherPackage.equals(activePackageName())
                && !captureScreenText().isEmpty()) {
            callback.onComplete(true,
                    "Opened " + appName + " using the launcher UI and verified its "
                            + "foreground label and screen.");
            return;
        }
        if (attempt < 5 && !isDeviceLocked()) {
            handler.postDelayed(
                    () -> verifyLaunch(appName, callback, attempt + 1),
                    500
            );
            return;
        }
        callback.onComplete(false,
                "The launcher UI was searched for " + appName
                        + ", but that app's foreground screen could not be verified.");
    }

    private AccessibilityNodeInfo findLabelNode(
            AccessibilityNodeInfo node, String label, int depth
    ) {
        if (node == null || depth > 30 || !node.isVisibleToUser()) return null;
        if (label.equals(normalizeLabel(node.getText()))
                || label.equals(normalizeLabel(node.getContentDescription()))) {
            return node;
        }
        for (int index = 0; index < node.getChildCount(); index++) {
            AccessibilityNodeInfo found = findLabelNode(node.getChild(index), label, depth + 1);
            if (found != null) return found;
        }
        return null;
    }

    private AccessibilityNodeInfo findEditableNode(AccessibilityNodeInfo node, int depth) {
        if (node == null || depth > 30 || !node.isVisibleToUser()) return null;
        if (node.isEditable() && !isSensitiveInput(node)) return node;
        for (int index = 0; index < node.getChildCount(); index++) {
            AccessibilityNodeInfo found = findEditableNode(node.getChild(index), depth + 1);
            if (found != null) return found;
        }
        return null;
    }

    private void findVisibleEditableNodes(
            AccessibilityNodeInfo node,
            int depth,
            List<AccessibilityNodeInfo> candidates
    ) {
        if (node == null || depth > 30 || candidates.size() > 1
                || !node.refresh() || !node.isVisibleToUser()) {
            return;
        }
        if (node.isEditable() && node.isEnabled() && !isSensitiveInput(node)) {
            candidates.add(node);
            if (candidates.size() > 1) return;
        }
        for (int index = 0; index < node.getChildCount(); index++) {
            findVisibleEditableNodes(node.getChild(index), depth + 1, candidates);
            if (candidates.size() > 1) return;
        }
    }

    private AccessibilityNodeInfo findSearchButton(AccessibilityNodeInfo node, int depth) {
        if (node == null || depth > 30 || !node.isVisibleToUser()) return null;
        String text = normalizeLabel(node.getText());
        String description = normalizeLabel(node.getContentDescription());
        boolean searchLabel = text.contains("search") || text.contains("find apps")
                || description.contains("search") || description.contains("find apps");
        if (searchLabel && node.isClickable()) return node;
        for (int index = 0; index < node.getChildCount(); index++) {
            AccessibilityNodeInfo found = findSearchButton(node.getChild(index), depth + 1);
            if (found != null) return found;
        }
        return null;
    }

    private String normalizeLabel(CharSequence label) {
        return label == null ? "" : label.toString().trim()
                .replaceAll("\\s+", " ").toLowerCase(Locale.ROOT);
    }

    private void appendNode(
            AccessibilityNodeInfo node, StringBuilder output, int depth, int[] count
    ) {
        if (depth > 20 || count[0] >= 400 || output.length() >= 9500) return;
        count[0]++;
        if (node.isVisibleToUser()) {
            boolean sensitive = isSensitiveInput(node);
            CharSequence text = sensitive || node.isEditable() ? null : node.getText();
            CharSequence description = sensitive ? null : node.isEditable()
                    ? node.getHintText() : node.getContentDescription();
            boolean hasText = text != null && text.length() > 0;
            boolean hasDescription = description != null && description.length() > 0;
            if (hasText || hasDescription || node.isClickable() || node.isEditable()) {
                Rect bounds = new Rect();
                node.getBoundsInScreen(bounds);
                appendIndent(output, Math.min(depth, 10));
                if (hasText) appendBounded(output, text.toString());
                if (hasDescription) {
                    if (hasText) appendBounded(output, " | ");
                    appendBounded(output, description.toString());
                }
                if (!hasText && !hasDescription) {
                    appendBounded(output, sensitive ? "Credential field withheld"
                            : node.getClassName() == null
                                    ? "Control" : node.getClassName().toString());
                }
                appendBounded(output, " [" + bounds.left + "," + bounds.top
                        + "-" + bounds.right + "," + bounds.bottom + "]");
                if (node.isClickable()) appendBounded(output, " clickable");
                if (node.isEditable()) appendBounded(output, " editable");
                appendBounded(output, "\n");
            }
        }
        for (int index = 0; index < node.getChildCount(); index++) {
            AccessibilityNodeInfo child = node.getChild(index);
            if (child != null) appendNode(child, output, depth + 1, count);
            if (count[0] >= 400 || output.length() >= 9500) return;
        }
    }

    private void appendBounded(StringBuilder output, String value) {
        int remaining = 10000 - output.length();
        if (remaining > 0) output.append(value, 0, Math.min(remaining, value.length()));
    }

    private void appendIndent(StringBuilder output, int depth) {
        for (int index = 0; index < depth; index++) appendBounded(output, "  ");
    }

    private void tap(int x, int y, ActionCallback callback) {
        DisplayMetrics metrics = getResources().getDisplayMetrics();
        if (x < 0 || y < 0 || x >= metrics.widthPixels || y >= metrics.heightPixels) {
            callback.onComplete(false, "Tap coordinates are outside the current screen.");
            return;
        }
        Path path = new Path();
        path.moveTo(x, y);
        path.lineTo(x, y + (y < metrics.heightPixels - 1 ? 1 : -1));
        dispatch(new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(path, 0, 80))
                .build(), callback, "Tap input dispatched; the app outcome is unverified.");
    }

    private void longPress(int x, int y, ActionCallback callback) {
        DisplayMetrics metrics = getResources().getDisplayMetrics();
        if (x < 0 || y < 0 || x >= metrics.widthPixels || y >= metrics.heightPixels) {
            callback.onComplete(false, "Long-press coordinates are outside the current screen.");
            return;
        }
        if (hasSensitiveInput()) {
            callback.onComplete(
                    false,
                    "Screen interaction stopped because a credential field is visible."
            );
            return;
        }
        Path path = new Path();
        path.moveTo(x, y);
        path.lineTo(x, y + (y < metrics.heightPixels - 1 ? 1 : -1));
        dispatch(new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(path, 0, 900))
                .build(), callback,
                "Long-press dispatched; the resulting screen must be verified.");
    }

    private void scroll(
            int x, int y, String direction, int amount, ActionCallback callback
    ) {
        DisplayMetrics metrics = getResources().getDisplayMetrics();
        if (x < 0 || y < 0 || x >= metrics.widthPixels || y >= metrics.heightPixels
                || !("up".equals(direction) || "down".equals(direction))
                || amount < 1 || amount > 10) {
            callback.onComplete(false, "Scroll coordinates or amount are invalid.");
            return;
        }
        float sign = "down".equals(direction) ? -1 : 1;
        float available = sign < 0 ? y : metrics.heightPixels - y;
        float distance = Math.min(available - 1, 80f * amount);
        if (distance < 20) {
            callback.onComplete(false, "There is not enough screen space to scroll here.");
            return;
        }
        Path path = new Path();
        path.moveTo(x, y);
        path.lineTo(x, y + sign * distance);
        dispatch(new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(path, 0, 350))
                .build(), callback, "Scroll input dispatched; the app outcome is unverified.");
    }

    private void swipe(
            int x, int y, String direction, int amount, ActionCallback callback
    ) {
        DisplayMetrics metrics = getResources().getDisplayMetrics();
        if (x < 0 || y < 0 || x >= metrics.widthPixels || y >= metrics.heightPixels
                || !("left".equals(direction) || "right".equals(direction))
                || amount < 1 || amount > 10) {
            callback.onComplete(false, "Swipe coordinates or direction are invalid.");
            return;
        }
        float sign = "left".equals(direction) ? -1 : 1;
        float available = sign < 0 ? x : metrics.widthPixels - x;
        float distance = Math.min(available - 1, 100f * amount);
        if (distance < 20) {
            callback.onComplete(false, "There is not enough screen space to swipe here.");
            return;
        }
        Path path = new Path();
        path.moveTo(x, y);
        path.lineTo(x + sign * distance, y);
        dispatch(new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(path, 0, 350))
                .build(), callback,
                "Horizontal swipe dispatched; the resulting screen must be verified.");
    }

    private void setBrightness(int percent, ActionCallback callback) {
        if (percent < 0 || percent > 100) {
            callback.onComplete(false, "Brightness must be between 0 and 100 percent.");
            return;
        }
        if (!Settings.System.canWrite(this)) {
            callback.onComplete(
                    false,
                    "Android has not granted Jalora permission to change system brightness."
            );
            return;
        }
        try {
            int mode = Settings.System.getInt(
                    getContentResolver(), Settings.System.SCREEN_BRIGHTNESS_MODE
            );
            if (mode == Settings.System.SCREEN_BRIGHTNESS_MODE_AUTOMATIC) {
                callback.onComplete(
                        false,
                        "Adaptive brightness is enabled. Change that setting on the "
                                + "phone before requesting a manual brightness level."
                );
                return;
            }
            int value = Math.round(percent * 255f / 100f);
            boolean changed = Settings.System.putInt(
                    getContentResolver(), Settings.System.SCREEN_BRIGHTNESS, value
            );
            boolean verified = changed && brightnessMatches(percent);
            callback.onComplete(
                    verified,
                    verified
                            ? "Brightness setting verified at " + percent + " percent."
                            : "Android did not confirm the requested brightness setting."
            );
        } catch (Settings.SettingNotFoundException | SecurityException error) {
            callback.onComplete(
                    false,
                    "Android denied or could not read the brightness setting: "
                            + error.getClass().getSimpleName()
            );
        }
    }

    private boolean brightnessMatches(int percent) {
        if (percent < 0 || percent > 100 || !Settings.System.canWrite(this)) {
            return false;
        }
        try {
            int expected = Math.round(percent * 255f / 100f);
            int actual = Settings.System.getInt(
                    getContentResolver(), Settings.System.SCREEN_BRIGHTNESS
            );
            return actual == expected;
        } catch (Settings.SettingNotFoundException | SecurityException error) {
            return false;
        }
    }

    private void type(String text, ActionCallback callback) {
        if (text.isEmpty() || text.length() > 2000) {
            callback.onComplete(false, "Text must contain between 1 and 2,000 characters.");
            return;
        }
        AccessibilityNodeInfo root = getRootInActiveWindow();
        AccessibilityNodeInfo focused = root == null
                ? null : root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (focused != null && focused.isEditable() && isSensitiveInput(focused)) {
            callback.onComplete(
                    false,
                    "For safety, enter passwords, PINs, verification codes, and "
                            + "numeric/phone values directly on the phone."
            );
            return;
        }
        if (focused == null || !focused.refresh() || !focused.isEditable()
                || !focused.isEnabled() || !focused.isVisibleToUser()) {
            List<AccessibilityNodeInfo> candidates = new ArrayList<>();
            findVisibleEditableNodes(root, 0, candidates);
            if (candidates.size() != 1) {
                callback.onComplete(
                        false,
                        candidates.isEmpty()
                                ? "No visible editable field is available. Open the intended "
                                        + "screen and try again."
                                : "Multiple editable fields are visible. Select the intended "
                                        + "field on the phone and retry."
                );
                return;
            }
            focused = candidates.get(0);
        }
        if (isSensitiveInput(focused)) {
            callback.onComplete(
                    false,
                    "For safety, enter passwords, PINs, verification codes, and "
                            + "numeric/phone values "
                            + "directly on the phone."
            );
            return;
        }
        CharSequence rootPackage = root.getPackageName();
        String expectedPackage = rootPackage == null ? "" : rootPackage.toString();
        if (expectedPackage.isEmpty()) {
            callback.onComplete(
                    false,
                    "Android could not identify the foreground app; no text was entered."
            );
            return;
        }
        if (!focused.isFocused()) {
            focused.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
            boolean refreshed = focused.refresh();
            if ((!refreshed || !focused.isFocused()) && focused.isClickable()) {
                focused.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                refreshed = focused.refresh();
            }
            if (!refreshed || !focused.isFocused()) {
                callback.onComplete(
                        false,
                        "Android did not focus the selected text field; no text was entered."
                );
                return;
            }
        }
        Bundle arguments = new Bundle();
        arguments.putCharSequence(
                AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text
        );
        boolean accepted = focused.performAction(
                AccessibilityNodeInfo.ACTION_SET_TEXT, arguments
        );
        if (!accepted) {
            callback.onComplete(false, "The focused field rejected the text input.");
            return;
        }
        boolean refreshed = focused.refresh();
        CharSequence actualText = focused.getText();
        if (!expectedPackage.equals(activePackageName())) {
            callback.onComplete(
                    false,
                    "Android accepted the text action, but the foreground app changed "
                            + "before verification."
            );
            return;
        }
        if (!refreshed || actualText == null || !text.contentEquals(actualText)) {
            callback.onComplete(
                    false,
                    "Android accepted the text action, but the refreshed field did not "
                            + "confirm the exact requested text."
            );
            return;
        }
        callback.onComplete(true, "Text entered and verified.");
    }

    private void pressKey(String key, ActionCallback callback) {
        if ("Esc".equals(key)) {
            boolean accepted = performGlobalAction(GLOBAL_ACTION_BACK);
            callback.onComplete(
                    accepted,
                    accepted ? "Android Back action dispatched." : "Android rejected Back."
            );
            return;
        }
        if ("Enter".equals(key)) {
            AccessibilityNodeInfo root = getRootInActiveWindow();
            AccessibilityNodeInfo focused = root == null
                    ? null : root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            boolean accepted = focused != null && !isSensitiveInput(focused)
                    && focused.performAction(
                    AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.getId()
            );
            callback.onComplete(
                    accepted,
                    accepted ? "Enter action dispatched." : "The focused field rejected Enter."
            );
            return;
        }
        callback.onComplete(false, "This focused control does not support Enter.");
    }

    private void dispatch(
            GestureDescription gesture,
            ActionCallback callback,
            String successMessage
    ) {
        boolean dispatched = dispatchGesture(
                gesture,
                new GestureResultCallback() {
                    @Override
                    public void onCompleted(GestureDescription completedGesture) {
                        callback.onComplete(true, successMessage);
                    }

                    @Override
                    public void onCancelled(GestureDescription cancelledGesture) {
                        callback.onComplete(false, "Android cancelled the screen gesture.");
                    }
                },
                null
        );
        if (!dispatched) {
            callback.onComplete(false, "Android could not dispatch the screen gesture.");
        }
    }
}
