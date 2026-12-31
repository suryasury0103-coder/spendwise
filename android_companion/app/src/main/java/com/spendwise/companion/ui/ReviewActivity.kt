package com.spendwise.companion.ui

import android.os.Bundle
import android.widget.ArrayAdapter
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import com.spendwise.companion.data.LocalTransactionStore
import com.spendwise.companion.databinding.ActivityReviewBinding
import com.spendwise.companion.model.ParsedTransaction
import com.spendwise.companion.network.SpendWiseApiClient
import com.spendwise.companion.security.TokenManager
import java.util.UUID
import kotlin.concurrent.thread

class ReviewActivity : AppCompatActivity() {

    private lateinit var binding: ActivityReviewBinding

    private val categories = listOf(
        "Food", "Groceries", "Shopping", "Transport", "Education",
        "Entertainment", "Healthcare", "Bills", "Rent", "Salary", "Freelance", "Investment", "Other"
    )

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityReviewBinding.inflate(layoutInflater)
        setContentView(binding.root)

        val uuid = intent.getStringExtra("uuid") ?: UUID.randomUUID().toString()
        val appName = intent.getStringExtra("appName") ?: "UPI"
        val merchant = intent.getStringExtra("merchant") ?: ""
        val amount = intent.getDoubleExtra("amount", 0.0)
        val refId = intent.getStringExtra("referenceId") ?: ""
        val txDate = intent.getStringExtra("transactionDate") ?: ""
        val txType = intent.getStringExtra("transactionType") ?: "expense"
        val suggestedCat = intent.getStringExtra("suggestedCategory") ?: "Other"
        val isDup = intent.getBooleanExtra("isDuplicate", false)

        binding.tvAppName.text = "App: $appName"
        binding.tvDate.text = "Date: $txDate"
        binding.etMerchant.setText(merchant)
        binding.etAmount.setText(amount.toString())
        if (isDup) {
            binding.tvDuplicateWarning.text = "Warning: Possible duplicate transaction detected."
        }

        val adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, categories)
        binding.spinnerCategory.adapter = adapter
        val idx = categories.indexOf(suggestedCat).coerceAtLeast(0)
        binding.spinnerCategory.setSelection(idx)

        binding.btnConfirm.setOnClickListener {
            val finalTx = ParsedTransaction(
                uuid = uuid,
                appName = appName,
                amount = binding.etAmount.text.toString().toDoubleOrNull() ?: amount,
                merchant = binding.etMerchant.text.toString().trim(),
                referenceId = refId,
                transactionDate = txDate,
                transactionType = txType,
                suggestedCategory = binding.spinnerCategory.selectedItem.toString(),
                isDuplicate = isDup
            )

            val store = LocalTransactionStore(this)
            val api = SpendWiseApiClient(TokenManager(this))
            thread {
                val synced = api.confirmTransaction(finalTx)
                store.saveConfirmed(finalTx, if (synced) "synced" else "pending")
                runOnUiThread {
                    Toast.makeText(
                        this,
                        if (synced) "Transaction saved & synced" else "Saved offline; will sync later",
                        Toast.LENGTH_SHORT
                    ).show()
                    finish()
                }
            }
        }

        binding.btnReject.setOnClickListener {
            Toast.makeText(this, "Transaction ignored", Toast.LENGTH_SHORT).show()
            finish()
        }
    }
}
