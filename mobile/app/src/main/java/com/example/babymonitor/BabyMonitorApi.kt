package com.example.babymonitor

import retrofit2.Response
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

interface BabyMonitorApi {

    // 1. Telemetry
    @GET("/readings/latest")
    suspend fun getLatestReading(
        @Header("X-API-Key") apiKey: String
    ): Response<SensorReading>

    @GET("/readings/history")
    suspend fun getReadingsHistory(
        @Header("X-API-Key") apiKey: String,
        @Query("limit") limit: Int = 50
    ): Response<List<SensorReading>>

    // 2. Device Condition & Health
    @GET("/device/status")
    suspend fun getDeviceStatus(
        @Header("X-API-Key") apiKey: String
    ): Response<DeviceStatus>

    // 3. Notifications / Pending Alerts
    @GET("/notifications/pending")
    suspend fun getPendingNotifications(
        @Header("X-API-Key") apiKey: String
    ): Response<List<BabyEvent>>

    // 4. Chronological Events History
    @GET("/events")
    suspend fun getAllEvents(
        @Header("X-API-Key") apiKey: String,
        @Query("limit") limit: Int = 100
    ): Response<List<BabyEvent>>

    // 5. Acknowledge Action
    @POST("/events/{id}/ack")
    suspend fun acknowledgeEvent(
        @Header("X-API-Key") apiKey: String,
        @Path("id") eventId: Int
    ): Response<BabyEvent>

    // 6. Settings
    @GET("/settings")
    suspend fun getSettings(
        @Header("X-API-Key") apiKey: String
    ): Response<AlertSettings>
}