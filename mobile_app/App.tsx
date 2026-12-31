import React, { useEffect, useState } from 'react';
import {
  SafeAreaView, View, Text, TextInput, TouchableOpacity,
  ScrollView, StyleSheet, Alert, Platform
} from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { StatusBar } from 'expo-status-bar';
import { apiRequest, getAuthToken, setAuthToken, getApiBaseUrl, setApiBaseUrl } from './src/api/client';
import { SpendWiseNative, NativeUpiEvent } from './src/native/SpendWiseNative';

type Tab = 'dashboard' | 'transactions' | 'budgets' | 'ai' | 'review';
const OFFLINE_QUEUE_KEY = 'spendwise_offline_queue';

export default function App() {
  const [token, setToken] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>('dashboard');
  const [isRegister, setIsRegister] = useState(false);
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [apiUrlInput, setApiUrlInput] = useState('');

  const [dashboard, setDashboard] = useState<any>(null);
  const [transactions, setTransactions] = useState<any[]>([]);
  const [pendingReviews, setPendingReviews] = useState<any[]>([]);
  const [budgetData, setBudgetData] = useState<any>(null);

  const [txDesc, setTxDesc] = useState('');
  const [txAmount, setTxAmount] = useState('');
  const [budgetInput, setBudgetInput] = useState('');
  const [aiQuestion, setAiQuestion] = useState('');
  const [aiReply, setAiReply] = useState('');
  const [permGranted, setPermGranted] = useState(false);

  useEffect(() => {
    (async () => {
      setApiUrlInput(await getApiBaseUrl());
      const t = await getAuthToken();
      if (t) {
        setToken(t);
        refreshAll();
      }
      if (SpendWiseNative.isSupported) {
        setPermGranted(await SpendWiseNative.isNotificationAccessGranted());
      }
    })();

    const unsub = SpendWiseNative.subscribeUpiEvents(async (ev: NativeUpiEvent) => {
      try {
        await apiRequest('/api/mobile/transactions/review', {
          method: 'POST',
          body: JSON.stringify(ev),
        });
        refreshPending();
      } catch {
        const raw = (await AsyncStorage.getItem(OFFLINE_QUEUE_KEY)) || '[]';
        const q = JSON.parse(raw);
        q.push({ ...ev, description: `${ev.merchant} (${ev.app_name})`, source: 'Notification' });
        await AsyncStorage.setItem(OFFLINE_QUEUE_KEY, JSON.stringify(q));
      }
    });
    return unsub;
  }, []);

  async function refreshAll() {
    try {
      const [d, tx, b, p] = await Promise.all([
        apiRequest('/api/dashboard'),
        apiRequest('/api/transactions'),
        apiRequest('/api/budgets'),
        apiRequest('/api/mobile/transactions/pending'),
      ]);
      setDashboard(d);
      setTransactions(tx.transactions || []);
      setBudgetData(b);
      setPendingReviews(p.pending || []);
      await syncOfflineQueue();
    } catch (e: any) {
      if (String(e.message).includes('401')) {
        await setAuthToken(null);
        setToken(null);
      }
    }
  }

  async function refreshPending() {
    try {
      const p = await apiRequest('/api/mobile/transactions/pending');
      setPendingReviews(p.pending || []);
    } catch {}
  }

  async function syncOfflineQueue() {
    const raw = await AsyncStorage.getItem(OFFLINE_QUEUE_KEY);
    const items = raw ? JSON.parse(raw) : [];
    if (!items.length) return;
    try {
      await apiRequest('/api/sync', {
        method: 'POST',
        body: JSON.stringify({ device_id: `expo-${Platform.OS}`, transactions: items }),
      });
      await AsyncStorage.removeItem(OFFLINE_QUEUE_KEY);
    } catch {}
  }

  async function handleAuth() {
    try {
      if (apiUrlInput.trim()) await setApiBaseUrl(apiUrlInput.trim());
      const path = isRegister ? '/api/auth/register' : '/api/auth/login';
      const body = isRegister ? { username, email, password, device_name: 'SpendWise Expo' } : { username, password, device_name: 'SpendWise Expo' };
      const res = await apiRequest(path, { method: 'POST', body: JSON.stringify(body) });
      await setAuthToken(res.token);
      setToken(res.token);
      refreshAll();
    } catch (e: any) {
      Alert.alert('Authentication Error', e.message);
    }
  }

  async function handleAddTx() {
    if (!txDesc.trim() || Number(txAmount) <= 0) return;
    try {
      await apiRequest('/api/transactions', {
        method: 'POST',
        body: JSON.stringify({ description: txDesc, amount: Number(txAmount), transaction_type: 'expense', category: 'Auto' }),
      });
      setTxDesc('');
      setTxAmount('');
      refreshAll();
    } catch (e: any) {
      Alert.alert('Error', e.message);
    }
  }

  async function handleSetBudget() {
    if (Number(budgetInput) <= 0) return;
    await apiRequest('/api/budgets', { method: 'POST', body: JSON.stringify({ amount: Number(budgetInput) }) });
    setBudgetInput('');
    refreshAll();
  }

  async function handleAskAi() {
    if (!aiQuestion.trim()) return;
    const res = await apiRequest('/api/ai/ask', { method: 'POST', body: JSON.stringify({ question: aiQuestion }) });
    setAiReply(`${res.answer}${res.projection ? '\n\n' + res.projection : ''}`);
  }

  async function handleConfirmReview(id: number) {
    await apiRequest('/api/mobile/transactions/confirm', { method: 'POST', body: JSON.stringify({ pending_id: id }) });
    refreshAll();
  }

  async function handleRejectReview(id: number) {
    await apiRequest('/api/mobile/transactions/reject', { method: 'POST', body: JSON.stringify({ pending_id: id }) });
    refreshPending();
  }

  if (!token) {
    return (
      <SafeAreaView style={styles.container}>
        <StatusBar style="light" />
        <View style={styles.card}>
          <Text style={styles.title}>SpendWise</Text>
          <Text style={styles.muted}>Unified Expo + Kotlin Finance Platform</Text>
          <TextInput style={styles.input} placeholder="Backend URL" placeholderTextColor="#94A3B8" value={apiUrlInput} onChangeText={setApiUrlInput} />
          <TextInput style={styles.input} placeholder="Username or Email" placeholderTextColor="#94A3B8" value={username} onChangeText={setUsername} autoCapitalize="none" />
          {isRegister && <TextInput style={styles.input} placeholder="Email" placeholderTextColor="#94A3B8" value={email} onChangeText={setEmail} autoCapitalize="none" />}
          <TextInput style={styles.input} placeholder="Password" placeholderTextColor="#94A3B8" value={password} onChangeText={setPassword} secureTextEntry />
          <TouchableOpacity style={styles.btnPrimary} onPress={handleAuth}>
            <Text style={styles.btnText}>{isRegister ? 'Create Account' : 'Sign In'}</Text>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setIsRegister(!isRegister)} style={styles.linkBtn}>
            <Text style={styles.accentText}>{isRegister ? 'Already have an account? Sign In' : 'Need an account? Register'}</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar style="light" />
      <View style={styles.header}>
        <Text style={styles.title}>SpendWise</Text>
        <TouchableOpacity onPress={async () => { await setAuthToken(null); setToken(null); }}>
          <Text style={styles.muted}>Sign Out</Text>
        </TouchableOpacity>
      </View>

      <ScrollView style={styles.body}>
        {tab === 'dashboard' && dashboard && (
          <View>
            <View style={styles.card}>
              <Text style={styles.muted}>Current Balance</Text>
              <Text style={styles.kpi}>₹{dashboard.balance}</Text>
              <Text style={styles.muted}>Income: ₹{dashboard.total_income} • Expenses: ₹{dashboard.total_expenses}</Text>
              <Text style={styles.accentText}>Health Score: {dashboard.health_score?.score}/100 (Rule-based)</Text>
            </View>
            <View style={styles.card}>
              <Text style={styles.sectionTitle}>Recent Transactions</Text>
              {(dashboard.recent_transactions || []).map((t: any) => (
                <View key={t.id} style={styles.row}>
                  <Text style={styles.text}>{t.description} ({t.category})</Text>
                  <Text style={styles.accentText}>₹{t.amount}</Text>
                </View>
              ))}
            </View>
          </View>
        )}

        {tab === 'transactions' && (
          <View style={styles.card}>
            <Text style={styles.sectionTitle}>Add Transaction</Text>
            <TextInput style={styles.input} placeholder="Description (e.g., Swiggy)" placeholderTextColor="#94A3B8" value={txDesc} onChangeText={setTxDesc} />
            <TextInput style={styles.input} placeholder="Amount" placeholderTextColor="#94A3B8" value={txAmount} onChangeText={setTxAmount} keyboardType="numeric" />
            <TouchableOpacity style={styles.btnPrimary} onPress={handleAddTx}><Text style={styles.btnText}>Add Expense</Text></TouchableOpacity>
            {transactions.map((t) => (
              <View key={t.id} style={styles.row}>
                <Text style={styles.text}>{t.description} • {t.category}</Text>
                <Text style={styles.accentText}>₹{t.amount}</Text>
              </View>
            ))}
          </View>
        )}

        {tab === 'budgets' && budgetData && (
          <View style={styles.card}>
            <Text style={styles.sectionTitle}>Monthly Budget</Text>
            <Text style={styles.kpi}>₹{budgetData.monthly_expenses} / ₹{budgetData.monthly_budget}</Text>
            <Text style={styles.muted}>{budgetData.prediction?.explanation}</Text>
            <TextInput style={styles.input} placeholder="Set Monthly Budget (₹)" placeholderTextColor="#94A3B8" value={budgetInput} onChangeText={setBudgetInput} keyboardType="numeric" />
            <TouchableOpacity style={styles.btnPrimary} onPress={handleSetBudget}><Text style={styles.btnText}>Save Budget</Text></TouchableOpacity>
          </View>
        )}

        {tab === 'ai' && (
          <View style={styles.card}>
            <Text style={styles.sectionTitle}>AI Financial Assistant</Text>
            <TextInput style={styles.input} placeholder="Ask about your spending or budget..." placeholderTextColor="#94A3B8" value={aiQuestion} onChangeText={setAiQuestion} />
            <TouchableOpacity style={styles.btnPrimary} onPress={handleAskAi}><Text style={styles.btnText}>Ask</Text></TouchableOpacity>
            {!!aiReply && <Text style={[styles.text, { marginTop: 12 }]}>{aiReply}</Text>}
          </View>
        )}

        {tab === 'review' && (
          <View style={styles.card}>
            <Text style={styles.sectionTitle}>UPI Notification Integration</Text>
            <Text style={styles.muted}>Native Listener: {SpendWiseNative.isSupported ? (permGranted ? 'Granted' : 'Not Granted') : 'Web / Expo Go'}</Text>
            {SpendWiseNative.isSupported && (
              <TouchableOpacity style={styles.btnPrimary} onPress={() => SpendWiseNative.openNotificationAccessSettings()}>
                <Text style={styles.btnText}>Open Notification Access Settings</Text>
              </TouchableOpacity>
            )}
            <Text style={[styles.sectionTitle, { marginTop: 16 }]}>Pending Reviews ({pendingReviews.length})</Text>
            {pendingReviews.map((p) => (
              <View key={p.id} style={styles.reviewItem}>
                <Text style={styles.text}>{p.merchant || p.app_name} — ₹{p.amount} ({p.suggested_category})</Text>
                <View style={styles.row}>
                  <TouchableOpacity onPress={() => handleConfirmReview(p.id)}><Text style={styles.accentText}>Confirm</Text></TouchableOpacity>
                  <TouchableOpacity onPress={() => handleRejectReview(p.id)}><Text style={{ color: '#F43F5E' }}>Reject</Text></TouchableOpacity>
                </View>
              </View>
            ))}
          </View>
        )}
      </ScrollView>

      <View style={styles.navBar}>
        {(['dashboard', 'transactions', 'budgets', 'ai', 'review'] as Tab[]).map((t) => (
          <TouchableOpacity key={t} onPress={() => setTab(t)} style={styles.navItem}>
            <Text style={tab === t ? styles.accentText : styles.muted}>{t.toUpperCase()}</Text>
          </TouchableOpacity>
        ))}
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#080D1A', padding: 16 },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  body: { flex: 1 },
  card: { backgroundColor: '#121D32', borderColor: '#25334D', borderWidth: 1, borderRadius: 14, padding: 16, marginBottom: 14 },
  title: { color: '#F1F5F9', fontSize: 22, fontWeight: '700' },
  sectionTitle: { color: '#F1F5F9', fontSize: 16, fontWeight: '600', marginBottom: 10 },
  kpi: { color: '#F1F5F9', fontSize: 26, fontWeight: '700', marginVertical: 6 },
  text: { color: '#F1F5F9', fontSize: 14 },
  muted: { color: '#94A3B8', fontSize: 13 },
  accentText: { color: '#22D3EE', fontWeight: '600', fontSize: 13 },
  input: { backgroundColor: '#080D1A', borderColor: '#25334D', borderWidth: 1, borderRadius: 8, color: '#F1F5F9', padding: 10, marginTop: 10 },
  btnPrimary: { backgroundColor: '#8B5CF6', borderRadius: 8, padding: 12, alignItems: 'center', marginTop: 12 },
  btnText: { color: '#FFFFFF', fontWeight: '700' },
  linkBtn: { marginTop: 12, alignItems: 'center' },
  row: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: '#25334D' },
  reviewItem: { paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: '#25334D' },
  navBar: { flexDirection: 'row', justifyContent: 'space-around', backgroundColor: '#0D1528', borderTopWidth: 1, borderTopColor: '#25334D', paddingVertical: 12 },
  navItem: { paddingHorizontal: 6 },
});
