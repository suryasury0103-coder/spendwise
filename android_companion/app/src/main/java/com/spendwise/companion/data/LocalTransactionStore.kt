package com.spendwise.companion.data

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import com.spendwise.companion.model.ParsedTransaction

class LocalTransactionStore(context: Context) :
    SQLiteOpenHelper(context, "spendwise_companion.db", null, 1) {

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE local_transactions (
                uuid TEXT PRIMARY KEY,
                app_name TEXT NOT NULL,
                amount REAL NOT NULL,
                merchant TEXT NOT NULL,
                reference_id TEXT,
                transaction_date TEXT NOT NULL,
                transaction_type TEXT NOT NULL,
                category TEXT NOT NULL,
                sync_status TEXT NOT NULL DEFAULT 'pending'
            )
            """.trimIndent()
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {}

    fun saveConfirmed(tx: ParsedTransaction, syncStatus: String = "pending") {
        val cv = ContentValues().apply {
            put("uuid", tx.uuid)
            put("app_name", tx.appName)
            put("amount", tx.amount)
            put("merchant", tx.merchant)
            put("reference_id", tx.referenceId)
            put("transaction_date", tx.transactionDate)
            put("transaction_type", tx.transactionType)
            put("category", tx.suggestedCategory)
            put("sync_status", syncStatus)
        }
        writableDatabase.insertWithOnConflict("local_transactions", null, cv, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun getRecentTransactions(limit: Int = 50): List<ParsedTransaction> {
        val list = mutableListOf<ParsedTransaction>()
        val cursor = readableDatabase.rawQuery(
            "SELECT * FROM local_transactions ORDER BY transaction_date DESC LIMIT ?",
            arrayOf(limit.toString())
        )
        cursor.use {
            while (it.moveToNext()) {
                list.add(
                    ParsedTransaction(
                        uuid = it.getString(it.getColumnIndexOrThrow("uuid")),
                        appName = it.getString(it.getColumnIndexOrThrow("app_name")),
                        amount = it.getDouble(it.getColumnIndexOrThrow("amount")),
                        merchant = it.getString(it.getColumnIndexOrThrow("merchant")),
                        referenceId = it.getString(it.getColumnIndexOrThrow("reference_id")) ?: "",
                        transactionDate = it.getString(it.getColumnIndexOrThrow("transaction_date")),
                        transactionType = it.getString(it.getColumnIndexOrThrow("transaction_type")),
                        suggestedCategory = it.getString(it.getColumnIndexOrThrow("category"))
                    )
                )
            }
        }
        return list
    }

    fun getPendingSyncTransactions(): List<ParsedTransaction> {
        val list = mutableListOf<ParsedTransaction>()
        val cursor = readableDatabase.rawQuery(
            "SELECT * FROM local_transactions WHERE sync_status = 'pending'",
            null
        )
        cursor.use {
            while (it.moveToNext()) {
                list.add(
                    ParsedTransaction(
                        uuid = it.getString(it.getColumnIndexOrThrow("uuid")),
                        appName = it.getString(it.getColumnIndexOrThrow("app_name")),
                        amount = it.getDouble(it.getColumnIndexOrThrow("amount")),
                        merchant = it.getString(it.getColumnIndexOrThrow("merchant")),
                        referenceId = it.getString(it.getColumnIndexOrThrow("reference_id")) ?: "",
                        transactionDate = it.getString(it.getColumnIndexOrThrow("transaction_date")),
                        transactionType = it.getString(it.getColumnIndexOrThrow("transaction_type")),
                        suggestedCategory = it.getString(it.getColumnIndexOrThrow("category"))
                    )
                )
            }
        }
        return list
    }

    fun markSynced(uuids: List<String>) {
        if (uuids.isEmpty()) return
        writableDatabase.beginTransaction()
        try {
            val cv = ContentValues().apply { put("sync_status", "synced") }
            for (id in uuids) {
                writableDatabase.update("local_transactions", cv, "uuid = ?", arrayOf(id))
            }
            writableDatabase.setTransactionSuccessful()
        } finally {
            writableDatabase.endTransaction()
        }
    }
}
