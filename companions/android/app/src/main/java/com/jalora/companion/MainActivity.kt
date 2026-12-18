package com.jalora.companion

import android.app.Activity
import android.app.AlertDialog
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.Executors

class MainActivity : Activity() {
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var pairingLink: EditText
    private lateinit var status: TextView
    private lateinit var appList: TextView
    private val statusReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            status.text = intent.getStringExtra(DeviceCompanionService.EXTRA_STATUS)
                ?: return
        }
    }

    override fun onStart() {
        super.onStart()
        val filter = IntentFilter(DeviceCompanionService.ACTION_STATUS_UPDATE)
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(statusReceiver, filter, Context.RECEIVER_NOT_EXPORTED)
        } else {
            @Suppress("DEPRECATION")
            registerReceiver(statusReceiver, filter)
        }
        refreshState()
        restoreAuthorizedConnection()
        requestLocationPermissionIfAuthorized()
    }

    private fun requestLocationPermissionIfAuthorized() {
        val state = SecureStore.read(this) ?: return
        val scopes = state.optJSONArray("scopes") ?: return
        var locationAuthorized = false
        for (index in 0 until scopes.length()) {
            if (scopes.optString(index) == "location.report") {
                locationAuthorized = true
                break
            }
        }
        if (!locationAuthorized) return
        val permissions = mutableListOf<String>()
        if (checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION)
            != android.content.pm.PackageManager.PERMISSION_GRANTED
        ) {
            permissions.add(android.Manifest.permission.ACCESS_FINE_LOCATION)
        }
        if (Build.VERSION.SDK_INT >= 33
            && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
            != android.content.pm.PackageManager.PERMISSION_GRANTED
        ) {
            permissions.add(android.Manifest.permission.POST_NOTIFICATIONS)
        }
        if (permissions.isNotEmpty()) {
            requestPermissions(permissions.toTypedArray(), 1042)
        }
    }

    override fun onStop() {
        unregisterReceiver(statusReceiver)
        super.onStop()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        render()
        refreshState()
    }

    private fun render() {
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 24, 24, 24)
        }
        val scroll = ScrollView(this).apply { addView(content) }
        setContentView(scroll)

        content.addView(TextView(this).apply {
            text = "Jalora Phone Access"
            textSize = 22f
        })
        content.addView(TextView(this).apply {
            text = "Pair this phone with your Jalora account once. Jalora can open and operate installed apps covered by the permissions you grant. Android requires you to enable its Accessibility service once for screen access; you can revoke it in system settings."
            textSize = 15f
            setPadding(0, 10, 0, 16)
        })
        pairingLink = EditText(this).apply {
            hint = "Paste the Jalora Android pairing link"
            minLines = 2
        }
        content.addView(pairingLink, matchWidth())
        content.addView(button("Review pairing and approve") { reviewPairing() })
        status = TextView(this).apply { textSize = 15f }
        content.addView(status)

        content.addView(sectionTitle("Optional notification sharing"))
        appList = TextView(this).apply { textSize = 14f }
        content.addView(appList)
        content.addView(button("Choose apps whose notifications may be shared") {
            chooseApps()
        })

        content.addView(sectionTitle("Browser task continuity"))
        content.addView(TextView(this).apply {
            text = "When explicitly authorized, view recent browser task status and saved page evidence here. Website credentials and browser cookies are never transferred to the phone."
            textSize = 14f
        })
        content.addView(button("View shared browser task context") {
            showBrowserEvidence()
        })

        content.addView(sectionTitle("Operating-system permissions"))
        content.addView(TextView(this).apply {
            text = "Screen reading and control require Android's Accessibility service to be enabled once. Notification access is separate and sends notification text only when you grant messages.read permission and select an app above."
            textSize = 14f
        })
        content.addView(button("Open Accessibility settings") {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        })
        content.addView(button("Open notification-access settings") {
            val state = SecureStore.read(this)
            if (state == null || !hasScope(state, "messages.read")) {
                status.text = "Notification access requires Jalora's separate messages.read permission."
            } else {
                startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
            }
        })
        content.addView(button("Check permissions") { refreshState() })

        content.addView(sectionTitle("Connection"))
        content.addView(button("Connect / resume") { startCompanion() })
        content.addView(button("Test Jalora server connection") { testServerConnection() })
        content.addView(button("Pause command polling") {
            startService(Intent(this, DeviceCompanionService::class.java).setAction(DeviceCompanionService.ACTION_PAUSE))
            status.text = "Paused. Commands already delivered remain available for your review."
        })
        content.addView(button("Stop connection") {
            startService(Intent(this, DeviceCompanionService::class.java).setAction(DeviceCompanionService.ACTION_STOP))
            status.text = "Connection stopped."
        })
        content.addView(button("Disconnect this phone") { disconnect() })
    }

    private fun reviewPairing() {
        val link = try {
            CompanionApi.parsePairingLink(pairingLink.text.toString())
        } catch (error: IllegalArgumentException) {
            status.text = error.message
            return
        }
        status.text = "Checking the one-time pairing request…"
        worker.execute {
            try {
                val request = CompanionApi.request(
                    link.origin,
                    "/api/devices/pair-requests/${Uri.encode(link.requestId)}/target",
                    "POST",
                    body = JSONObject().put("pairing_code", link.pairingCode),
                )
                if (request.optString("platform") != "android") {
                    error("This pairing request is not for an Android device.")
                }
                if (request.optString("status") != "pending") {
                    error("This pairing request is ${request.optString("status")}.")
                }
                runOnUiThread {
                    val scopes = request.optJSONArray("scopes") ?: JSONArray()
                    val permissionText = (0 until scopes.length())
                        .joinToString("\n") { scopeLabel(scopes.optString(it)) }
                    AlertDialog.Builder(this)
                        .setTitle("Approve Android device pairing?")
                        .setMessage(
                            "Jalora account: ${request.optString("requested_by", "unknown")}\n" +
                                "Device: ${request.optString("name", "Android device")}\n" +
                                "Server: ${link.origin}\n\n" +
                                "Requested permissions:\n$permissionText\n\n" +
                                (localBackendHint(link.origin)?.plus("\n\n") ?: "") +
                                "This does not grant Android accessibility or notification access. " +
                                "Those require separate actions in Android Settings.",
                        )
                        .setNegativeButton("Cancel", null)
                        .setPositiveButton("Approve on this phone") { _, _ ->
                            approvePairing(link, request)
                        }
                        .show()
                }
            } catch (error: Exception) {
                runOnUiThread { status.text = "Pairing review failed: ${error.message}" }
            }
        }
    }

    private fun approvePairing(link: PairingLink, request: JSONObject) {
        status.text = "Approving the pairing on this phone…"
        worker.execute {
            try {
                val response = CompanionApi.request(
                    link.origin,
                    "/api/devices/pair-requests/${Uri.encode(link.requestId)}/approve",
                    "POST",
                    body = JSONObject()
                        .put("confirm", true)
                        .put("pairing_code", link.pairingCode),
                )
                val device = response.optJSONObject("device")
                    ?: error("Jalora did not return the paired device.")
                val state = JSONObject()
                    .put("api_origin", link.origin)
                    .put("device_id", device.optString("id"))
                    .put("device_name", device.optString("name", request.optString("name")))
                    .put("device_token", response.getString("device_token"))
                    .put("scopes", device.optJSONArray("scopes") ?: request.optJSONArray("scopes") ?: JSONArray())
                    .put("applications", JSONArray())
                    .put("sent_message_ids", JSONArray())
                SecureStore.write(this, state)
                runOnUiThread {
                    pairingLink.setText("")
                    status.text = "Paired. Starting the phone connection."
                    startCompanion()
                }
            } catch (error: Exception) {
                runOnUiThread { status.text = "Pairing approval failed: ${error.message}" }
            }
        }
    }

    private fun chooseApps() {
        val state = try {
            SecureStore.read(this) ?: error("Pair this Android device first.")
        } catch (error: Exception) {
            status.text = error.message
            return
        }
        val launcher = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val candidates = packageManager.queryIntentActivities(launcher, 0)
            .mapNotNull { resolve ->
                val packageName = resolve.activityInfo?.packageName ?: return@mapNotNull null
                val label = resolve.loadLabel(packageManager)?.toString() ?: packageName
                packageName to label
            }
            .distinctBy { it.first }
            .filter { it.first != packageName }
            .sortedBy { it.second.lowercase() }
        val current = state.optJSONArray("applications") ?: JSONArray()
        val selected = candidates.map { (packageName, _) ->
            (0 until current.length()).any {
                current.optJSONObject(it)?.optString("package_name") == packageName
            }
        }.toBooleanArray()
        AlertDialog.Builder(this)
            .setTitle("Choose notification-sharing apps")
            .setMessage(
                if (hasScope(state, "messages.read")) {
                    "Only notifications from apps selected here may be sent to Jalora because messages.read is enabled. App launching and screen control do not use this list."
                } else {
                    "Notification forwarding is disabled until messages.read is granted. This list does not limit app launching or screen control."
                },
            )
            .setMultiChoiceItems(
                candidates.map { it.second }.toTypedArray(),
                selected,
            ) { _, index, checked -> selected[index] = checked }
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Save notification apps") { _, _ ->
                val apps = JSONArray()
                candidates.forEachIndexed { index, (packageName, label) ->
                    if (selected[index]) {
                        apps.put(
                            JSONObject()
                                .put("id", CompanionApi.appId(packageName))
                                .put("name", label.take(120))
                                .put("package_name", packageName),
                        )
                    }
                }
                state.put("applications", apps)
                SecureStore.write(this, state)
                appList.text = selectedAppNames(apps)
                status.text = "Saved ${apps.length()} notification-sharing app(s)."
            }
            .show()
    }

    private fun startCompanion() {
        val state = try {
            SecureStore.read(this) ?: error("Pair this Android device first.")
        } catch (error: Exception) {
            status.text = error.message
            return
        }
        val hasNativePermission = listOf(
            "remote.browser.open_url",
            "android.apps.launch",
            "android.screen.read",
            "android.screen.control",
        ).any { hasScope(state, it) }
        val canReadNotifications = hasScope(state, "messages.read")
        val canReadBrowserEvidence = hasScope(state, "browser.evidence.read")
        if (!hasNativePermission && !canReadNotifications) {
            if (canReadBrowserEvidence) {
                status.text = "Paired. Browser task evidence is available on demand; no background phone access was granted."
                return
            }
            status.text = "This pairing has no Android app, browser, or notification permission. Select a permission in Jalora and pair again."
            return
        }
        CompanionRuntimeState.setConnectionEnabled(this, true)
        CompanionRuntimeState.setPollingPaused(this, false)
        status.text = "Connecting securely to ${serverHost(state)}."
        localBackendHint(state.optString("api_origin"))?.let { status.append("\n$it") }
        try {
            val intent = Intent(this, DeviceCompanionService::class.java)
                .setAction(DeviceCompanionService.ACTION_START)
            if (Build.VERSION.SDK_INT >= 26) startForegroundService(intent) else startService(intent)
        } catch (error: Exception) {
            status.text =
                "Android could not start the foreground companion service: " +
                    (error.message ?: error.javaClass.simpleName)
        }
    }

    private fun restoreAuthorizedConnection() {
        val paired = try {
            SecureStore.read(this) != null
        } catch (_: Exception) {
            false
        }
        if (
            CompanionConnectionPolicy.shouldRestoreConnection(
                paired = paired,
                connectionEnabled = CompanionRuntimeState.connectionEnabled(this),
                pollingPaused = CompanionRuntimeState.pollingPaused(this),
            )
        ) {
            startCompanion()
        }
    }

    private fun showBrowserEvidence() {
        val state = try {
            SecureStore.read(this) ?: error("Pair this Android device first.")
        } catch (error: Exception) {
            status.text = error.message
            return
        }
        if (!hasScope(state, "browser.evidence.read")) {
            status.text = "Browser task sharing is not enabled. Grant browser.evidence.read in Jalora Integrations and pair again."
            return
        }
        status.text = "Loading shared browser task context…"
        worker.execute {
            try {
                val response = CompanionApi.request(
                    state.getString("api_origin"),
                    "/api/devices/browser-evidence/target",
                    token = state.getString("device_token"),
                )
                val items = response.optJSONArray("items") ?: JSONArray()
                val details = (0 until items.length()).joinToString(
                    separator = "\n\n--------------------------------\n\n",
                ) { index ->
                    val item = items.optJSONObject(index) ?: JSONObject()
                    buildString {
                        append(item.optString("page_title", item.optString("kind", "Browser evidence")))
                        append("\nTask: ")
                        append(item.optString("task_status", "unknown"))
                        append(" — ")
                        append(item.optString("task_goal", "No associated task"))
                        append("\nCaptured: ")
                        append(item.optString("created_at"))
                        append("\nSource: ")
                        append(item.optString("source_url"))
                        append("\nEvidence: ")
                        append(item.optString("status"))
                        val text = item.optString("extracted_text")
                        if (text.isNotBlank()) {
                            append("\n\n")
                            append(text.take(5000))
                        }
                    }
                }.ifBlank { "No browser task evidence has been saved." }
                runOnUiThread {
                    status.text = "Loaded ${items.length()} shared browser evidence item(s)."
                    AlertDialog.Builder(this)
                        .setTitle("Shared browser task context")
                        .setMessage(details)
                        .setPositiveButton("Close", null)
                        .show()
                }
            } catch (error: Exception) {
                runOnUiThread {
                    status.text = "Could not load browser task evidence: ${error.message}"
                }
            }
        }
    }

    private fun testServerConnection() {
        val state = try {
            SecureStore.read(this) ?: error("Pair this Android device first.")
        } catch (error: Exception) {
            status.text = error.message
            return
        }
        val origin = state.optString("api_origin")
        status.text = "Testing the paired device connection to ${serverHost(state)}..."
        worker.execute {
            try {
                CompanionApi.request(
                    origin,
                    "/api/devices/heartbeat",
                    "POST",
                    token = state.getString("device_token"),
                    body = JSONObject(),
                )
                runOnUiThread {
                    status.text =
                        "Jalora server reachable; heartbeat authentication succeeded. " +
                            "Command polling was not tested. Use Connect / resume to start it."
                    status.append(
                        "\n${permissionSummary(state)}\n" +
                            "Accessibility service: ${accessibilityStatus()}",
                    )
                }
            } catch (error: CompanionHttpException) {
                val message = if (error.status == 401 || error.status == 403) {
                    "The server is reachable but rejected this pairing. Revoke and pair the device again."
                } else {
                    "Jalora returned HTTP ${error.status}: ${error.message}"
                }
                runOnUiThread { status.text = message }
            } catch (error: Exception) {
                val message = localBackendHint(origin)
                    ?: "Could not reach ${serverHost(state)}: ${error.message ?: error.javaClass.simpleName}"
                runOnUiThread { status.text = message }
            }
        }
    }

    private fun disconnect() {
        if (SecureStore.read(this) == null) {
            status.text = "This phone is not paired."
            return
        }
        AlertDialog.Builder(this)
            .setTitle("Disconnect this phone?")
            .setMessage("Stop the connection and remove its encrypted local credential? Revoke the device separately in Jalora to prevent future access.")
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Disconnect") { _, _ ->
                CompanionRuntimeState.setConnectionEnabled(this, false)
                startService(Intent(this, DeviceCompanionService::class.java).setAction(DeviceCompanionService.ACTION_STOP))
                SecureStore.clear(this)
                appList.text = ""
                status.text = "Local credential removed. Revoke the phone in Jalora as well."
            }
            .show()
    }

    private fun refreshState() {
        val state = try {
            SecureStore.read(this)
        } catch (error: Exception) {
            status.text = "Saved credential error: ${error.message}"
            return
        }
        if (state == null) {
            status.text = if (SecureStore.hasLegacyCredentials(this)) {
                "Previous companion credentials were found, but that app used an " +
                    "outdated device protocol. Create and approve a new Android " +
                    "pairing in Jalora, then revoke the old device."
            } else {
                "Not paired."
            }
            appList.text = "No notification-sharing apps selected."
            return
        }
        appList.text = selectedAppNames(state.optJSONArray("applications") ?: JSONArray())
        val notificationEnabled = isNotificationListenerEnabled()
        status.text = "Paired with ${state.optString("device_name")} at ${serverHost(state)}.\n" +
            "${CompanionRuntimeState.status(this)}\n" +
            "${permissionSummary(state)}\n" +
            "Accessibility service: ${accessibilityStatus()}\n" +
            "Notification access: ${if (notificationEnabled) "enabled" else "not enabled"}"
    }

    private fun permissionSummary(state: JSONObject): String =
        "App launch: ${scopeStatus(state, "android.apps.launch")}; " +
            "screen read: ${scopeStatus(state, "android.screen.read")}; " +
            "screen control: ${scopeStatus(state, "android.screen.control")}"

    private fun scopeStatus(state: JSONObject, scope: String): String =
        if (hasScope(state, scope)) "granted" else "missing"

    private fun accessibilityStatus(): String = when {
        !isAccessibilityEnabled() -> "not enabled"
        ScreenAccessibilityService.instance == null -> "enabled but not connected"
        else -> "connected"
    }

    private fun serverHost(state: JSONObject): String =
        serverHost(state.optString("api_origin"))

    private fun serverHost(origin: String): String =
        Uri.parse(origin).host ?: "configured server"

    private fun localBackendHint(origin: String): String? {
        if (Uri.parse(origin).host !in setOf("localhost", "127.0.0.1", "::1")) {
            return null
        }
        return "This phone's localhost is not your computer. For a local backend over USB, " +
            "connect the phone and run `adb reverse tcp:8000 tcp:8000` on the computer; " +
            "for remote access, pair with a reachable HTTPS server."
    }

    private fun isAccessibilityEnabled(): Boolean {
        val expected = ComponentName(this, ScreenAccessibilityService::class.java)
        val enabled = Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES)
            ?: return false
        return enabled.split(':').any {
            ComponentName.unflattenFromString(it) == expected
        }
    }

    private fun isNotificationListenerEnabled(): Boolean {
        val enabled = Settings.Secure.getString(contentResolver, "enabled_notification_listeners")
            ?: return false
        return enabled.split(':').any { it.startsWith(packageName) }
    }

    private fun hasScope(state: JSONObject, scope: String): Boolean {
        val scopes = state.optJSONArray("scopes") ?: return false
        return (0 until scopes.length()).any { scopes.optString(it) == scope }
    }

    private fun scopeLabel(scope: String): String = when (scope) {
        "remote.browser.open_url" -> "Open public links in this phone's browser"
        "android.apps.launch" -> "Open installed apps on this phone"
        "android.screen.read" -> "Read visible app content using Android Accessibility"
        "android.screen.control" -> "Click, scroll, and type in apps on this phone"
        "messages.read" -> "Read selected apps' notification content"
        "browser.evidence.read" -> "Read shared browser task evidence; no website login state"
        else -> scope
    }

    private fun selectedAppNames(apps: JSONArray): String =
        if (apps.length() == 0) "No apps selected for notification sharing."
        else (0 until apps.length()).joinToString("\n") { apps.optJSONObject(it)?.optString("name").orEmpty() }

    private fun button(label: String, action: () -> Unit) =
        Button(this).apply {
            text = label
            setOnClickListener { action() }
            layoutParams = matchWidth()
        }

    private fun sectionTitle(title: String) =
        TextView(this).apply {
            text = title
            textSize = 18f
            setPadding(0, 18, 0, 8)
        }

    private fun matchWidth() = LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT,
    )

    override fun onResume() {
        super.onResume()
        if (::status.isInitialized) refreshState()
    }

    override fun onDestroy() {
        worker.shutdownNow()
        super.onDestroy()
    }

    companion object {
    }
}
