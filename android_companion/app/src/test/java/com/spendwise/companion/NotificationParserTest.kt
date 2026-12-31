package com.spendwise.companion

import com.spendwise.companion.parser.NotificationParser
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class NotificationParserTest {

    @Test
    fun parsesValidGooglePayPayment() {
        val tx = NotificationParser.parse(
            packageName = "com.google.android.apps.nbu.paisa.user",
            title = "Google Pay",
            text = "Paid ₹450.00 to Swiggy Ref: UTR12345678",
            dateOverride = "2026-12-27"
        )
        assertNotNull(tx)
        assertEquals(450.0, tx!!.amount, 0.01)
        assertEquals("Food", tx.suggestedCategory)
        assertEquals("UTR12345678", tx.referenceId)
        assertEquals("expense", tx.transactionType)
    }

    @Test
    fun ignoresOtpAndFailedPayments() {
        assertNull(
            NotificationParser.parse(
                "com.phonepe.app",
                "PhonePe",
                "Your OTP is 482910 for payment of ₹500"
            )
        )
        assertNull(
            NotificationParser.parse(
                "com.phonepe.app",
                "PhonePe",
                "Payment of ₹500 to Amazon failed"
            )
        )
    }

    @Test
    fun ignoresIncomingCreditUnlessOptedIn() {
        assertNull(
            NotificationParser.parse(
                "com.google.android.apps.nbu.paisa.user",
                "Google Pay",
                "Received ₹1200 from Rahul",
                allowIncomeTracking = false
            )
        )
        val allowed = NotificationParser.parse(
            "com.google.android.apps.nbu.paisa.user",
            "Google Pay",
            "Received ₹1200 from Rahul",
            allowIncomeTracking = true
        )
        assertNotNull(allowed)
        assertEquals("income", allowed!!.transactionType)
    }
}
