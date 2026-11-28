package com.example.babymonitor

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.util.Log
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        createNotificationChannel()

        setContent {
            MaterialTheme {
                RequestNotificationPermission()
                BabyMonitorMainApp()
            }
        }
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Baby Cry Alerts",
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "Urgent heads-up notifications for detected baby cries and system faults"
                enableVibration(true)
            }
            val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            manager.createNotificationChannel(channel)
        }
    }

    companion object {
        const val CHANNEL_ID = "baby_monitor_alerts_channel"
    }
}

// Android 13+ Runtime Permission Request
@Composable
fun RequestNotificationPermission() {
    val context = LocalContext.current
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        val launcher = rememberLauncherForActivityResult(
            contract = ActivityResultContracts.RequestPermission(),
            onResult = { isGranted ->
                Log.d("BabyMonitor", "Notification permission granted: $isGranted")
            }
        )
        LaunchedEffect(Unit) {
            val permissionCheck = ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.POST_NOTIFICATIONS
            )
            if (permissionCheck != PackageManager.PERMISSION_GRANTED) {
                launcher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
    }
}

// Notification Helper
fun sendCryNotification(context: Context, title: String, message: String, notificationId: Int) {
    val intent = Intent(context, MainActivity::class.java).apply {
        flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK
    }
    val pendingIntent = PendingIntent.getActivity(
        context,
        0,
        intent,
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
    )

    val notification = NotificationCompat.Builder(context, MainActivity.CHANNEL_ID)
        .setSmallIcon(android.R.drawable.stat_notify_chat)
        .setContentTitle(title)
        .setContentText(message)
        .setPriority(NotificationCompat.PRIORITY_HIGH)
        .setDefaults(NotificationCompat.DEFAULT_ALL)
        .setAutoCancel(true)
        .setContentIntent(pendingIntent)
        .build()

    val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
    manager.notify(notificationId, notification)
}

@Composable
fun BabyMonitorMainApp() {
    val context = LocalContext.current
    val sharedPrefs = remember { context.getSharedPreferences("baby_monitor_prefs", Context.MODE_PRIVATE) }

    var selectedTab by remember { mutableStateOf(0) }
    var serverIp by remember { mutableStateOf(sharedPrefs.getString("server_ip", "10.0.2.2:8000") ?: "10.0.2.2:8000") }
    var apiKey by remember { mutableStateOf(sharedPrefs.getString("api_key", "test_key") ?: "test_key") }

    Scaffold(
        bottomBar = {
            NavigationBar {
                NavigationBarItem(
                    selected = selectedTab == 0,
                    onClick = { selectedTab = 0 },
                    label = { Text("Live") },
                    icon = { Text("📡") }
                )
                NavigationBarItem(
                    selected = selectedTab == 1,
                    onClick = { selectedTab = 1 },
                    label = { Text("History") },
                    icon = { Text("📜") }
                )
                NavigationBarItem(
                    selected = selectedTab == 2,
                    onClick = { selectedTab = 2 },
                    label = { Text("Settings") },
                    icon = { Text("⚙️") }
                )
            }
        }
    ) { innerPadding ->
        Box(modifier = Modifier.padding(innerPadding)) {
            when (selectedTab) {
                0 -> LiveDashboardScreen(serverIp, apiKey)
                1 -> HistoryScreen(serverIp, apiKey)
                2 -> SettingsScreen(
                    serverIp = serverIp,
                    apiKey = apiKey,
                    onServerIpChange = { newIp ->
                        serverIp = newIp
                        sharedPrefs.edit().putString("server_ip", newIp).apply()
                    },
                    onApiKeyChange = { newKey ->
                        apiKey = newKey
                        sharedPrefs.edit().putString("api_key", newKey).apply()
                    }
                )
            }
        }
    }
}

fun getApiClient(serverIp: String): BabyMonitorApi {
    val baseUrl = if (serverIp.startsWith("http://") || serverIp.startsWith("https://")) {
        if (serverIp.endsWith("/")) serverIp else "$serverIp/"
    } else {
        "http://$serverIp/"
    }
    return Retrofit.Builder()
        .baseUrl(baseUrl)
        .addConverterFactory(GsonConverterFactory.create())
        .build()
        .create(BabyMonitorApi::class.java)
}

fun formatTimestamp(epochSeconds: Long): String {
    val sdf = SimpleDateFormat("HH:mm:ss", Locale.getDefault())
    return sdf.format(Date(epochSeconds * 1000L))
}

