package com.example.babymonitor

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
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
        setContent {
            MaterialTheme {
                BabyMonitorMainApp()
            }
        }
    }
}

@Composable
fun BabyMonitorMainApp() {
    var selectedTab by remember { mutableStateOf(0) }
    var serverIp by remember { mutableStateOf("10.0.2.2:8000") }
    var apiKey by remember { mutableStateOf("test_key") } // Set default or enter in app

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
                    onServerIpChange = { serverIp = it },
                    onApiKeyChange = { apiKey = it }
                )
            }
        }
    }
}

// Retrofit API Client Builder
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
    val coroutineScope = rememberCoroutineScope()

    var reading by remember { mutableStateOf<SensorReading?>(null) }
    var deviceStatus by remember { mutableStateOf<DeviceStatus?>(null) }
    var pendingAlerts by remember { mutableStateOf<List<BabyEvent>>(emptyList()) }
    var serverError by remember { mutableStateOf<String?>(null) }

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
                    pendingAlerts = alertsResp.body() ?: emptyList()
                }
            } catch (e: Exception) {
                serverError = "Server unreachable (${e.localizedMessage ?: "Connection error"})"
            }
            delay(3000)
        }
    }

    // Determine Stale & Condition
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
            serverError != null -> Pair("SERVER: $serverError", Color(0xFFFF3B30)) // Red
            deviceStatus?.deviceOk == false -> Pair("DEVICE FAULT DETECTED", Color(0xFFFF3B30)) // Red
            isStale -> Pair("DEVICE OFFLINE / STALE (>15s)", Color(0xFFFF9500)) // Orange
            else -> Pair("DEVICE ONLINE & HEALTHY", Color(0xFF34C759)) // Green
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

        // Active Alert Banner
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
                containerColor = if (activeCryAlert != null) Color(0xFFFFE5E5) else Color.White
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
                    text = if (activeCryAlert != null) "CRYING DETECTED" else "Normal (Calm)",
                    color = if (activeCryAlert != null) Color.Red else Color(0xFF34C759),
                    fontWeight = FontWeight.Bold
                )
            }
        }

        Spacer(modifier = Modifier.height(10.dp))

        // Sensor Cards
        val contentAlpha = if (isStale) 0.5f else 1.0f
        Text("Live Sensor Readings ${if (isStale) "(STALE)" else ""}", fontSize = 14.sp, color = Color.Gray)
        Spacer(modifier = Modifier.height(4.dp))

        SensorItemRow("Temperature", "${reading?.temperature ?: "--"} °C", contentAlpha)
        SensorItemRow("Humidity", "${reading?.humidity ?: "--"} %", contentAlpha)
        SensorItemRow("Light Level", "${reading?.light ?: "--"} Lux", contentAlpha)
        SensorItemRow("Movement", if (reading?.motion == true) "Active Movement" else "None", contentAlpha)

        Spacer(modifier = Modifier.height(6.dp))
        Text(
            text = "Last Successful Update: ${reading?.let { formatTimestamp(it.lastUpdate) } ?: "Never"}",
            fontSize = 12.sp,
            color = Color.DarkGray
        )

        Spacer(modifier = Modifier.height(14.dp))

        // Device Diagnostics Info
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

        // Accessible Disclaimer Notice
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
    var isLoading by remember { mutableStateOf(true) }

    LaunchedEffect(Unit) {
        try {
            val api = getApiClient(serverIp)
            val eventsResp = api.getAllEvents(apiKey)
            if (eventsResp.isSuccessful) events = eventsResp.body() ?: emptyList()

            val readingsResp = api.getReadingsHistory(apiKey, limit = 20)
            if (readingsResp.isSuccessful) historyReadings = readingsResp.body() ?: emptyList()
        } catch (_: Exception) {}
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

            if (events.isEmpty()) {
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

    LaunchedEffect(Unit) {
        try {
            val api = getApiClient(serverIp)
            val resp = api.getSettings(apiKey)
            if (resp.isSuccessful) settings = resp.body()
        } catch (_: Exception) {}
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

        Text("Backend Server IP & Port (e.g., 192.168.1.10:8000):", fontSize = 12.sp, color = Color.Gray)
        OutlinedTextField(
            value = serverIp,
            onValueChange = onServerIpChange,
            modifier = Modifier.fillMaxWidth(),
            singleLine = true
        )

        Spacer(modifier = Modifier.height(12.dp))

        Text("Security API Key (Sent as X-API-Key):", fontSize = 12.sp, color = Color.Gray)
        OutlinedTextField(
            value = apiKey,
            onValueChange = onApiKeyChange,
            modifier = Modifier.fillMaxWidth(),
            singleLine = true
        )

        Spacer(modifier = Modifier.height(24.dp))

        Text("Active Server Thresholds", fontSize = 18.sp, fontWeight = FontWeight.Bold)
        Spacer(modifier = Modifier.height(8.dp))

        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = Color.White),
            shape = RoundedCornerShape(10.dp)
        ) {
            Column(modifier = Modifier.padding(14.dp)) {
                Text("Max Temp Limit: ${settings?.tempMaxC ?: "--"} °C")
                Spacer(modifier = Modifier.height(6.dp))
                Text("Max Proximity: ${settings?.proximityMax ?: "--"}")
                Spacer(modifier = Modifier.height(6.dp))
                Text("Alert Debounce: ${settings?.debounceSeconds ?: "--"} seconds")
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