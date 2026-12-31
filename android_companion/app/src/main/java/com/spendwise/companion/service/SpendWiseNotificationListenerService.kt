package com.spendwise.companion.service

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Intent
import android.os.Build
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import androidx.core.app.NotificationCompat
import com.spendwise.companion.data.LocalTransactionStore
import com.spendwise.companion.parser.DuplicateDetector
import com.spendwise.companion.parser.NotificationParser
import com.spendwise.companion.security.TokenManager
import com.spendwise.companion.ui.ReviewActivity

class SpendWiseNotificationListenerService : NotificationListenerService() {

    companion object {
        const val CHANNEL_ID = "spendwise_review_channel"
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        sbn ?: return
        val tokenManager = TokenManager(applicationContext)
        if (tokenManager.isMonitoringPaused()) return

        val extras = sbn.notification.extras
        val title = extras.getCharSequence("android.title")?.toString()
        val text = extras.getCharSequence("android.text")?.toString()

        // Parse locally; raw notification text is never persisted
        val parsed = NotificationParser.parse(
            packageName = sbn.packageName,
            title = title,
            text = text,
            allowIncomeTracking = tokenManager.isIncomeTrackingEnabled()
        ) ?: return

        val store = LocalTransactionStore(applicationContext)
        val isDup = DuplicateDetector.isDuplicate(parsed, store.getRecentTransactions())
        val candidate = parsed.copy(isDuplicate = isDup)

        tokenManager.saveLastDetected("${candidate.merchant} • ₹${candidate.amount} (${candidate.appName})")
        showConfirmationNotification(candidate)
    }

    private fun showConfirmationNotification(tx: com.spendwise.companion.model.ParsedTransaction) {
        val manager = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "SpendWise Payment Review",
                NotificationManager.IMPORTANCE_HIGH
            )
            manager.createNotificationChannel(channel)
        }

        val intent = Intent(this, ReviewActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra("uuid", tx.uuid)
            putExtra("appName", tx.appName)
            putExtra("merchant", tx.merchant)
            putExtra("amount", tx.amount)
            putExtra("referenceId", tx.referenceId)
            putExtra("transactionDate", tx.transactionDate)
            putExtra("transactionType", tx.transactionType)
            putExtra("suggestedCategory", tx.suggestedCategory)
            putExtra("isDuplicate", tx.isDuplicate)
        }

        val pendingIntent = PendingIntent.getActivity(
            this, tx.uuid.hashCode(), intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val dupNote = if (tx.isDuplicate) " [Possible Duplicate]" else ""
        val notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("Review ${tx.appName} Payment$dupNote")
            .setContentText("₹${tx.amount} to ${tx.merchant} • Suggested: ${tx.suggestedCategory}")
            .setAutoCancel(true)
            .setContentIntent(pendingIntent)
            .build()

        manager.notify(tx.uuid.hashCode(), notification)
    }
}
