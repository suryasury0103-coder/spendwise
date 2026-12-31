package com.spendwise.companion.parser

import com.spendwise.companion.model.ParsedTransaction
import kotlin.math.abs

object DuplicateDetector {
    fun isDuplicate(candidate: ParsedTransaction, recent: List<ParsedTransaction>): Boolean {
        return recent.any { existing ->
            val refMatch = candidate.referenceId.isNotBlank() &&
                existing.referenceId.equals(candidate.referenceId, ignoreCase = true)

            val amtMatch = abs(existing.amount - candidate.amount) < 0.01
            val dateMatch = existing.transactionDate == candidate.transactionDate
            val merchMatch = existing.merchant.equals(candidate.merchant, ignoreCase = true)

            refMatch || (amtMatch && dateMatch && merchMatch)
        }
    }
}
