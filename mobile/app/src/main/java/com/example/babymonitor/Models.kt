package com.example.babymonitor

import com.google.gson.annotations.SerializedName

data class SensorReading(
    @SerializedName("temperature") val temperature: Float?,
    @SerializedName("humidity") val humidity: Float?,
    @SerializedName("light") val light: Float?,
    @SerializedName("motion") val motion: Boolean?,
    @SerializedName("last_update") val lastUpdate: Long
)

data class BabyEvent(
    @SerializedName("id") val id: Int,
    @SerializedName("device_id") val deviceId: String?,
    @SerializedName("ts") val ts: Long,
    @SerializedName("event_type") val eventType: String, // "CRY", "TEMP_HIGH", "DEVICE_FAULT"
    @SerializedName("severity") val severity: String?,
    @SerializedName("message") val message: String,
    @SerializedName("acknowledged") val acknowledged: Boolean,
    @SerializedName("ack_ts") val ackTs: Long?
)

data class DeviceStatus(
    @SerializedName("online") val online: Boolean,
    @SerializedName("device_ok") val deviceOk: Boolean,
    @SerializedName("last_update") val lastUpdate: Long,
    @SerializedName("board_uptime_s") val boardUptimeS: Long?,
    @SerializedName("reboot_count") val rebootCount: Int?
)

data class AlertSettings(
    @SerializedName("temp_max_c") val tempMaxC: Float?,
    @SerializedName("proximity_max") val proximityMax: Float?,
    @SerializedName("debounce_seconds") val debounceSeconds: Int?
)