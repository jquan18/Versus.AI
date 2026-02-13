// ============================================
// API Configuration
// ============================================

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
export const WS_URL = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000/ws';

// ============================================
// Network Profiles
// ============================================

export interface NetworkProfileOption {
  value: '4G' | '3G' | 'Slow3G' | 'NoThrottle';
  label: string;
  description: string;
}

export const NETWORK_PROFILES: NetworkProfileOption[] = [
  { value: '4G', label: '4G (Fast)', description: '4 Mbps, 20ms latency' },
  { value: '3G', label: '3G (Medium)', description: '1.6 Mbps, 150ms latency' },
  { value: 'Slow3G', label: 'Slow 3G', description: '500 Kbps, 400ms latency' },
  { value: 'NoThrottle', label: 'No Throttle', description: 'Full speed' },
] as const;

// ============================================
// Device Profiles
// ============================================

export interface DeviceProfileOption {
  value: 'Mobile' | 'Desktop';
  label: string;
  description: string;
}

export const DEVICE_PROFILES: DeviceProfileOption[] = [
  { value: 'Mobile', label: 'Mobile', description: 'iPhone 14 Pro (393×852)' },
  { value: 'Desktop', label: 'Desktop / PC', description: '1920×1080, Chrome' },
] as const;

// ============================================
// Locale Profiles
// ============================================

export interface LocaleProfileOption {
  value: string;
  label: string;
  description: string;
}

export const LOCALE_PROFILES: LocaleProfileOption[] = [
  { value: 'en-US', label: 'English (US)', description: 'Default' },
  { value: 'zh-CN', label: 'Chinese (Simplified)', description: 'Mandarin' },
  { value: 'ar-SA', label: 'Arabic', description: 'RTL layout' },
  { value: 'pt-BR', label: 'Portuguese (Brazil)', description: 'Latin America' },
  { value: 'ms-MY', label: 'Malay', description: 'Southeast Asia' },
  { value: 'ja-JP', label: 'Japanese', description: 'East Asia' },
  { value: 'de-DE', label: 'German', description: 'Europe' },
  { value: 'fr-FR', label: 'French', description: 'Europe' },
  { value: 'es-ES', label: 'Spanish', description: 'Europe/LatAm' },
  { value: 'ko-KR', label: 'Korean', description: 'East Asia' },
] as const;

// ============================================
// Archetype Styling
// ============================================

export interface ArchetypeStyle {
  bg: string;
  text: string;
  border: string;
}

export const ARCHETYPE_COLORS: Record<string, ArchetypeStyle> = {
  accessibility_focused: {
    bg: 'bg-purple/10',
    text: 'text-purple',
    border: 'border-purple/30'
  },
  speed_focused: {
    bg: 'bg-primary-muted',
    text: 'text-primary',
    border: 'border-primary/30'
  },
  security_focused: {
    bg: 'bg-success-muted',
    text: 'text-success',
    border: 'border-success/30'
  },
  custom: {
    bg: 'bg-slate-700/20',
    text: 'text-text-secondary',
    border: 'border-slate-700/30'
  },
} as const;

// ============================================
// Metric Thresholds
// ============================================

export interface MetricThreshold {
  max: number;
  color: string;
  bg: string;
}

export const METRIC_THRESHOLDS: Record<string, MetricThreshold> = {
  low: {
    max: 3,
    color: 'text-success',
    bg: 'bg-success'
  },
  medium: {
    max: 6,
    color: 'text-warning',
    bg: 'bg-warning'
  },
  high: {
    max: 10,
    color: 'text-danger',
    bg: 'bg-danger'
  },
} as const;

// ============================================
// Evaluation Metrics (SOTA test quality)
// ============================================

export interface EvaluationMetricConfig {
  label: string;
  shortLabel: string;
  description: string;
  goodThreshold: number;
}

export const EVALUATION_METRICS: Record<string, EvaluationMetricConfig> = {
  completion_rate: {
    label: 'Completion Rate',
    shortLabel: 'Completion',
    description: 'Fraction of agents that completed the task without quitting',
    goodThreshold: 0.6,
  },
  issue_detection_rate: {
    label: 'Issue Detection',
    shortLabel: 'Detection',
    description: 'Unique issues found per step taken',
    goodThreshold: 0.1,
  },
  behavioral_diversity: {
    label: 'Behavioral Diversity',
    shortLabel: 'Diversity',
    description: 'How differently each persona behaved (0 = identical, 1 = unique)',
    goodThreshold: 0.3,
  },
  metric_consistency: {
    label: 'Metric Consistency',
    shortLabel: 'Consistency',
    description: 'Correlation between emotional metrics and actual page quality',
    goodThreshold: 0.4,
  },
  persona_distinctiveness: {
    label: 'Persona Distinctiveness',
    shortLabel: 'Distinct.',
    description: 'How different the issue profiles are between personas',
    goodThreshold: 0.3,
  },
} as const;

export function getEvalMetricColor(value: number, goodThreshold: number): { text: string; bg: string } {
  if (value >= goodThreshold) return { text: 'text-success', bg: 'bg-success' };
  if (value >= goodThreshold * 0.5) return { text: 'text-warning', bg: 'bg-warning' };
  return { text: 'text-danger', bg: 'bg-danger' };
}

// ============================================
// Utility Functions
// ============================================

/**
 * Get the appropriate threshold level for a metric value
 */
export function getMetricLevel(value: number): 'low' | 'medium' | 'high' {
  if (value <= METRIC_THRESHOLDS.low.max) return 'low';
  if (value <= METRIC_THRESHOLDS.medium.max) return 'medium';
  return 'high';
}

/**
 * Get styling for a metric value based on its level
 */
export function getMetricStyle(value: number): { color: string; bg: string } {
  const level = getMetricLevel(value);
  return {
    color: METRIC_THRESHOLDS[level].color,
    bg: METRIC_THRESHOLDS[level].bg,
  };
}
