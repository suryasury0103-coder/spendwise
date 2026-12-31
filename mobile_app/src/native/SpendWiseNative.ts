import { NativeModules, NativeEventEmitter, Platform } from 'react-native';

const NativeBridge = Platform.OS === 'android' ? NativeModules.SpendWiseNative : null;
const emitter = NativeBridge ? new NativeEventEmitter(NativeBridge) : null;

export interface NativeUpiEvent {
  uuid: string;
  app_name: string;
  merchant: string;
  amount: number;
  reference_id: string;
  transaction_date: string;
  transaction_type: 'expense' | 'income';
  suggested_category: string;
}

export const SpendWiseNative = {
  isSupported: Boolean(NativeBridge),

  async isNotificationAccessGranted(): Promise<boolean> {
    if (!NativeBridge) return false;
    return NativeBridge.isNotificationAccessGranted();
  },

  openNotificationAccessSettings(): void {
    NativeBridge?.openNotificationAccessSettings();
  },

  setMonitoringPaused(paused: boolean): void {
    NativeBridge?.setMonitoringPaused(paused);
  },

  async isMonitoringPaused(): Promise<boolean> {
    if (!NativeBridge) return false;
    return NativeBridge.isMonitoringPaused();
  },

  setIncomeTrackingEnabled(enabled: boolean): void {
    NativeBridge?.setIncomeTrackingEnabled(enabled);
  },

  async authenticateBiometric(): Promise<boolean> {
    if (!NativeBridge) return true;
    return NativeBridge.authenticateBiometric();
  },

  subscribeUpiEvents(cb: (ev: NativeUpiEvent) => void): () => void {
    if (!emitter) return () => {};
    const sub = emitter.addListener('onUpiNotificationDetected', cb);
    return () => sub.remove();
  },
};
