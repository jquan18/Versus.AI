import { createClient } from '@/lib/supabase/server';
import HistoryClient from './HistoryClient';

// Always fetch fresh data on every request
export const dynamic = 'force-dynamic';

export default async function HistoryPage() {
  const supabase = await createClient();

  const { data: testRuns, error } = await supabase
    .from('test_runs')
    .select('*')
    .order('created_at', { ascending: false })
    .limit(50);

  return <HistoryClient testRuns={testRuns ?? []} error={error?.message ?? null} />;
}
