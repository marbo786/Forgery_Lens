'use client';

import { useState, type ComponentType } from 'react';
import type { ResultsData } from '@/lib/results';

export function ChartExplorer({ data }: { data: ResultsData }) {
  const [Charts, setCharts] = useState<ComponentType<{ data: ResultsData }> | null>(null);
  const [status, setStatus] = useState<'idle' | 'loading' | 'failed'>('idle');

  async function open() {
    setStatus('loading');
    try {
      const { default: View } = await import('@/components/results-charts');
      setCharts(() => View);
      setStatus('idle');
    } catch {
      setStatus('failed');
    }
  }

  return <div className="chart-explorer">
    <button type="button" className="control control-outline" aria-expanded={!!Charts}
      aria-controls="interactive-charts" aria-disabled={status === 'loading'}
      onClick={() => {
        if (Charts) setCharts(null);
        else if (status !== 'loading') void open();
      }}>
      {Charts ? 'Close interactive charts' : status === 'failed' ? 'Retry interactive charts' : 'Explore interactive charts'}
    </button>
    <div id="interactive-charts" role={Charts ? undefined : 'status'}>
      {Charts && <Charts data={data} />}
      {status === 'loading' && <p>Loading interactive charts…</p>}
      {status === 'failed' && <p>The chart controls could not load. The saved results are available above.</p>}
    </div>
  </div>;
}
