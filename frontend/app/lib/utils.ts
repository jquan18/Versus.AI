// ============================================
// Shared Utility Functions
// ============================================

/**
 * Normalize a URL for consistent agent key matching.
 * Strips trailing slashes only — keeps protocol for accurate key matching.
 */
export function normalizeUrl(url: string): string {
    return url.replace(/\/+$/, '');
}

/**
 * Format elapsed seconds as MM:SS display string.
 */
export function formatElapsed(seconds: number): string {
    const m = Math.floor(seconds / 60);
    const s = seconds % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}
