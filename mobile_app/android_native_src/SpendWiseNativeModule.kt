package com.spendwise.app.nativebridge

import android.content.ComponentName
import android.content.Intent
import android.provider.Settings
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import com.facebook.react.bridge.Arguments
import com.facebook.react.bridge.Promise
import com.facebook.react.bridge.ReactApplicationContext
import com.facebook.react.bridge.ReactContextBaseJavaModule
import com.facebook.react.bridge.ReactMethod
import com.facebook.react.modules.core.DeviceEventManagerModule

class SpendWiseNativeModule(private val reactCtx: ReactApplicationContext) :
    ReactContextBaseJavaModule(reactCtx) {

    override fun getName(): String = "SpendWiseNative"

    @ReactMethod
    fun isNotificationAccessGranted(promise: Promise) {
        val enabled = Settings.Secure.getString(
            reactCtx.contentResolver,
            "enabled_notification_listeners"
        ) ?: ""
        val cn = ComponentName(reactCtx, SpendWiseNotificationListenerService::class.java)
        promise.resolve(enabled.contains(cn.flattenToString()))
    }

    @ReactMethod
    fun openNotificationAccessSettings() {
        val intent = Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        reactCtx.startActivity(intent)
    }

    @ReactMethod
    fun setMonitoringPaused(paused: Boolean) {
        val prefs = reactCtx.getSharedPreferences("spendwise_native_prefs", 0)
        prefs.edit().putBoolean("monitoring_paused", paused).apply()
    }

    @ReactMethod
    fun isMonitoringPaused(promise: Promise) {
        val prefs = reactCtx.getSharedPreferences("spendwise_native_prefs", 0)
        promise.resolve(prefs.getBoolean("monitoring_paused", false))
    }

    @ReactMethod
    fun setIncomeTrackingEnabled(enabled: Boolean) {
        val prefs = reactCtx.getSharedPreferences("spendwise_native_prefs", 0)
        prefs.edit().putBoolean("income_tracking", enabled).apply()
    }

    @ReactMethod
    fun authenticateBiometric(promise: Promise) {
        val activity = currentActivity as? FragmentActivity
        if (activity == null) {
            promise.resolve(false)
            return
        }
        val bm = BiometricManager.from(reactCtx)
        if (bm.canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG) != BiometricManager.BIOMETRIC_SUCCESS) {
            promise.resolve(false)
            return
        }
        activity.runOnUiThread {
            val prompt = BiometricPrompt(
                activity,
                ContextCompat.getMainExecutor(reactCtx),
                object : BiometricPrompt.AuthenticationCallback() {
                    override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                        promise.resolve(true)
                    }
                    override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                        promise.resolve(false)
                    }
                }
            )
            val info = BiometricPrompt.PromptInfo.Builder()
                .setTitle("Unlock SpendWise")
                .setNegativeButtonText("Cancel")
                .build()
            prompt.authenticate(info)
        }
    }

    companion object {
        @Volatile
        var activeReactContext: ReactApplicationContext? = null

        fun emitParsedTransaction(
            uuid: String,
            appName: String,
            merchant: String,
            amount: Double,
            referenceId: String,
            transactionDate: String,
            transactionType: String,
            suggestedCategory: String
        ) {
            val ctx = activeReactContext ?: return
            val map = Arguments.createMap().apply {
                putString("uuid", uuid)
                putString("app_name", appName)
                putString("merchant", merchant)
                putDouble("amount", amount)
                putString("reference_id", referenceId)
                putString("transaction_date", transactionDate)
                putString("transaction_type", transactionType)
                putString("suggested_category", suggestedCategory)
            }
            ctx.getJSModule(DeviceEventManagerModule.RCTDeviceEventEmitter::class.java)
                .emit("onUpiNotificationDetected", map)
        }
    }

    init {
        activeReactContext = reactCtx
    }
}
