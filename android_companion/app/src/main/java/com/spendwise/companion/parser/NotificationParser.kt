package com.spendwise.companion.parser

import com.spendwise.companion.model.ParsedTransaction
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID

/**
 * Pure local parser for eligible UPI payment notifications.
 * - Ignores OTPs, failed payments, promos, balance alerts, and incoming credits (unless opted in).
 * - Never extracts or retains UPI PIN, OTP, CVV, passwords, or raw notification text.
 */
object NotificationParser {

    val SUPPORTED_PACKAGES = mapOf(
        "com.google.android.apps.nbu.paisa.user" to "Google Pay",
        "com.phonepe.app" to "PhonePe",
        "net.one97.paytm" to "Paytm",
        "in.org.npci.upiapp" to "BHIM UPI",
        "com.amazon.mShop.android.shopping" to "Amazon Pay"
    )

    private val IGNORE_KEYWORDS = listOf(
        "otp", "one time password", "verification code", "pin", "cvv",
        "failed", "declined", "unsuccessful", "cancelled", "expired",
        "offer", "cashback", "win ", "reward", "scratch card", "promo",
        "balance", "available bal", "mini statement", "login", "authenticate"
    )

    private val INCOME_KEYWORDS = listOf("received", "credited", "sent you", "paid you")
    private val EXPENSE_KEYWORDS = listOf("paid", "debited", "sent", "payment of", "spent")

    private val AMOUNT_REGEX = Regex("""(?:₹|INR|Rs\.?)\s*([0-9,]+(?:\.[0-9]{1,2})?)""", RegexOption.IGNORE_CASE)
    private val MERCHANT_TO_REGEX = Regex("""(?:to|at)\s+([A-Za-z0-9 &._'-]{2,40})""", RegexOption.IGNORE_CASE)
    private val REF_REGEX = Regex("""(?:ref(?:erence)?(?:\s*no\.?)?|utr|txn\s*id)[:\s#-]*([A-Za-z0-9]{6,22})""", RegexOption.IGNORE_CASE)

    fun parse(
        packageName: String,
        title: String?,
        text: String?,
        allowIncomeTracking: Boolean = false,
        dateOverride: String? = null
    ): ParsedTransaction? {
        val appName = SUPPORTED_PACKAGES[packageName] ?: return null
        val combined = listOfNotNull(title, text).joinToString(" ").trim()
        if (combined.isEmpty()) return null

        val lower = combined.lowercase()
        if (IGNORE_KEYWORDS.any { lower.contains(it) }) {
            return null
        }

        val isIncome = INCOME_KEYWORDS.any { lower.contains(it) }
        val isExpense = EXPENSE_KEYWORDS.any { lower.contains(it) }

        if (isIncome && !isExpense) {
            if (!allowIncomeTracking) return null
        } else if (!isExpense) {
            // Unclear format: do not guess silently
            return null
        }

        val amountMatch = AMOUNT_REGEX.find(combined) ?: return null
        val amount = amountMatch.groupValues[1].replace(",", "").toDoubleOrNull() ?: return null
        if (amount <= 0.0) return null

        val merchant = MERCHANT_TO_REGEX.find(combined)?.groupValues?.get(1)?.trim()
            ?: title?.take(35)?.trim()
            ?: appName

        val refId = REF_REGEX.find(combined)?.groupValues?.get(1)?.trim() ?: ""
        val txType = if (isIncome && !isExpense) "income" else "expense"
        val today = dateOverride ?: SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())

        return ParsedTransaction(
            uuid = UUID.randomUUID().toString(),
            appName = appName,
            amount = amount,
            merchant = merchant,
            referenceId = refId,
            transactionDate = today,
            transactionType = txType,
            suggestedCategory = CategorySuggester.suggest(merchant, txType)
        )
    }
}
