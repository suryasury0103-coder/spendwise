package com.spendwise.companion

import com.spendwise.companion.model.ParsedTransaction
import com.spendwise.companion.parser.DuplicateDetector
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DuplicateDetectorTest {

    @Test
    fun detectsDuplicateByReferenceIdOrAmountMerchantDate() {
        val existing = listOf(
            ParsedTransaction("1", "Google Pay", 250.0, "Swiggy", "REF999", "2026-12-27", "expense", "Food")
        )
        val dupRef = ParsedTransaction("2", "PhonePe", 250.0, "Other", "REF999", "2026-12-27", "expense", "Food")
        val dupSame = ParsedTransaction("3", "Google Pay", 250.0, "Swiggy", "", "2026-12-27", "expense", "Food")
        val unique = ParsedTransaction("4", "Google Pay", 300.0, "Uber", "REF888", "2026-12-27", "expense", "Transport")

        assertTrue(DuplicateDetector.isDuplicate(dupRef, existing))
        assertTrue(DuplicateDetector.isDuplicate(dupSame, existing))
        assertFalse(DuplicateDetector.isDuplicate(unique, existing))
    }
}
