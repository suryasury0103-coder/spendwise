package com.spendwise.companion.sync

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.spendwise.companion.data.LocalTransactionStore
import com.spendwise.companion.network.SpendWiseApiClient
import com.spendwise.companion.security.TokenManager

class SyncWorker(appContext: Context, params: WorkerParameters) : CoroutineWorker(appContext, params) {
    override suspend fun doWork(): Result {
        val tokenManager = TokenManager(applicationContext)
        if (tokenManager.getToken() == null) return Result.success()

        val store = LocalTransactionStore(applicationContext)
        val pending = store.getPendingSyncTransactions()
        if (pending.isEmpty()) return Result.success()

        val api = SpendWiseApiClient(tokenManager)
        val serverTime = api.syncPending(pending)
        return if (serverTime != null) {
            store.markSynced(pending.map { it.uuid })
            if (serverTime.isNotBlank()) tokenManager.setLastSyncAt(serverTime)
            Result.success()
        } else {
            Result.retry()
        }
    }
}
