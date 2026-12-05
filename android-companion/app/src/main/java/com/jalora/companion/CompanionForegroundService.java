package com.jalora.companion;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.util.Log;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.security.GeneralSecurityException;
import java.time.Instant;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class CompanionForegroundService extends Service {
    public static final String ACTION_START = "com.jalora.companion.ACTION_START";
    public static final String ACTION_STOP = "com.jalora.companion.ACTION_STOP";
    private static final String TAG = "JaloraCompanionService";
    private static final String CHANNEL_ID = "jalora_companion_background";
    private static final int NOTIFICATION_ID = 24131;
    private static final long LOCATION_MIN_INTERVAL_MS = 15 * 60 * 1000L;
    private static final float LOCATION_MIN_DISTANCE_METERS = 250f;
    private static final long MAX_LOCATION_AGE_MS = 24 * 60 * 60 * 1000L;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService locationExecutor = Executors.newSingleThreadExecutor();
    private final Runnable locationHealthCheckTask = this::checkLocationHealth;
    private final LocationListener locationListener = new LocationListener() {
        @Override
        public void onLocationChanged(Location location) {
            reportLocation(location);
        }

        @Override
        public void onStatusChanged(String provider, int status, Bundle extras) {
        }

        @Override
        public void onProviderEnabled(String provider) {
            if (LocationManager.NETWORK_PROVIDER.equals(provider)
                    && locationReportingEnabled && !locationUpdatesRegistered) {
                startLocationReporting();
            }
        }

        @Override
        public void onProviderDisabled(String provider) {
            if (!LocationManager.NETWORK_PROVIDER.equals(provider)
                    || locationManager == null || !locationUpdatesRegistered) {
                return;
            }
            try {
                locationManager.removeUpdates(locationListener);
            } catch (SecurityException error) {
                Log.w(TAG, "Location updates could not pause after provider shutdown.");
            } finally {
                locationUpdatesRegistered = false;
                scheduleLocationHealthCheck();
            }
        }
    };

    private SecureStore secureStore;
    private LocationManager locationManager;
    private boolean locationReportingEnabled;
    private boolean locationUpdatesRegistered;
    private boolean locationReportInFlight;
    private boolean foregroundStarted;
    private boolean locationForegroundTypeActive;
    private long lastReportedLocationTime;

    public static void start(Context context) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                && context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                        != PackageManager.PERMISSION_GRANTED) {
            Log.w(TAG, "Foreground companion not started: notification permission is missing.");
            return;
        }
        Intent intent = new Intent(context, CompanionForegroundService.class);
        intent.setAction(ACTION_START);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.startForegroundService(intent);
        } else {
            context.startService(intent);
        }
    }

    public static void stop(Context context) {
        Intent intent = new Intent(context, CompanionForegroundService.class);
        intent.setAction(ACTION_STOP);
        context.startService(intent);
    }

    @Override
    public void onCreate() {
        super.onCreate();
        secureStore = new SecureStore(getApplicationContext());
        createChannel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            stopLocationReporting();
            stopForeground(true);
            stopSelf();
            return START_NOT_STICKY;
        }
        boolean locationAllowed = secureStore.locationReportingEnabled()
                && hasApproximateLocationPermission();
        boolean locationForeground = startForeground(locationAllowed);
        if (locationAllowed && locationForeground
                && locationReportingEnabled && locationUpdatesRegistered) {
            return START_STICKY;
        }
        if (locationAllowed && locationForeground) {
            locationReportingEnabled = true;
            startLocationReporting();
        } else {
            stopLocationReporting();
        }
        return START_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onDestroy() {
        foregroundStarted = false;
        stopLocationReporting();
        handler.removeCallbacksAndMessages(null);
        locationExecutor.shutdownNow();
        super.onDestroy();
    }

    private void checkLocationHealth() {
        if (!locationReportingEnabled) return;
        if (!hasApproximateLocationPermission()) {
            stopLocationReporting();
            return;
        }
        if (!locationUpdatesRegistered) startLocationReporting();
        scheduleLocationHealthCheck();
    }

    private boolean hasApproximateLocationPermission() {
        return checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
    }

    private boolean startForeground(boolean locationAllowed) {
        Notification notification = buildNotification(locationAllowed);
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
                int serviceType = ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE;
                if (locationAllowed) {
                    serviceType |= ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION;
                }
                startForeground(NOTIFICATION_ID, notification, serviceType);
            } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(
                        NOTIFICATION_ID,
                        notification,
                        locationAllowed
                                ? ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION
                                : 0
                );
            } else {
                startForeground(NOTIFICATION_ID, notification);
            }
            foregroundStarted = true;
            locationForegroundTypeActive = locationAllowed
                    && Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q;
            return locationAllowed;
        } catch (SecurityException error) {
            if (!locationAllowed) throw error;
            Log.w(TAG, "Location foreground permission unavailable; keeping companion active.");
            startForeground(false);
            return false;
        }
    }

    private void startLocationReporting() {
        if (!hasApproximateLocationPermission()) {
            locationReportingEnabled = false;
            return;
        }
        locationManager = getSystemService(LocationManager.class);
        if (locationManager == null) {
            Log.w(TAG, "Location reporting unavailable: Android LocationManager is missing.");
            scheduleLocationHealthCheck();
            return;
        }
        try {
            if (!locationManager.isProviderEnabled(LocationManager.NETWORK_PROVIDER)) {
                Log.i(TAG, "Approximate location reporting is waiting for network location.");
                scheduleLocationHealthCheck();
                return;
            }
            locationManager.requestLocationUpdates(
                    LocationManager.NETWORK_PROVIDER,
                    LOCATION_MIN_INTERVAL_MS,
                    LOCATION_MIN_DISTANCE_METERS,
                    locationListener,
                    Looper.getMainLooper()
            );
            locationUpdatesRegistered = true;
            scheduleLocationHealthCheck();
            Location lastKnown = locationManager.getLastKnownLocation(
                    LocationManager.NETWORK_PROVIDER
            );
            if (lastKnown != null) reportLocation(lastKnown);
        } catch (SecurityException | IllegalArgumentException error) {
            Log.w(TAG, "Approximate location updates could not start: "
                    + error.getClass().getSimpleName());
            scheduleLocationHealthCheck();
        }
    }

    private void scheduleLocationHealthCheck() {
        handler.removeCallbacks(locationHealthCheckTask);
        handler.postDelayed(locationHealthCheckTask, LOCATION_MIN_INTERVAL_MS);
    }

    private void stopLocationReporting() {
        locationReportingEnabled = false;
        handler.removeCallbacks(locationHealthCheckTask);
        if (locationForegroundTypeActive && foregroundStarted) {
            locationForegroundTypeActive = false;
            startForeground(false);
        }
        if (locationManager == null || !locationUpdatesRegistered) return;
        try {
            locationManager.removeUpdates(locationListener);
        } catch (SecurityException error) {
            Log.w(TAG, "Location updates could not be removed after permission changed.");
        } finally {
            locationUpdatesRegistered = false;
        }
    }

    private void reportLocation(Location location) {
        if (!locationReportingEnabled || !hasApproximateLocationPermission()) {
            stopLocationReporting();
            return;
        }
        long capturedAt = location.getTime();
        long age = System.currentTimeMillis() - capturedAt;
        if (capturedAt <= 0 || age > MAX_LOCATION_AGE_MS || age < -5 * 60 * 1000L
                || capturedAt <= lastReportedLocationTime || locationReportInFlight) {
            return;
        }
        if (location.hasAccuracy() && location.getAccuracy() > 100_000f) return;
        locationReportInFlight = true;
        locationExecutor.execute(() -> {
            try {
                String token = secureStore.getToken();
                String baseUrl = secureStore.getBaseUrl();
                if (token.isEmpty() || baseUrl.isEmpty()) {
                    throw new IOException("Paired device credentials are unavailable.");
                }
                JSONObject payload = new JSONObject()
                        .put("latitude", location.getLatitude())
                        .put("longitude", location.getLongitude())
                        .put("captured_at", Instant.ofEpochMilli(capturedAt).toString());
                if (location.hasAccuracy()) {
                    payload.put("accuracy_m", location.getAccuracy());
                }
                DeviceApi.post(
                        baseUrl,
                        "/api/devices/location/report",
                        token,
                        payload
                );
                handler.post(() -> {
                    lastReportedLocationTime = Math.max(lastReportedLocationTime, capturedAt);
                    locationReportInFlight = false;
                });
            } catch (DeviceApi.ApiException error) {
                handler.post(() -> {
                    locationReportInFlight = false;
                    if ("STALE_DEVICE_LOCATION".equals(error.errorCode)) {
                        lastReportedLocationTime = Math.max(
                                lastReportedLocationTime, capturedAt
                        );
                    }
                    if (error.statusCode == 401 || error.statusCode == 403) {
                        stopLocationReporting();
                        try {
                            secureStore.saveLocationReportingEnabled(false);
                        } catch (IOException saveError) {
                            Log.e(TAG, "Could not disable rejected location reporting scope.",
                                    saveError);
                        }
                    }
                    Log.w(TAG, "Location report rejected status=" + error.statusCode
                            + " code=" + error.errorCode);
                });
            } catch (IOException | GeneralSecurityException | JSONException error) {
                handler.post(() -> {
                    locationReportInFlight = false;
                    Log.w(TAG, "Location report failed: "
                            + error.getClass().getSimpleName());
                });
            }
        });
    }

    private void createChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID,
                "Jalora background companion",
                NotificationManager.IMPORTANCE_LOW
        );
        channel.setDescription("Shows when Jalora is authorized to keep device control available.");
        channel.setShowBadge(false);
        NotificationManager manager = getSystemService(NotificationManager.class);
        if (manager != null) manager.createNotificationChannel(channel);
    }

    private Notification buildNotification(boolean locationReporting) {
        Intent open = new Intent(this, MainActivity.class);
        PendingIntent pending = PendingIntent.getActivity(
                this,
                0,
                open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );
        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            builder = new Notification.Builder(this, CHANNEL_ID);
        } else {
            builder = new Notification.Builder(this);
        }
        return builder
                .setSmallIcon(android.R.drawable.ic_popup_sync)
                .setContentTitle("Jalora device companion active")
                .setContentText(locationReporting
                        ? "Approximate last-known location reporting is active."
                        : "Authorized Jalora tasks can keep polling this device.")
                .setContentIntent(pending)
                .setOngoing(true)
                .setCategory(Notification.CATEGORY_SERVICE)
                .build();
    }
}
