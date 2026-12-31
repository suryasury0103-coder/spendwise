package com.spendwise.companion.parser

object CategorySuggester {
    private val rules = mapOf(
        "Food" to listOf("swiggy", "zomato", "pizza", "burger", "cafe", "coffee", "restaurant", "bakery", "tea", "chai"),
        "Groceries" to listOf("bigbasket", "blinkit", "zepto", "instamart", "dmart", "grocery", "supermarket", "kirana"),
        "Shopping" to listOf("amazon", "flipkart", "myntra", "ajio", "nykaa", "meesho", "croma", "mall"),
        "Transport" to listOf("uber", "ola", "rapido", "metro", "irctc", "petrol", "fuel", "parking", "fastag"),
        "Education" to listOf("udemy", "coursera", "college", "school", "university", "books", "tuition"),
        "Entertainment" to listOf("netflix", "spotify", "prime", "hotstar", "bookmyshow", "pvr", "cinema", "movie"),
        "Healthcare" to listOf("apollo", "pharmeasy", "1mg", "netmeds", "pharmacy", "hospital", "clinic", "medical"),
        "Bills" to listOf("electricity", "water", "gas", "broadband", "airtel", "jio", "recharge", "bill", "insurance"),
        "Rent" to listOf("rent", "landlord", "housing", "maintenance", "hostel"),
        "Investment" to listOf("zerodha", "groww", "upstox", "mutual fund", "sip")
    )

    fun suggest(merchant: String, txType: String = "expense"): String {
        val text = merchant.lowercase()
        if (txType == "income") {
            return when {
                text.contains("salary") || text.contains("payroll") -> "Salary"
                text.contains("freelance") || text.contains("invoice") -> "Freelance"
                else -> "Other"
            }
        }
        for ((category, keywords) in rules) {
            if (keywords.any { text.contains(it) }) {
                return category
            }
        }
        return "Other"
    }
}
