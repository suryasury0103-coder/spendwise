package com.spendwise.app.nativebridge

import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import com.spendwise.companion.parser.NotificationParser

/**
 * Single unified NotificationListenerService for the Expo + Kotlin Android build.
 * Reuses NotificationParser locally, ignores OTP/failed/promo/balance alerts,
 * discards raw notification text, and emits only structured fields to React Native.
 */
class SpendWiseNotificationListenerService : NotificationListenerService() {

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        sbn ?: return
        val prefs = getSharedPreferences("spendwise_native_prefs", 0)
        if (prefs.getBoolean("monitoring_paused", false)) return

        val extras = sbn.notification.extras
        val title = extras.getCharSequence("android.title")?.toString()
        val text = extras.getCharSequence("android.text")?.toString()

        val parsed = NotificationParser.parse(
            packageName = sbn.packageName,
            title = title,
            text = text,
            allowIncomeTracking = prefs.getBoolean("income_tracking", false)
        ) ?: return

        SpendWiseNativeModule.emitParsedTransaction(
            uuid = parsed.uuid,
            appName = parsed.appName,
            merchant = parsed.merchant,
            amount = parsed.amount,
            referenceId = parsed.referenceId,
            transactionDate = parsed.transactionDate,
            transactionType = parsed.transactionType,
            suggestedCategory = parsed.suggestedCategory
        )
    }
}
