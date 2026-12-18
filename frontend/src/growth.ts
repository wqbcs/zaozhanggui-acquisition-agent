import { request } from './api';

export interface GrowthCategory { id: string; label: string }
export interface GrowthTopic {
  id: string; title: string; hashtag: string; heat: number; angle: string; category: string;
  source: 'DEMO'; live: false; note: string;
}
export interface GrowthScriptShot { time: string; shot: string; voiceover: string; on_screen: string }
export interface GrowthScript {
  id: string; style: string; title: string; hook: string; shots: GrowthScriptShot[]; cta: string;
  required_materials: string[]; duration_seconds: number; topic: string; notice: string;
}
export interface PublishCheck { level: 'OK' | 'WARN' | 'ERROR'; message: string }
export interface PublishPlatform {
  label: string; aspect: string; resolution: string; title_max: number; description_max: number; topic_max: number;
  title: string; description: string; topics: string[]; checks: PublishCheck[];
  publish_ready: boolean; requires: string;
}
export interface PublishPackage {
  platforms: Record<string, PublishPlatform>;
  generated_on: string;
  publish_ready: boolean;
  notice: string;
}

export async function fetchCategories(signal?: AbortSignal) {
  const data = await request<{ items: GrowthCategory[] }>('/growth/categories', { signal });
  return data.items;
}
export async function fetchHotTopics(category: string, signal?: AbortSignal) {
  return request<{ scope: string; items: GrowthTopic[]; source: 'DEMO'; live: false; note: string }>(`/growth/hot-topics?category=${encodeURIComponent(category)}`, { signal });
}
export async function createScripts(input: { topic_id: string; product_name: string; price_fen: number | null; selling_points: string; audience?: string; duration_seconds: number }) {
  return request<{ items: GrowthScript[]; generator: string; notice: string }>('/growth/scripts', { method: 'POST', body: input });
}
export async function createPublishPackage(input: { platforms: string[]; title: string; description: string; topics: string[]; price_fen: number | null }) {
  return request<PublishPackage>('/growth/publish-package', { method: 'POST', body: input });
}