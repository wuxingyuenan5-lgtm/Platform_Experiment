import axios, { type AxiosInstance, type AxiosRequestConfig } from 'axios';
import { getUserSystemCsrfToken, requestSessionData } from './userSystem';

export interface UserAdminNote {
  userId: string;
  adminNote?: string;
  rowVersion: number;
  updatedAt: string;
}

const client: AxiosInstance = axios.create({
  baseURL: '/api/v1',
  timeout: 15_000,
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
});

client.interceptors.request.use((config) => {
  const csrfToken = getUserSystemCsrfToken();
  if (String(config.method || 'GET').toUpperCase() === 'PATCH' && csrfToken) {
    config.headers.set('X-CSRF-Token', csrfToken);
  }
  return config;
});

function request<T>(config: AxiosRequestConfig): Promise<T> {
  return requestSessionData<T>(client, config, '运营备注请求失败');
}

export async function getUserAdminNote(userId: string): Promise<UserAdminNote> {
  return request({
    method: 'GET',
    url: `/users/${encodeURIComponent(userId)}/admin-note`,
  });
}

export async function updateUserAdminNote(
  userId: string,
  adminNote: string | null,
  expectedVersion: number,
): Promise<UserAdminNote> {
  return request({
    method: 'PATCH',
    url: `/users/${encodeURIComponent(userId)}/admin-note`,
    data: { adminNote, expectedVersion },
  });
}
