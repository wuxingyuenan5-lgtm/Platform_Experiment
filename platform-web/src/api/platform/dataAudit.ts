import { shallowRef } from 'vue';

import { createStrategyClient } from './strategyClient';

export interface DataCheck {
  key: string;
  name: string;
  group: string;
  status: 'healthy' | 'warning' | 'error' | 'info';
  message: string;
  checkedAt: string;
  dataPriority?: 'P0' | 'P1' | 'P2';
  triage?: 'impact' | 'action' | 'watch' | 'archive' | null;
  evidence: Record<string, unknown>;
}
export interface DataAuditReport {
  checkedAt: string | null;
  monitorStale: boolean;
  summary: Record<string, number>;
  issueCount?: number;
  highestIssuePriority?: DataCheck['dataPriority'] | null;
  highestIssueCount?: number;
  checks: DataCheck[];
  alerts: {
    id: string;
    message: string;
    status: string;
    severity: string;
    first_seen_at: string;
    last_seen_at: string;
    occurrence_count: number;
    affected?: number;
    resolution_reason?: string;
  }[];
}
export const dashboardAudit = shallowRef<
  Awaited<ReturnType<typeof getDataAuditSummary>> | 'unavailable' | null
>(null);
const client = createStrategyClient();
export type MaintenanceAction = 'refresh' | 'backfill' | 'minutes';
export async function maintainEtf(action: MaintenanceAction): Promise<{ message: string }> {
  return (
    await client.post('/research/etf-maintenance', null, { params: { action }, timeout: 120000 })
  ).data;
}
export async function getDataAudit(): Promise<DataAuditReport> {
  return (await client.get('/risk/data-audit')).data;
}
export async function getDataAuditSummary(): Promise<
  Pick<
    DataAuditReport,
    | 'checkedAt'
    | 'monitorStale'
    | 'summary'
    | 'issueCount'
    | 'highestIssuePriority'
    | 'highestIssueCount'
  >
> {
  return (await client.get('/risk/data-audit', { params: { summary_only: true } })).data;
}
