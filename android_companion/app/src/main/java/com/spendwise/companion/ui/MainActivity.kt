package com.spendwise.companion.ui

import android.content.ComponentName
import android.content.Intent
import android.os.Bundle
import android.provider.Settings
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import com.spendwise.companion.databinding.ActivityMainBinding
import com.spendwise.companion.network.SpendWiseApiClient
import com.spendwise.companion.security.TokenManager
import com.spendwise.companion.service.SpendWiseNotificationListenerService
import com.spendwise.companion.sync.SyncWorker
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding
    private lateinit var tokenManager: TokenManager

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        tokenManager = TokenManager(this)
        if (tokenManager.isBiometricEnabled()) {
            promptBiometricLock()
        }

        scheduleBackgroundSync()
        setupListeners()
        refreshUi()
    }

    override fun onResume() {
        super.onResume()
        refreshUi()
    }

    private fun isNotificationAccessGranted(): Boolean {
        val enabled = Settings.Secure.getString(contentResolver, "enabled_notification_listeners") ?: return false
        val cn = ComponentName(this, SpendWiseNotificationListenerService::class.java)
        return enabled.contains(cn.flattenToString())
    }

    private fun setupListeners() {
        binding.btnGrantPermission.setOnClickListener {
            AlertDialog.Builder(this)
                .setTitle("Notification Access Disclosure")
                .setMessage(
                    "SpendWise reads ONLY payment notifications from supported UPI apps (Google Pay, PhonePe, Paytm, BHIM, Amazon Pay) " +
                    "to extract merchant, amount, date, and reference ID. It NEVER reads OTPs, UPI PINs, CVVs, or banking databases, " +
                    "and discards raw notification text immediately."
                )
                .setPositiveButton("Open Settings") { _, _ ->
                    startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
                }
                .setNegativeButton("Cancel", null)
                .show()
        }

        binding.btnPauseResume.setOnClickListener {
            val next = !tokenManager.isMonitoringPaused()
            tokenManager.setMonitoringPaused(next)
            refreshUi()
        }

        binding.switchIncomeTracking.setOnCheckedChangeListener { _, isChecked ->
            tokenManager.setIncomeTrackingEnabled(isChecked)
        }

        binding.switchBiometric.setOnCheckedChangeListener { _, isChecked ->
            tokenManager.setBiometricEnabled(isChecked)
        }

        binding.btnLogin.setOnClickListener {
            val url = binding.etBaseUrl.text.toString().trim()
            val user = binding.etUsername.text.toString().trim()
            val pass = binding.etPassword.text.toString()
            if (url.isNotEmpty()) tokenManager.setBaseUrl(url)
            thread {
                val ok = SpendWiseApiClient(tokenManager).login(user, pass)
                runOnUiThread {
                    Toast.makeText(this, if (ok) "Connected to SpendWise" else "Login failed", Toast.LENGTH_SHORT).show()
                    refreshUi()
                }
            }
        }

        binding.btnDisconnect.setOnClickListener {
            tokenManager.clearToken()
            tokenManager.setMonitoringPaused(true)
            Toast.makeText(this, "Disconnected from SpendWise backend", Toast.LENGTH_SHORT).show()
            refreshUi()
        }
    }

    private fun refreshUi() {
        val permGranted = isNotificationAccessGranted()
        val paused = tokenManager.isMonitoringPaused()
        binding.tvPermissionStatus.text = if (permGranted) "Permission: Granted" else "Permission: Not Granted"
        binding.tvMonitoringStatus.text = if (paused) "Monitoring: Paused" else "Monitoring: Active"
        binding.btnPauseResume.text = if (paused) "Resume Monitoring" else "Pause Monitoring"
        binding.tvLastDetected.text = "Last Detected: ${tokenManager.getLastDetected()}"
        binding.tvAuthStatus.text = if (tokenManager.getToken() != null) "Account: Connected" else "Account: Not Connected"
        binding.etBaseUrl.setText(tokenManager.getBaseUrl())
        binding.switchIncomeTracking.isChecked = tokenManager.isIncomeTrackingEnabled()
        binding.switchBiometric.isChecked = tokenManager.isBiometricEnabled()
    }

    private fun scheduleBackgroundSync() {
        val constraints = Constraints.Builder()
            .setRequiredNetworkType(NetworkType.CONNECTED)
            .setRequiresBatteryNotLow(true)
            .build()
        val work = PeriodicWorkRequestBuilder<SyncWorker>(15, TimeUnit.MINUTES)
            .setConstraints(constraints)
            .build()
        WorkManager.getInstance(this).enqueueUniquePeriodicWork(
            "spendwise_sync",
            ExistingPeriodicWorkPolicy.KEEP,
            work
        )
    }

    private fun promptBiometricLock() {
        val bm = BiometricManager.from(this)
        if (bm.canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG) != BiometricManager.BIOMETRIC_SUCCESS) return
        val prompt = BiometricPrompt(
            this, ContextCompat.getMainExecutor(this),
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                    finish()
                }
            }
        )
        val info = BiometricPrompt.PromptInfo.Builder()
            .setTitle("Unlock SpendWise")
            .setNegativeButtonText("Exit")
            .build()
        prompt.authenticate(info)
    }
}