@Composable
fun LiveDashboardScreen(serverIp: String, apiKey: String) {
    val context = LocalContext.current
    val coroutineScope = rememberCoroutineScope()

    var reading by remember { mutableStateOf<SensorReading?>(null) }
    var deviceStatus by remember { mutableStateOf<DeviceStatus?>(null) }
    var pendingAlerts by remember { mutableStateOf<List<BabyEvent>>(emptyList()) }
    var serverError by remember { mutableStateOf<String?>(null) }

    // Track the last notified event ID so we don't spam notifications on every poll
    var lastNotifiedEventId by remember { mutableStateOf<Int?>(null) }

    LaunchedEffect(serverIp, apiKey) {
        while (isActive) {
            try {
                val api = getApiClient(serverIp)

                // 1. Fetch Device Status
                val statusResp = api.getDeviceStatus(apiKey)
                if (statusResp.isSuccessful) {
                    deviceStatus = statusResp.body()
                }

                // 2. Fetch Latest Telemetry
                val readingResp = api.getLatestReading(apiKey)
                if (readingResp.isSuccessful) {
                    reading = readingResp.body()
                    serverError = null
                } else if (readingResp.code() == 404) {
                    serverError = "No sensor data recorded yet"
                } else if (readingResp.code() == 401) {
                    serverError = "Invalid API Key (401 Unauthorized)"
                }

                // 3. Fetch Pending Alerts
                val alertsResp = api.getPendingNotifications(apiKey)
                if (alertsResp.isSuccessful) {
                    val alerts = alertsResp.body() ?: emptyList()
                    pendingAlerts = alerts

                    // Trigger System Notification for any NEW pending crying event
                    val newestCry = alerts.firstOrNull { it.eventType == "CRY" }
                    if (newestCry != null && newestCry.id != lastNotifiedEventId) {
                        lastNotifiedEventId = newestCry.id
                        val phoneReceiveTimeMs = System.currentTimeMillis()
                        Log.i("LATENCY_TRIAL", "Phone received CRY event id ${newestCry.id} at unix ms: $phoneReceiveTimeMs (backend ts: ${newestCry.ts})")
                        sendCryNotification(
                            context = context,
                            title = "Baby crying detected",
                            message = newestCry.message.ifEmpty { "High confidence cry alert from audio classifier." },
                            notificationId = newestCry.id
                        )
                    }
                }
            } catch (e: Exception) {
                serverError = "Server unreachable (${e.localizedMessage ?: "Connection error"})"
            }
            delay(3000)
        }
    }

    val nowSec = System.currentTimeMillis() / 1000L
    val isStale = reading?.let { (nowSec - it.lastUpdate) > 15L } ?: true
    val activeCryAlert = pendingAlerts.firstOrNull { it.eventType == "CRY" }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(Color(0xFFF2F2F7))
            .padding(16.dp)
            .verticalScroll(rememberScrollState())
    ) {
        Text("Smart Baby Monitor", fontSize = 24.sp, fontWeight = FontWeight.Bold, color = Color(0xFF1C1C1E))
        Spacer(modifier = Modifier.height(10.dp))

        // Device Condition Badge
        val (conditionText, conditionColor) = when {
            serverError != null -> Pair("SERVER: $serverError", Color(0xFFFF3B30))
            deviceStatus?.deviceOk == false -> Pair("DEVICE FAULT DETECTED", Color(0xFFFF3B30))
            isStale -> Pair("DEVICE OFFLINE / STALE (>15s)", Color(0xFFFF9500))
            else -> Pair("DEVICE ONLINE & HEALTHY", Color(0xFF34C759))
        }

        Box(
            modifier = Modifier
                .fillMaxWidth()
                .background(conditionColor, shape = RoundedCornerShape(8.dp))
                .padding(vertical = 10.dp, horizontal = 12.dp),
            contentAlignment = Alignment.Center
        ) {
            Text(conditionText, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 13.sp)
        }

        Spacer(modifier = Modifier.height(12.dp))

        // In-App Alert Banner
        pendingAlerts.firstOrNull()?.let { alert ->
            Card(
                colors = CardDefaults.cardColors(containerColor = Color(0xFFFF3B30)),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(modifier = Modifier.padding(14.dp)) {
                    Text("⚠️ ${alert.eventType} ALERT", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 16.sp)
                    Text(alert.message, color = Color.White, fontSize = 14.sp)
                    Spacer(modifier = Modifier.height(8.dp))
                    Button(
                        onClick = {
                            coroutineScope.launch {
                                try {
                                    getApiClient(serverIp).acknowledgeEvent(apiKey, alert.id)
                                    pendingAlerts = pendingAlerts.filterNot { it.id == alert.id }
                                } catch (_: Exception) {}
                            }
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = Color.White)
                    ) {
                        Text("Acknowledge Alert", color = Color(0xFFFF3B30), fontWeight = FontWeight.Bold)
                    }
                }
            }
            Spacer(modifier = Modifier.height(12.dp))
        }

        // Cry Detection State Tile
        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(
                containerColor = if (activeCryAlert != null || reading?.cry == true) Color(0xFFFFE5E5) else Color.White
            ),
            shape = RoundedCornerShape(10.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(14.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text("Cry Detection State", fontWeight = FontWeight.Medium)
                Text(
                    text = if (activeCryAlert != null || reading?.cry == true) "CRYING DETECTED" else "Normal (Calm)",
                    color = if (activeCryAlert != null || reading?.cry == true) Color.Red else Color(0xFF34C759),
                    fontWeight = FontWeight.Bold
                )
            }
        }

        Spacer(modifier = Modifier.height(10.dp))

        val contentAlpha = if (isStale) 0.5f else 1.0f
        Text("Live Sensor Readings ${if (isStale) "(STALE)" else ""}", fontSize = 14.sp, color = Color.Gray)
        Spacer(modifier = Modifier.height(4.dp))

        SensorItemRow("Temperature", "${reading?.temperature ?: "--"} °C", contentAlpha)
        SensorItemRow("Humidity", "${reading?.humidity ?: "--"} %", contentAlpha)
        SensorItemRow("Light Level", "${reading?.light ?: "--"} Lux", contentAlpha)
        SensorItemRow("Proximity", "${reading?.proximity ?: "--"}", contentAlpha)
        SensorItemRow("Movement", if (reading?.motion == true) "Active Movement" else "None", contentAlpha)

        Spacer(modifier = Modifier.height(6.dp))
        Text(
            text = "Last Successful Update: ${reading?.let { formatTimestamp(it.lastUpdate) } ?: "Never"}",
            fontSize = 12.sp,
            color = Color.DarkGray
        )

        Spacer(modifier = Modifier.height(14.dp))

        deviceStatus?.let {
            Card(
                modifier = Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(containerColor = Color(0xFFE5E5EA)),
                shape = RoundedCornerShape(10.dp)
            ) {
                Column(modifier = Modifier.padding(12.dp)) {
                    Text("Device Diagnostics", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                    Text("Board Uptime: ${it.boardUptimeS ?: "--"}s | Reboots: ${it.rebootCount ?: 0}", fontSize = 12.sp)
                }
            }
        }

        Spacer(modifier = Modifier.height(20.dp))

        Text(
            text = "⚠️ Notice: Classroom prototype for demonstration only. Not a certified medical or life-safety monitoring device.",
            fontSize = 11.sp,
            color = Color.Gray,
            lineHeight = 14.sp
        )
    }
}

