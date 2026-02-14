'use client';

import { useEffect } from 'react';
import { useSearchParams } from 'next/navigation';

export default function AuthCallbackClient() {
  const searchParams = useSearchParams();

  useEffect(() => {
    const token = searchParams.get('token');

    if (token) {
      // Store JWT as cookie on localhost domain
      document.cookie = `versus_token=${token}; path=/; max-age=${7 * 24 * 3600}; samesite=lax`;
    }

    // Redirect to projects page (will show login if needed)
    window.location.href = '/projects';
  }, [searchParams]);

  return (
    <div className="min-h-screen bg-gray-950 flex items-center justify-center">
      <div className="text-gray-400">Signing in...</div>
    </div>
  );
}
