import axios from 'axios';
import { Platform } from 'react-native';

const configuredUrl = process.env.EXPO_PUBLIC_RMS_URL?.replace(/\/+$/, '');
const developmentUrl = Platform.OS === 'android'
  ? 'http://10.0.2.2/renter-system/website'
  : 'http://127.0.0.1/renter-system/website';
let token;

export function serverUrl(path = '') {
  const base = configuredUrl || (__DEV__ ? developmentUrl : '');
  if (!base || (!__DEV__ && !/^https:\/\//i.test(base))) return path;
  return base + path;
}

export function setSession(value) {
  token = value;
}

const api = axios.create({ timeout: 15000 });
api.interceptors.request.use(config => {
  if (!/^https?:\/\//i.test(config.url || '')) {
    throw new Error('Set EXPO_PUBLIC_RMS_URL to the HTTPS address of your rental website.');
  }
  if (token && config.url.startsWith(serverUrl('/api/')) && !config.url.endsWith('/auth/login.php')) {
    config.headers.Authorization = 'Bearer ' + token;
  }
  return config;
});

export async function endSession() {
  try {
    await api.post(serverUrl('/api/auth/logout.php'));
  } finally {
    setSession(undefined);
  }
}

export default api;