@Composable
fun SensorItemRow(name: String, value: String, alpha: Float) {
    Card(
        modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White.copy(alpha = alpha)),
        shape = RoundedCornerShape(8.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(12.dp),
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Text(name, color = Color.Gray)
            Text(value, fontWeight = FontWeight.Bold, color = Color.Black)
        }
    }
}

@Composable
fun HistoryScreen(serverIp: String, apiKey: String) {
    var events by remember { mutableStateOf<List<BabyEvent>>(emptyList()) }
    var historyReadings by remember { mutableStateOf<List<SensorReading>>(emptyList()) }
    var historyError by remember { mutableStateOf<String?>(null) }
    var isLoading by remember { mutableStateOf(true) }

    LaunchedEffect(Unit) {
        try {
            val api = getApiClient(serverIp)
            val eventsResp = api.getAllEvents(apiKey)
            if (eventsResp.isSuccessful) {
                events = eventsResp.body() ?: emptyList()
            } else {
                historyError = "Error loading events (HTTP ${eventsResp.code()})"
            }

            val readingsResp = api.getReadingsHistory(apiKey, limit = 20)
            if (readingsResp.isSuccessful) {
                historyReadings = readingsResp.body() ?: emptyList()
            }
        } catch (e: Exception) {
            historyError = "Failed to connect: ${e.localizedMessage ?: "Unknown network error"}"
        }
        isLoading = false
    }

    if (isLoading) {
        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            CircularProgressIndicator()
        }
    } else {
        LazyColumn(
            modifier = Modifier.fillMaxSize().background(Color(0xFFF2F2F7)).padding(16.dp)
        ) {
            item {
                Text("Chronological Events Log", fontSize = 18.sp, fontWeight = FontWeight.Bold)
                Spacer(modifier = Modifier.height(8.dp))
            }

            if (historyError != null) {
                item {
                    Card(
                        modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
                        colors = CardDefaults.cardColors(containerColor = Color(0xFFFFD2D2))
                    ) {
                        Text(
                            text = "⚠️ $historyError",
                            color = Color(0xFFD32F2F),
                            modifier = Modifier.padding(12.dp),
                            fontWeight = FontWeight.Medium
                        )
                    }
                }
            } else if (events.isEmpty()) {
                item { Text("No events recorded yet.", color = Color.Gray, fontSize = 14.sp) }
            } else {
                items(events) { ev ->
                    Card(
                        modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
                        colors = CardDefaults.cardColors(containerColor = Color.White)
                    ) {
                        Column(modifier = Modifier.padding(12.dp)) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween
                            ) {
                                Text("${ev.eventType} (${ev.severity ?: "INFO"})", fontWeight = FontWeight.Bold)
                                Text(formatTimestamp(ev.ts), fontSize = 12.sp, color = Color.Gray)
                            }
                            Text(ev.message, fontSize = 13.sp)
                            Text(
                                if (ev.acknowledged) "Status: Acknowledged" else "Status: Pending",
                                fontSize = 12.sp,
                                color = if (ev.acknowledged) Color.Gray else Color.Red
                            )
                        }
                    }
                }
            }

            item {
                Spacer(modifier = Modifier.height(20.dp))
                Text("Recent Telemetry History", fontSize = 18.sp, fontWeight = FontWeight.Bold)
                Spacer(modifier = Modifier.height(8.dp))
            }

            items(historyReadings) { r ->
                Card(
                    modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp),
                    colors = CardDefaults.cardColors(containerColor = Color(0xFFFAFAFA))
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(10.dp),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Text(formatTimestamp(r.lastUpdate), fontSize = 12.sp, color = Color.Gray)
                        Text("${r.temperature ?: "--"}°C | ${r.humidity ?: "--"}% | ${r.light ?: "--"}lx", fontSize = 12.sp)
                    }
                }
            }
        }
    }
}

