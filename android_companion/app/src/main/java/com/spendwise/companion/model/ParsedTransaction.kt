package com.spendwise.companion.model

data class ParsedTransaction(
    val uuid: String,
    val appName: String,
    val amount: Double,
    val merchant: String,
    val referenceId: String,
    val transactionDate: String,
    val transactionType: String, // "expense" or "income"
    val suggestedCategory: String,
    val isDuplicate: Boolean = false
)
