import axios, { type AxiosInstance, type AxiosRequestConfig } from 'axios';
import { getUserSystemCsrfToken, requestSessionData } from './userSystem';

export type HoldingSource = 'manual_admin' | 'migration' | 'external_import';
export type ManualHoldingSource = 'manual_admin';
export type HoldingStatus = 'active' | 'closed';
export type NavStatus = 'available' | 'stale' | 'unavailable';

export interface FundSummary {
  fundId: string;
  fundName: string;
  fundCode?: string;
  baseCurrency: string;
}

export interface MemberHolding {
  holdingId: string;
  memberUserId: string;
  fundId: string;
  fundName: string;
  fundCode?: string;
  currency: string;
  shareQuantity: string;
  latestUnitNav?: string;
  marketValue?: string;
  cumulativeInvested: string;
  cumulativeReturn?: string;
  returnRate?: string;
  navStatus: NavStatus;
  navValuationTime?: string;
  confirmedAt?: string;
  asOf: string;
  source: HoldingSource;
  status: HoldingStatus;
  rowVersion: number;
  updatedAt: string;
}

export interface UpsertMemberHoldingPayload {
  shareQuantity: string;
  cumulativeInvested: string;
  confirmedAt?: string;
  asOf: string;
  source?: ManualHoldingSource;
  status?: HoldingStatus;
  expectedVersion?: number;
}

export interface UpsertFundNavPayload {
  unitNav: string;
  valuationTime: string;
  currency: string;
  source?: ManualHoldingSource;
  fundCode?: string;
}

export interface FundNavMutationResult {
  fund: FundSummary;
  unitNav: string;
  valuationTime: string;
  currency: string;
  source: HoldingSource;
}

const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS', 'TRACE']);
const client: AxiosInstance = axios.create({
  baseURL: '/api/v1',
  timeout: 15_000,
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
});

client.interceptors.request.use((config) => {
  const method = String(config.method || 'GET').toUpperCase();
  const csrfToken = getUserSystemCsrfToken();
  if (!SAFE_METHODS.has(method) && csrfToken) {
    config.headers.set('X-CSRF-Token', csrfToken);
  }
  return config;
});

function request<T>(config: AxiosRequestConfig): Promise<T> {
  return requestSessionData<T>(client, config, '持仓请求失败');
}

export async function getSelfMemberHoldings(): Promise<MemberHolding[]> {
  const result = await request<{ items: MemberHolding[] }>({
    method: 'GET',
    url: '/me/holdings',
  });
  return result.items;
}

export async function getAdminMemberHoldings(userId: string): Promise<MemberHolding[]> {
  const result = await request<{ items: MemberHolding[] }>({
    method: 'GET',
    url: `/users/${encodeURIComponent(userId)}/holdings`,
  });
  return result.items;
}

export async function listHoldingFunds(): Promise<FundSummary[]> {
  const result = await request<{ items: FundSummary[] }>({
    method: 'GET',
    url: '/users/holdings/funds',
  });
  return result.items;
}

export async function putAdminMemberHolding(
  userId: string,
  fundId: string,
  payload: UpsertMemberHoldingPayload,
): Promise<MemberHolding> {
  return request({
    method: 'PUT',
    url: `/users/${encodeURIComponent(userId)}/holdings/${encodeURIComponent(fundId)}`,
    data: payload,
  });
}

export async function putHoldingFundNav(
  fundId: string,
  payload: UpsertFundNavPayload,
): Promise<FundNavMutationResult> {
  return request({
    method: 'PUT',
    url: `/users/holdings/funds/${encodeURIComponent(fundId)}/nav`,
    data: payload,
  });
}