@Composable
fun SettingsScreen(
    serverIp: String,
    apiKey: String,
    onServerIpChange: (String) -> Unit,
    onApiKeyChange: (String) -> Unit
) {
    var settings by remember { mutableStateOf<AlertSettings?>(null) }
    var settingsError by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        try {
            val api = getApiClient(serverIp)
            val resp = api.getSettings(apiKey)
            if (resp.isSuccessful) {
                settings = resp.body()
            } else {
                settingsError = "Could not fetch settings (HTTP ${resp.code()})"
            }
        } catch (e: Exception) {
            settingsError = "Error loading settings: ${e.localizedMessage}"
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(Color(0xFFF2F2F7))
            .padding(16.dp)
            .verticalScroll(rememberScrollState())
    ) {
        Text("App & Server Settings", fontSize = 22.sp, fontWeight = FontWeight.Bold)
        Spacer(modifier = Modifier.height(16.dp))

        Text("Backend Server IP & Port (Auto-Saved):", fontSize = 12.sp, color = Color.Gray)
        OutlinedTextField(
            value = serverIp,
            onValueChange = onServerIpChange,
            modifier = Modifier.fillMaxWidth(),
            singleLine = true
        )

        Spacer(modifier = Modifier.height(12.dp))

        Text("Security API Key (Auto-Saved):", fontSize = 12.sp, color = Color.Gray)
        OutlinedTextField(
            value = apiKey,
            onValueChange = onApiKeyChange,
            modifier = Modifier.fillMaxWidth(),
            singleLine = true
        )

        Spacer(modifier = Modifier.height(24.dp))

        Text("Active Server Thresholds (from board)", fontSize = 18.sp, fontWeight = FontWeight.Bold)
        Spacer(modifier = Modifier.height(8.dp))

        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = Color.White),
            shape = RoundedCornerShape(10.dp)
        ) {
            Column(modifier = Modifier.padding(14.dp)) {
                if (settingsError != null) {
                    Text(settingsError!!, color = Color.Red, fontSize = 13.sp)
                } else {
                    Text("Temperature Range: ${settings?.tempMinC ?: 20.0} °C – ${settings?.tempMaxC ?: 38.0} °C")
                    Spacer(modifier = Modifier.height(6.dp))
                    Text("Humidity Range: ${settings?.humidityMin ?: 30.0} % – ${settings?.humidityMax ?: 75.0} %")
                    Spacer(modifier = Modifier.height(6.dp))
                    Text("Max Proximity: ${settings?.proximityMax ?: "--"}")
                    Spacer(modifier = Modifier.height(6.dp))
                    Text("Alert Debounce: ${settings?.debounceSeconds ?: "--"} seconds")
                }
            }
        }

        Spacer(modifier = Modifier.height(30.dp))
        Text(
            text = "Classroom Prototype: Not for medical or life-safety monitoring.",
            fontSize = 11.sp,
            color = Color.Gray
        )
    }
}