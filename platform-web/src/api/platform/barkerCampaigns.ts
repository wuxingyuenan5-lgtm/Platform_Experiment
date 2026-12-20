import { researchRequest } from '../hedgeResearch';

export interface BarkerCampaign {
  id: string;
  name: string;
  platform: string;
  entry: string;
  product: string;
  asset: string;
  apyPct: string;
  apyNote: string | null;
  example: string | null;
  tags: string[];
  notes: string | null;
  expiresAt: string | null;
  lockDays: number | null;
  redemptionDays: number | null;
}
export interface CampaignSnapshot {
  retrievedAt: string | null;
  status: 'ready' | 'stale' | 'no_data' | 'error';
  campaigns: BarkerCampaign[];
}
export function getBarkerCampaigns(signal: AbortSignal) {
  return researchRequest<CampaignSnapshot>({ url: '/research/crypto/barker-campaigns', signal });
}
