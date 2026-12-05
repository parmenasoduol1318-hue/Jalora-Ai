package com.jalora.companion;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputType;
import android.util.Log;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.security.GeneralSecurityException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private static final String TAG = "JaloraCompanion";
    private static final int REQUEST_POST_NOTIFICATIONS = 24132;
    private static final int REQUEST_LOCATION_PERMISSION = 24133;
    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private SecureStore secureStore;
    private EditText backendInput;
    private EditText pairingLinkInput;
    private CheckBox allowPrivateLanHttp;
    private TextView statusView;
    private TextView pairingDetailsView;
    private TextView connectionHelpView;
    private Button approvePairingButton;
    private Button connectionTestButton;
    private Button reviewPairingButton;
    private ProgressBar connectionProgress;
    private ProgressBar pairingProgress;
    private String pendingPairRequestId = "";
    private String pendingPairCode = "";
    private boolean pendingLocationReporting;
    private String deviceToken = "";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        secureStore = new SecureStore(this);
        buildInterface();
        try {
            backendInput.setText(secureStore.getBaseUrl());
            deviceToken = secureStore.getToken();
            allowPrivateLanHttp.setChecked(
                    BuildConfig.DEBUG && secureStore.allowPrivateLanHttp()
            );
            DeviceApi.setAllowPrivateLanHttp(allowPrivateLanHttp.isChecked());
            updateConnectionStatus();
            if (!deviceToken.isEmpty()) {
                requestNotificationPermissionAndStartService();
            }
        } catch (GeneralSecurityException | IOException error) {
            setStatus("Stored device credentials could not be opened. Disconnect and pair again.");
        }
        handlePairingIntent(getIntent());
    }

    @Override
    protected void onResume() {
        super.onResume();
        updateConnectionStatus();
        if (!deviceToken.isEmpty() && hasNotificationPermission()) {
            CompanionForegroundService.start(this);
        }
    }

    @Override
    public void onRequestPermissionsResult(
            int requestCode, String[] permissions, int[] grantResults
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQUEST_LOCATION_PERMISSION) {
            if (hasApproximateLocationPermission()) {
                approvePairing();
            } else {
                approvePairingButton.setEnabled(true);
                setStatus("Location permission was not granted. Approve this pairing "
                        + "only after enabling approximate location, or reject the request.");
            }
            return;
        }
        if (requestCode != REQUEST_POST_NOTIFICATIONS) return;
        if (hasNotificationPermission()) {
            CompanionForegroundService.start(this);
            setStatus("Notification permission granted; background companion starting.");
        } else {
            setStatus("Notifications are disabled. The persistent background-service "
                    + "notification is required for reliable polling. Enable Jalora "
                    + "notifications in Android Settings, then return here.");
        }
    }

    private boolean hasNotificationPermission() {
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU
                || checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                        == PackageManager.PERMISSION_GRANTED;
    }

    private boolean hasApproximateLocationPermission() {
        return checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
    }

    private void requestNotificationPermissionAndStartService() {
        if (hasNotificationPermission()) {
            CompanionForegroundService.start(this);
            return;
        }
        requestPermissions(
                new String[]{Manifest.permission.POST_NOTIFICATIONS},
                REQUEST_POST_NOTIFICATIONS
        );
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handlePairingIntent(intent);
    }

    @Override
    protected void onDestroy() {
        executor.shutdownNow();
        super.onDestroy();
    }

    private void buildInterface() {
        ScrollView scroll = new ScrollView(this);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        int padding = dp(18);
        page.setPadding(padding, padding, padding, padding);
        scroll.addView(page);
        setContentView(scroll);

        TextView heading = new TextView(this);
        heading.setText("Jalora Android Companion");
        heading.setTextSize(24);
        page.addView(heading, matchWrap());
        addText(page,
                "Screen access is opt-in. Enable Android Accessibility only if you "
                + "trust this device. After pairing, the Accessibility service "
                + "restores heartbeat and command polling automatically when "
                + "Android reconnects it. Start supported tasks from Jalora web; "
                + "the phone must be unlocked for screen actions.");

        backendInput = new EditText(this);
        backendInput.setSingleLine(true);
        backendInput.setHint(
                "Backend URL, e.g. https://api.example.com or http://localhost:8000"
        );
        backendInput.setInputType(InputType.TYPE_CLASS_TEXT
                | InputType.TYPE_TEXT_VARIATION_URI);
        page.addView(backendInput, matchWrap());
        allowPrivateLanHttp = new CheckBox(this);
        allowPrivateLanHttp.setText(
                "Allow unencrypted HTTP to a private Wi-Fi IP (debug only)"
        );
        allowPrivateLanHttp.setVisibility(
                BuildConfig.DEBUG ? ViewGroup.VISIBLE : ViewGroup.GONE
        );
        allowPrivateLanHttp.setOnCheckedChangeListener((button, checked) -> {
            DeviceApi.setAllowPrivateLanHttp(checked);
            try {
                secureStore.saveAllowPrivateLanHttp(checked);
            } catch (IOException error) {
                setStatus(error.getMessage());
            }
            if (connectionHelpView != null) updateConnectionStatus();
        });
        page.addView(allowPrivateLanHttp, matchWrap());
        addText(page,
                "Use this only on a trusted private Wi-Fi network. HTTP does not "
                + "encrypt the device token. Use an HTTPS backend for normal or "
                + "off-network use.");

        Button accessibilityButton = button("Open Android accessibility settings");
        accessibilityButton.setOnClickListener(view -> startActivity(
                new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
        ));
        page.addView(accessibilityButton, matchWrap());
        Button notificationButton = button("Open Jalora notification settings");
        notificationButton.setOnClickListener(view -> startActivity(
                new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                        .putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName())
        ));
        page.addView(notificationButton, matchWrap());
        Button appPermissionsButton = button("Open Jalora app permissions");
        appPermissionsButton.setOnClickListener(view -> startActivity(
                new Intent(
                        Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.parse("package:" + getPackageName())
                )
        ));
        page.addView(appPermissionsButton, matchWrap());
        Button batteryButton = button("Review battery optimization settings");
        batteryButton.setOnClickListener(view -> startActivity(
                new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)
        ));
        page.addView(batteryButton, matchWrap());
        Button brightnessPermissionButton =
                button("Allow system brightness changes");
        brightnessPermissionButton.setOnClickListener(view -> {
            if (Settings.System.canWrite(this)) {
                setStatus("Android has already granted brightness control.");
                return;
            }
            Intent intent = new Intent(
                    Settings.ACTION_MANAGE_WRITE_SETTINGS,
                    Uri.parse("package:" + getPackageName())
            );
            startActivity(intent);
        });
        page.addView(brightnessPermissionButton, matchWrap());
        connectionTestButton = button("Test Jalora server connection");
        connectionTestButton.setOnClickListener(view -> testServerConnection());
        page.addView(connectionTestButton, matchWrap());
        statusView = addText(page, "Not paired.");
        connectionProgress = new ProgressBar(this);
        connectionProgress.setIndeterminate(true);
        connectionProgress.setVisibility(View.GONE);
        page.addView(connectionProgress, matchWrap());
        connectionHelpView = addText(page, "");

        pairingLinkInput = new EditText(this);
        pairingLinkInput.setMinLines(2);
        pairingLinkInput.setHint(
                "Paste the one-time link or open it from Jalora web"
        );
        page.addView(pairingLinkInput, matchWrap());
        addText(page,
                "Jalora web can open this app directly or show a QR code. "
                + "Review the requesting account and permissions here before "
                + "approving; the link never contains the device token.");
        reviewPairingButton = button("Review pairing request");
        reviewPairingButton.setOnClickListener(view -> reviewPairing());
        page.addView(reviewPairingButton, matchWrap());
        pairingProgress = new ProgressBar(this);
        pairingProgress.setIndeterminate(true);
        pairingProgress.setVisibility(View.GONE);
        page.addView(pairingProgress, matchWrap());

        pairingDetailsView = addText(page, "");
        approvePairingButton = button("Approve pairing on this Android device");
        approvePairingButton.setEnabled(false);
        approvePairingButton.setOnClickListener(view -> approvePairing());
        page.addView(approvePairingButton, matchWrap());

        Button disconnect = button("Disconnect this device");
        disconnect.setOnClickListener(view -> disconnect());
        page.addView(disconnect, matchWrap());

        addText(page,
                "Android and device manufacturers control background execution. "
                + "Battery optimization or network interruptions can still pause "
                + "the companion. Heartbeat and command-poll status are shown "
                + "separately. Screen control is unavailable while the phone is "
                + "locked; Android may require reopening the app after a force-stop.");
    }

    private void handlePairingIntent(Intent intent) {
        Uri deepLink = intent == null ? null : intent.getData();
        if (deepLink == null
                || !"jalora-companion".equalsIgnoreCase(deepLink.getScheme())
                || !"pair".equalsIgnoreCase(deepLink.getHost())) {
            return;
        }
        String pairingUrl = deepLink.getQueryParameter("pairing_url");
        Uri parsedPairingUrl = pairingUrl == null ? null : Uri.parse(pairingUrl);
        String scheme = parsedPairingUrl == null ? null : parsedPairingUrl.getScheme();
        if (pairingUrl == null
                || pairingUrl.length() > 4096
                || parsedPairingUrl.getHost() == null
                || parsedPairingUrl.getUserInfo() != null
                || !"/device-companion".equals(parsedPairingUrl.getPath())
                || !("http".equalsIgnoreCase(scheme)
                    || "https".equalsIgnoreCase(scheme))) {
            Log.w(TAG, "Pairing deep link rejected detail=invalid_pairing_url");
            setStatus("The Android pairing link is invalid or incomplete.");
            return;
        }
        pairingLinkInput.setText(pairingUrl);
        setStatus("One-time pairing link loaded. Review the Jalora account and permissions.");
        reviewPairing();
    }

    private void reviewPairing() {
        pendingPairRequestId = "";
        pendingPairCode = "";
        pendingLocationReporting = false;
        approvePairingButton.setEnabled(false);
        pairingDetailsView.setText("");
        String enteredLink = pairingLinkInput.getText().toString().trim();
        if (enteredLink.isEmpty()) {
            Log.w(TAG, "Pairing link validation failed detail=missing_link");
            setStatus("Enter the one-time Jalora pairing link first.");
            return;
        }
        Uri pairingUri = Uri.parse(enteredLink);
        String scheme = pairingUri.getScheme();
        if (pairingUri.getHost() == null || pairingUri.getUserInfo() != null
                || !("http".equalsIgnoreCase(scheme)
                    || "https".equalsIgnoreCase(scheme))) {
            Log.w(TAG, "Pairing link validation failed detail=invalid_origin");
            setStatus("The pairing link must be a valid Jalora HTTP(S) URL.");
            return;
        }
        String fragment = pairingUri.getFragment();
        if (fragment == null || fragment.isEmpty()) {
            Log.w(TAG, "Pairing link validation failed detail=missing_fragment");
            setStatus("The pairing link is missing its one-time pairing code.");
            return;
        }
        Uri fragmentValues = Uri.parse("https://pair.local/?" + fragment);
        String requestId = fragmentValues.getQueryParameter("pair_request_id");
        String pairingCode = fragmentValues.getQueryParameter("pair_code");
        if (requestId == null || requestId.trim().isEmpty()
                || pairingCode == null || pairingCode.trim().isEmpty()) {
            Log.w(TAG, "Pairing link validation failed detail=missing_request_id_or_code");
            setStatus("The pairing link is invalid or incomplete.");
            return;
        }
        final boolean allowPrivateHttp = allowPrivateLanHttp.isChecked();
        String linkOrigin = pairingUri.buildUpon()
                .path("")
                .clearQuery()
                .fragment(null)
                .build()
                .toString()
                .replaceAll("/+$", "");
        String configuredBase = "";
        try {
            configuredBase = DeviceApi.normalizeBaseUrl(
                    backendInput.getText().toString(),
                    allowPrivateHttp
            );
        } catch (IOException error) {
            if (usesLoopbackHost(linkOrigin)) {
                Log.w(TAG, "Pairing review input rejected detail=invalid_backend_origin");
                setStatus(error.getMessage());
                return;
            }
        }
        final String linkBase;
        try {
            linkBase = DeviceApi.normalizeBaseUrl(linkOrigin, allowPrivateHttp);
        } catch (IOException error) {
            Log.w(TAG, "Pairing link origin rejected detail=unsupported_origin");
            setStatus(error.getMessage());
            return;
        }
        boolean usesWebsiteOrigin = !usesLoopbackHost(linkOrigin)
                && !linkBase.equalsIgnoreCase(configuredBase);
        if (usesWebsiteOrigin) {
            reviewPairingButton.setEnabled(false);
            setStatus("The pairing website and configured backend differ.");
            new AlertDialog.Builder(this)
                    .setTitle("Confirm Jalora pairing server")
                    .setMessage(
                            "This link will send its one-time pairing code to "
                                    + linkBase + ". Continue only if this is the "
                                    + "Jalora website where you created the request."
                    )
                    .setPositiveButton("Use website origin", (dialog, which) -> {
                        backendInput.setText(linkBase);
                        updateConnectionStatus();
                        beginPairingReview(
                                linkBase,
                                requestId,
                                pairingCode,
                                allowPrivateHttp,
                                true
                        );
                    })
                    .setNegativeButton("Cancel", (dialog, which) -> {
                        reviewPairingButton.setEnabled(true);
                        setStatus("Pairing review canceled. No pairing code was sent.");
                    })
                    .setOnCancelListener(dialog -> {
                        reviewPairingButton.setEnabled(true);
                        setStatus("Pairing review canceled. No pairing code was sent.");
                    })
                    .show();
            return;
        }
        String base = usesLoopbackHost(linkOrigin) ? configuredBase : linkBase;
        beginPairingReview(
                base,
                requestId,
                pairingCode,
                allowPrivateHttp,
                false
        );
    }

    private void beginPairingReview(
            String base,
            String requestId,
            String pairingCode,
            boolean allowPrivateHttp,
            boolean usingWebsiteOrigin
    ) {
        reviewPairingButton.setEnabled(false);
        pairingProgress.setVisibility(View.VISIBLE);
        setStatus((usingWebsiteOrigin
                ? "Using the pairing website origin for Jalora API requests. "
                : "")
                + "Reviewing pairing request with POST "
                + "/api/devices/pair-requests/{id}/target...");
        executor.execute(() -> {
            try {
                DeviceApi.ApiResponse response = DeviceApi.postResponse(
                        base,
                        "/api/devices/pair-requests/" + Uri.encode(requestId) + "/target",
                        "",
                        json().put("pairing_code", pairingCode)
                );
                JSONObject pair = response.body;
                if (!"android".equals(pair.optString("platform"))) {
                    throw new IOException(
                            "This native screen-control companion accepts Android pairings only."
                    );
                }
                JSONArray requestedScopes = pair.optJSONArray("scopes");
                boolean requestsScreenControl =
                        hasScope(requestedScopes, "remote.screen.control");
                boolean requestsLocation =
                        hasScope(requestedScopes, "location.report");
                if (!requestsScreenControl && !requestsLocation) {
                    throw new IOException(
                            "This pairing does not request a permission supported by "
                                    + "the native Android companion."
                    );
                }
                secureStore.saveBaseUrl(base);
                secureStore.saveAllowPrivateLanHttp(allowPrivateHttp);
                String requestStatus = pair.optString("status", "unknown");
                String scopes = requestedScopes.toString();
                String details = "Pair " + pair.optString("name")
                            + " with the Jalora account " + pair.optString("requested_by")
                            + "?\nRequest status: " + requestStatus
                            + "\nPermissions: " + scopes
                            + (requestsLocation
                                ? "\nApproximate location may be reported while the "
                                        + "foreground companion service is active."
                                : "")
                            + "\nBackend: " + base
                            + "\nThe device token will be stored encrypted on this phone.";
                String message;
                boolean canApprove = "pending".equals(requestStatus);
                if (canApprove) {
                    message = "Pairing details received (HTTP "
                                + response.statusCode
                                + "). Verify the account and permissions before approving.";
                } else {
                    message = pairingStatusMessage(requestStatus);
                }
                runOnUiThread(() -> {
                    pairingDetailsView.setText(details);
                    if (canApprove) {
                            pendingPairRequestId = requestId;
                            pendingPairCode = pairingCode;
                            pendingLocationReporting = requestsLocation;
                    }
                    approvePairingButton.setEnabled(canApprove);
                    setStatus(message);
                    reviewPairingButton.setEnabled(true);
                    pairingProgress.setVisibility(View.GONE);
                });
            } catch (IOException | JSONException error) {
                Log.w(TAG, "Pairing review failed method=POST "
                            + "/api/devices/pair-requests/{id}/target detail="
                            + safeErrorType(error));
                runOnUiThread(() -> {
                    setStatus("Pairing review failed: " + errorMessage(error));
                    reviewPairingButton.setEnabled(true);
                    pairingProgress.setVisibility(View.GONE);
                });
            }
        });
    }

    private void approvePairing() {
        if (pendingPairRequestId.isEmpty() || pendingPairCode.isEmpty()) {
            setStatus("Review a pending pairing request before approving it.");
            return;
        }
        if (pendingLocationReporting && !hasApproximateLocationPermission()) {
            setStatus("Approximate location permission is required for this pairing. "
                    + "Android will ask before the device is paired.");
            requestPermissions(
                    new String[]{Manifest.permission.ACCESS_COARSE_LOCATION},
                    REQUEST_LOCATION_PERMISSION
            );
            return;
        }
        approvePairingButton.setEnabled(false);
        setStatus("Approving the reviewed pairing request...");
        final String requestId = pendingPairRequestId;
        final String pairingCode = pendingPairCode;
        final boolean allowPrivateHttp = allowPrivateLanHttp.isChecked();
        final String base;
        try {
            base = DeviceApi.normalizeBaseUrl(
                    backendInput.getText().toString(),
                    allowPrivateHttp
            );
        } catch (IOException error) {
            approvePairingButton.setEnabled(true);
            setStatus(error.getMessage());
            return;
        }
        executor.execute(() -> {
            try {
                secureStore.saveBaseUrl(base);
                secureStore.saveAllowPrivateLanHttp(allowPrivateHttp);
                JSONObject approved = DeviceApi.post(
                        base,
                        "/api/devices/pair-requests/"
                                + Uri.encode(requestId) + "/approve",
                        "",
                        json().put("confirm", true).put("pairing_code", pairingCode)
                );
                JSONObject device = approved.getJSONObject("device");
                String token = approved.getString("device_token");
                boolean locationReporting = hasScope(
                        device.optJSONArray("scopes"), "location.report"
                );
                secureStore.saveLocationReportingEnabled(locationReporting);
                secureStore.saveToken(token);
                runOnUiThread(() -> {
                    deviceToken = token;
                    pendingPairRequestId = "";
                    pendingPairCode = "";
                    pendingLocationReporting = false;
                    pairingLinkInput.setText("");
                    pairingDetailsView.setText("");
                    ScreenAccessibilityService service =
                            ScreenAccessibilityService.getInstance();
                    if (service != null) service.credentialsUpdated();
                    requestNotificationPermissionAndStartService();
                    updateConnectionStatus();
                    setStatus("Pairing approved (HTTP 200). Paired as "
                            + device.optString("name") + ". "
                            + (locationReporting
                                ? "Approximate location reporting is enabled while the "
                                        + "foreground companion runs. "
                                : "")
                            + (hasScope(device.optJSONArray("scopes"), "remote.screen.control")
                                ? service == null
                                    ? "Enable Accessibility once to receive background screen tasks."
                                    : "Background screen tasks are ready under the pairing grant."
                                : "Screen control was not granted."));
                    testServerConnection();
                });
            } catch (IOException | GeneralSecurityException | JSONException error) {
                runOnUiThread(() -> {
                    approvePairingButton.setEnabled(true);
                    setStatus(error.getMessage());
                });
            }
        });
    }

    private void disconnect() {
        executor.execute(() -> {
            try {
                secureStore.clearToken();
                secureStore.clearPendingResult();
                runOnUiThread(() -> {
                    deviceToken = "";
                    CompanionForegroundService.stop(MainActivity.this);
                    ScreenAccessibilityService service =
                            ScreenAccessibilityService.getInstance();
                    if (service != null) service.credentialsUpdated();
                    setStatus("Disconnected. The device token was removed.");
                });
            } catch (IOException error) {
                runOnUiThread(() -> setStatus(error.getMessage()));
            }
        });
    }

    private void updateConnectionStatus() {
        if (statusView == null) return;
        ScreenAccessibilityService service = ScreenAccessibilityService.getInstance();
        String connection = deviceToken.isEmpty()
                ? "Pairing: not paired."
                : "Pairing: active. Accessibility service: "
                        + (service == null
                                ? "not currently connected; check Android settings."
                                : "connected.");
        if (service != null) {
            connection += "\nCommand polling: " + service.commandPollStatus() + ".";
        }
        String savedStatus = secureStore.getConnectionStatus();
        if (!deviceToken.isEmpty() && !savedStatus.isEmpty()) {
            connection += "\nHeartbeat: " + savedStatus;
        }
        if (!deviceToken.isEmpty() && secureStore.locationReportingEnabled()) {
            if (!hasNotificationPermission()) {
                connection += "\nLocation reporting paused; allow notifications so the "
                        + "foreground companion can run.";
            } else if (!hasApproximateLocationPermission()) {
                connection += "\nLocation reporting paused; grant approximate location "
                        + "in app permissions.";
            } else {
                connection += "\nLocation scope and Android permissions are enabled.";
            }
        }
        statusView.setText(connection);
        if (connectionHelpView != null) {
            String base = backendInput.getText().toString().trim();
            if (base.isEmpty()) {
                connectionHelpView.setText(
                        "Enter the backend origin used by Jalora. For wireless "
                                + "local development, use the PC's private Wi-Fi "
                                + "IP and the backend port; each phone needs its own "
                                + "approved pairing."
                );
            } else if (usesLoopbackHost(base)) {
                connectionHelpView.setText(loopbackConnectionHelp(base));
            } else if (allowPrivateLanHttp.isChecked()) {
                connectionHelpView.setText(
                        "Debug-only private-LAN HTTP is enabled. Keep the phone and "
                                + "PC on trusted Wi-Fi; HTTP does not encrypt the "
                                + "device token. Use HTTPS for normal/off-network use."
                );
            } else {
                connectionHelpView.setText(
                        "The companion requires a reachable HTTPS backend. For a "
                                + "local private Wi-Fi address, explicitly enable "
                                + "the debug-only HTTP option above."
                );
            }
        }
    }

    private void testServerConnection() {
        final String base;
        final String token = deviceToken;
        final boolean allowPrivateHttp = allowPrivateLanHttp.isChecked();
        try {
            base = DeviceApi.normalizeBaseUrl(
                    backendInput.getText().toString(),
                    allowPrivateHttp
            );
        } catch (IOException error) {
            Log.w(TAG, "Connection test input rejected detail=invalid_backend_origin");
            setStatus(error.getMessage());
            return;
        }

        connectionTestButton.setEnabled(false);
        connectionProgress.setVisibility(View.VISIBLE);
        setStatus("Testing backend with GET /api/health...");
        executor.execute(() -> {
            String result;
            try {
                DeviceApi.ApiResponse health = DeviceApi.getResponse(
                        base,
                        "/api/health",
                        ""
                );
                String healthStatus = health.body.optString("status", "unknown");
                String databaseStatus = health.body.optString("database", "unknown");
                if (!"ok".equals(healthStatus)) {
                    throw new IOException(
                            "GET /api/health returned HTTP " + health.statusCode
                                    + " with status=" + healthStatus
                                    + ", database=" + databaseStatus + "."
                    );
                }
                secureStore.saveBaseUrl(base);
                secureStore.saveAllowPrivateLanHttp(allowPrivateHttp);
                DeviceApi.setAllowPrivateLanHttp(allowPrivateHttp);
                StringBuilder message = new StringBuilder(
                        "Connected: GET /api/health returned HTTP "
                                + health.statusCode + " (status=" + healthStatus
                                + ", database=" + databaseStatus + ")."
                );
                if (token.isEmpty()) {
                    message.append(" This phone is not paired yet; review and "
                            + "approve a pairing request to enable device heartbeats.");
                } else {
                    try {
                        DeviceApi.ApiResponse heartbeat = DeviceApi.postResponse(
                                base,
                                "/api/devices/heartbeat",
                                token,
                                new JSONObject()
                        );
                        if (!"paired".equals(
                                heartbeat.body.optString("registration_status")
                        ) || !"online".equals(
                                heartbeat.body.optString("reachability")
                        )) {
                            throw new IOException(
                                    "The backend did not confirm this phone as online."
                            );
                        }
                        message.append(" Authenticated heartbeat returned HTTP ")
                                .append(heartbeat.statusCode).append("; device is online.");
                        ScreenAccessibilityService service =
                                ScreenAccessibilityService.getInstance();
                        if (service == null) {
                            message.append(" Enable Jalora in Android Accessibility "
                                    + "settings before using screen controls.");
                        } else {
                            service.credentialsUpdated();
                            message.append(" Screen Accessibility is enabled; unlock "
                                    + "the phone before screen actions.");
                        }
                    } catch (DeviceApi.ApiException error) {
                        throw new IOException(
                                "Backend health succeeded (HTTP " + health.statusCode
                                        + "), but device heartbeat failed: "
                                        + error.getMessage(),
                                error
                        );
                    }
                }
                result = message.toString();
                secureStore.saveConnectionStatus(result);
            } catch (IOException error) {
                String detail = errorMessage(error);
                String savedStatus = "The last backend connection test failed.";
                try {
                    secureStore.saveConnectionStatus(savedStatus);
                } catch (IOException saveError) {
                    savedStatus =
                            "The connection test failed, and its status could not be saved.";
                }
                final String statusMessage = savedStatus;
                String guidance = usesLoopbackHost(base)
                        ? loopbackConnectionHelp(base)
                        : allowPrivateHttp
                            ? " Confirm both devices are on the same trusted Wi-Fi, "
                                + "the backend listens on the PC's private IP, and "
                                + "the firewall allows this port."
                            : " Check that the backend is running and that this "
                                + "HTTPS address is reachable from the phone.";
                result = statusMessage + " " + detail + " " + guidance;
            }
            String finalResult = result;
            runOnUiThread(() -> {
                connectionTestButton.setEnabled(true);
                connectionProgress.setVisibility(View.GONE);
                setStatus(finalResult);
            });
        });
    }

    private String pairingStatusMessage(String status) {
        switch (status) {
            case "expired":
                return "This pairing request has expired. Create a new request in Jalora.";
            case "approved":
                return "This pairing request was already approved and its one-time link was used.";
            case "rejected":
                return "This pairing request was rejected and cannot be approved.";
            default:
                return "This pairing request is not pending (status: " + status + ").";
        }
    }

    private String errorMessage(Exception error) {
        String message = error.getMessage();
        return message == null || message.trim().isEmpty()
                ? "No HTTP response (" + error.getClass().getSimpleName() + ")."
                : message;
    }

    private String safeErrorType(Exception error) {
        if (error instanceof DeviceApi.ApiException) {
            DeviceApi.ApiException apiError = (DeviceApi.ApiException) error;
            return "HTTP_" + apiError.statusCode + "_" + apiError.errorCode;
        }
        return error.getClass().getSimpleName();
    }

    private boolean usesLoopbackHost(String value) {
        Uri uri = Uri.parse(value);
        String host = uri.getHost();
        return "localhost".equalsIgnoreCase(host)
                || "127.0.0.1".equals(host)
                || "::1".equals(host);
    }

    private String loopbackConnectionHelp(String base) {
        Uri uri = Uri.parse(base);
        int port = uri.getPort();
        if (port < 0) port = "https".equalsIgnoreCase(uri.getScheme()) ? 443 : 80;
        return "On the phone, localhost points to the phone, not this PC. With "
                + "USB, authorize USB debugging and run `adb reverse tcp:" + port
                + " tcp:" + port + "` on the PC. Without USB, put the phone and PC "
                + "on the same trusted Wi-Fi, bind the backend to the PC's LAN "
                + "interface, enter its private IP and port, and enable the "
                + "debug-only private-LAN HTTP option. For a different network or "
                + "phone, use a reachable HTTPS backend and pair that phone too.";
    }

    private void setStatus(String message) {
        if (statusView != null) statusView.setText(message == null ? "Request failed." : message);
    }

    private JSONObject json() {
        return new JSONObject();
    }

    private boolean hasScope(JSONArray scopes, String expected) {
        if (scopes == null) return false;
        for (int index = 0; index < scopes.length(); index++) {
            if (expected.equals(scopes.optString(index))) return true;
        }
        return false;
    }

    private TextView addText(ViewGroup parent, String text) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextSize(15);
        view.setPadding(0, dp(8), 0, dp(8));
        parent.addView(view, matchWrap());
        return view;
    }

    private Button button(String text) {
        Button button = new Button(this);
        button.setText(text);
        return button;
    }

    private LinearLayout.LayoutParams matchWrap() {
        return new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
        );
    }

    private int dp(int value) {
        return (int) (value * getResources().getDisplayMetrics().density + 0.5f);
    }
}
