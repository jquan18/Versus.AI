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
// Archetype Styling
// ============================================

export interface ArchetypeStyle {
  bg: string;
  text: string;
  border: string;
}

export const ARCHETYPE_COLORS: Record<string, ArchetypeStyle> = {
  accessibility_focused: { 
    bg: 'bg-purple-100', 
    text: 'text-purple-800', 
    border: 'border-purple-300' 
  },
  speed_focused: { 
    bg: 'bg-blue-100', 
    text: 'text-blue-800', 
    border: 'border-blue-300' 
  },
  security_focused: { 
    bg: 'bg-green-100', 
    text: 'text-green-800', 
    border: 'border-green-300' 
  },
  custom: { 
    bg: 'bg-gray-100', 
    text: 'text-gray-800', 
    border: 'border-gray-300' 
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
    color: 'text-green-500', 
    bg: 'bg-green-500' 
  },
  medium: { 
    max: 6, 
    color: 'text-yellow-500', 
    bg: 'bg-yellow-500' 
  },
  high: { 
    max: 10, 
    color: 'text-red-500', 
    bg: 'bg-red-500' 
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
  if (value >= goodThreshold) return { text: 'text-emerald-400', bg: 'bg-emerald-500' };
  if (value >= goodThreshold * 0.5) return { text: 'text-yellow-400', bg: 'bg-yellow-500' };
  return { text: 'text-red-400', bg: 'bg-red-500' };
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
