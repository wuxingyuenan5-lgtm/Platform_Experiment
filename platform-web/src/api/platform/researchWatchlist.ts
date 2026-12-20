import axios, { type AxiosInstance, type AxiosRequestConfig } from 'axios';

import { getUserSystemCsrfToken, requestSessionData } from './userSystem';

export interface AccountResearchWatchlistItem {
  code: string;
  name: string;
  group: string;
}

export interface AccountResearchWatchlist {
  items: AccountResearchWatchlistItem[];
  rowVersion: number;
  updatedAt?: string | null;
}

const client: AxiosInstance = axios.create({
  baseURL: '/api/v1',
  timeout: 15_000,
  withCredentials: true,
});

function request<T>(config: AxiosRequestConfig): Promise<T> {
  return requestSessionData<T>(client, config, '账号自选股请求失败');
}

export async function getAccountResearchWatchlist(): Promise<AccountResearchWatchlist> {
  return request({ method: 'GET', url: '/me/research-watchlist' });
}

export async function replaceAccountResearchWatchlist(
  items: AccountResearchWatchlistItem[],
  expectedVersion: number,
): Promise<AccountResearchWatchlist> {
  const csrfToken = getUserSystemCsrfToken();
  return request({
    method: 'PUT',
    url: '/me/research-watchlist',
    data: { items, expectedVersion },
    headers: csrfToken ? { 'X-CSRF-Token': csrfToken } : undefined,
  });
}
