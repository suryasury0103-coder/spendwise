package com.spendwise.companion.security

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey

class TokenManager(context: Context) {
    private val masterKey = MasterKey.Builder(context)
        .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
        .build()

    private val prefs: SharedPreferences = EncryptedSharedPreferences.create(
        context,
        "spendwise_secure_prefs",
        masterKey,
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
    )

    fun saveToken(token: String) = prefs.edit().putString("jwt_token", token).apply()
    fun getToken(): String? = prefs.getString("jwt_token", null)
    fun clearToken() = prefs.edit().remove("jwt_token").apply()

    fun setBaseUrl(url: String) = prefs.edit().putString("api_base_url", url.trimEnd('/')).apply()
    fun getBaseUrl(): String = prefs.getString("api_base_url", "http://10.0.2.2:5000") ?: "http://10.0.2.2:5000"

    fun setMonitoringPaused(paused: Boolean) = prefs.edit().putBoolean("monitoring_paused", paused).apply()
    fun isMonitoringPaused(): Boolean = prefs.getBoolean("monitoring_paused", false)

    fun setIncomeTrackingEnabled(enabled: Boolean) = prefs.edit().putBoolean("income_tracking", enabled).apply()
    fun isIncomeTrackingEnabled(): Boolean = prefs.getBoolean("income_tracking", false)

    fun setBiometricEnabled(enabled: Boolean) = prefs.edit().putBoolean("biometric_lock", enabled).apply()
    fun isBiometricEnabled(): Boolean = prefs.getBoolean("biometric_lock", false)

    fun saveLastDetected(summary: String) = prefs.edit().putString("last_detected", summary).apply()
    fun getLastDetected(): String = prefs.getString("last_detected", "None yet") ?: "None yet"

    fun setLastSyncAt(iso: String) = prefs.edit().putString("last_sync_at", iso).apply()
    fun getLastSyncAt(): String? = prefs.getString("last_sync_at", null)
}
