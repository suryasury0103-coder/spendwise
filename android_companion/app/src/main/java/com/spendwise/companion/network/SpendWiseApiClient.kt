package com.spendwise.companion.network

import com.spendwise.companion.model.ParsedTransaction
import com.spendwise.companion.security.TokenManager
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class SpendWiseApiClient(private val tokenManager: TokenManager) {
    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .build()

    private val jsonType = "application/json; charset=utf-8".toMediaType()

    fun login(identifier: String, password: String): Boolean {
        val body = JSONObject().apply {
            put("username", identifier)
            put("password", password)
            put("device_name", "SpendWise Android")
        }
        val req = Request.Builder()
            .url("${tokenManager.getBaseUrl()}/api/auth/login")
            .post(body.toString().toRequestBody(jsonType))
            .build()

        client.newCall(req).execute().use { res ->
            if (!res.isSuccessful) return false
            val json = JSONObject(res.body?.string() ?: "{}")
            val token = json.optString("token", "")
            if (token.isNotBlank()) {
                tokenManager.saveToken(token)
                return true
            }
            return false
        }
    }

    fun confirmTransaction(tx: ParsedTransaction): Boolean {
        val token = tokenManager.getToken() ?: return false
        val body = JSONObject().apply {
            put("uuid", tx.uuid)
            put("app_name", tx.appName)
            put("merchant", tx.merchant)
            put("amount", tx.amount)
            put("category", tx.suggestedCategory)
            put("transaction_date", tx.transactionDate)
            put("transaction_type", tx.transactionType)
            put("reference_id", tx.referenceId)
        }
        val req = Request.Builder()
            .url("${tokenManager.getBaseUrl()}/api/mobile/transactions/confirm")
            .addHeader("Authorization", "Bearer $token")
            .post(body.toString().toRequestBody(jsonType))
            .build()

        return client.newCall(req).execute().use { it.isSuccessful }
    }

    fun syncPending(pending: List<ParsedTransaction>): String? {
        val token = tokenManager.getToken() ?: return null
        val arr = JSONArray()
        for (tx in pending) {
            arr.put(JSONObject().apply {
                put("uuid", tx.uuid)
                put("description", "${tx.merchant} (${tx.appName})")
                put("merchant", tx.merchant)
                put("amount", tx.amount)
                put("category", tx.suggestedCategory)
                put("transaction_type", tx.transactionType)
                put("payment_method", "UPI")
                put("transaction_date", tx.transactionDate)
                put("source", "Notification")
                put("reference_id", tx.referenceId)
            })
        }
        val body = JSONObject().apply {
            put("device_id", "android-companion")
            put("transactions", arr)
            put("last_sync_at", tokenManager.getLastSyncAt() ?: JSONObject.NULL)
        }
        val req = Request.Builder()
            .url("${tokenManager.getBaseUrl()}/api/sync")
            .addHeader("Authorization", "Bearer $token")
            .post(body.toString().toRequestBody(jsonType))
            .build()

        client.newCall(req).execute().use { res ->
            if (!res.isSuccessful) return null
            val json = JSONObject(res.body?.string() ?: "{}")
            return if (json.optBoolean("synced", false)) json.optString("server_time", "") else null
        }
    }
}
