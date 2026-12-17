import { researchRequest } from '@/api/hedgeResearch';

export interface TopicSnapshot<T> {
  date: string;
  stale?: boolean;
  dates?: string[];
  updatedAt?: string;
  source: string;
  data: T | null;
}

export function getResearchTopic<T>(topic: string, signal: AbortSignal, date?: string) {
  return researchRequest<TopicSnapshot<T>>({
    method: 'GET',
    url: '/research/topics/' + encodeURIComponent(topic),
    params: date ? { date } : undefined,
    signal,
  });
}
