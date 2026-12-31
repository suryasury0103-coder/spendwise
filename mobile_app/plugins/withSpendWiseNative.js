const { withAndroidManifest, withMainApplication } = require('@expo/config-plugins');

/**
 * Expo Config Plugin that registers SpendWise's single NotificationListenerService
 * and SpendWiseNativePackage in the generated Android project during `expo prebuild`.
 */
module.exports = function withSpendWiseNative(config) {
  config = withAndroidManifest(config, (cfg) => {
    const app = cfg.modResults.manifest.application[0];
    app.service = app.service || [];
    const hasService = app.service.some(
      (s) => s.$['android:name'] === 'com.spendwise.app.nativebridge.SpendWiseNotificationListenerService'
    );
    if (!hasService) {
      app.service.push({
        $: {
          'android:name': 'com.spendwise.app.nativebridge.SpendWiseNotificationListenerService',
          'android:exported': 'true',
          'android:permission': 'android.permission.BIND_NOTIFICATION_LISTENER_SERVICE',
        },
        'intent-filter': [
          {
            action: [{ $: { 'android:name': 'android.service.notification.NotificationListenerService' } }],
          },
        ],
      });
    }
    return cfg;
  });

  config = withMainApplication(config, (cfg) => {
    if (!cfg.modResults.contents.includes('SpendWiseNativePackage')) {
      cfg.modResults.contents = cfg.modResults.contents.replace(
        'PackageList(this).packages',
        'PackageList(this).packages.apply { add(com.spendwise.app.nativebridge.SpendWiseNativePackage()) }'
      );
    }
    return cfg;
  });

  return config;
};
