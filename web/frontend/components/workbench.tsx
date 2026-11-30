import type { ReactNode } from 'react';
import { ActiveNavigation } from '@/components/active-navigation';
import { StaticResults } from '@/components/static-results';
import { ChartExplorer } from '@/components/chart-explorer';
import { DemoLoader } from '@/components/demo-loader';
import { ModelLimits, studyLinks } from '@/components/model-limits';
import Pipeline from '@/components/pipeline';
import type { ResultsData } from '@/lib/results';

import '../app/limits.css';

export function Workbench({ evidence, data }: { evidence: ReactNode; data: ResultsData }) {
  return (
    <div className="preview workbench">
      <a className="skip-link" href="#main">Skip to main content</a>
      <ActiveNavigation />
      <main className="wrap workbench-main" id="main" tabIndex={-1}>
        {evidence}
        <section id="method" className="method-band" aria-labelledby="method-heading">
          <h2 id="method-heading" data-scroll-heading tabIndex={-1}>How it works</h2>
          <Pipeline />
        </section>
        <section className="work-section" id="demo" aria-labelledby="demo-heading">
          <div className="studio-heading"><span className="studio-lens" aria-hidden="true"><svg viewBox="0 0 336 480"><use href="#paper-art"/></svg></span><div><h2 id="demo-heading" data-scroll-heading tabIndex={-1}>Inspect a receipt</h2><p>Inspect the model’s highest-scoring tile or preview your own image.</p></div></div>
          <DemoLoader />
        </section>
        <section className="work-section" id="results" aria-labelledby="results-heading">
          <div className="section-heading"><h2 id="results-heading" data-scroll-heading tabIndex={-1}>Research results</h2><p>See how the detector ranked edits across receipt sources, and how image stress affected performance.</p></div>
          <StaticResults data={data} />
          <ChartExplorer />
        </section>
        <section className="limits-band" id="limits" aria-labelledby="limits-heading">
          <div className="limits-intro">
            <h2 id="limits-heading" data-scroll-heading tabIndex={-1}>Limits</h2>
            <p>The detector ranks edits close to chance. These results show where it missed its targets and what that means for receipt review.</p>
          </div>
          <ModelLimits data={data} />
        </section>
      </main>
      <footer className="study-footer">
        <div className="footer-inner">
          <nav aria-label="Study resources">
            <a href={studyLinks.repository}>Repository</a>
            <a href={studyLinks.report}>Course report (PDF)</a>
            <a href={studyLinks.modelCard}>Model card</a>
          </nav>
          <p className="footer-wordmark">ForgeryLens</p>
          <div className="footer-notes">
            <p>AI341 Deep Neural Networks</p>
            <p>Evaluation uses research datasets. The sample receipts in the Studio are fictional.</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
