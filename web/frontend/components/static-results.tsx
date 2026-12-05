import type { ReactNode } from 'react';
import { limitRows, stressConditions, type ResultsData } from '@/lib/results';
import './results-mosaic.css';

const pct = (value: number) => (value * 100).toFixed(2) + '%';

function Tile({ title, note, headings, rows, children }: {
  title: string; note: string; headings: string[]; rows: (string | number)[][]; children: ReactNode;
}) {
  return <article className="result-tile">
    <h3>{title}</h3><p>{note}</p>{children}
    <details><summary>View data table</summary>
      <div className="result-scroll" tabIndex={0} role="region" aria-label={title} data-lenis-prevent>
        <table aria-label={title}><thead><tr>{headings.map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody>{rows.map((row,i) => <tr key={i}><th scope="row">{row[0]}</th>{row.slice(1).map((v,j) => <td key={j}>{v}</td>)}</tr>)}</tbody>
        </table>
      </div>
    </details>
  </article>;
}

function Plot({ points, diagonal = false, x, y }: {
  points: {x:number; y:number; baseline?:boolean}[]; diagonal?:boolean; x:string; y:string;
}) {
  return <figure className="result-plot"><svg viewBox="0 0 280 145" role="img" aria-label={y+' versus '+x+', both axes run from zero to one'}>
    <path d="M24 8v115h244" stroke="currentColor" fill="none"/>
    {diagonal && <path d="M24 123L268 8" stroke="currentColor" strokeDasharray="4 4"/>}
    {points.map((p,i)=><circle key={i} cx={24+244*p.x} cy={123-115*p.y} r={p.baseline?5:3.5} fill={p.baseline?'none':'var(--lime)'} stroke={p.baseline?'var(--on-dark)':'var(--ink)'}/>)}
    <g fill="currentColor" fontSize="10"><text x="8" y="13">1</text><text x="11" y="133">0</text><text x="263" y="136">1</text></g>
  </svg><figcaption>{y} vs. {x}</figcaption></figure>;
}

export function StaticResults({data}:{data:ResultsData}) {
  const bins = [...data.reliability.map(b=>({...b,model:'Detector'})),...data.constant_reliability.map(b=>({...b,model:'Constant prevalence'}))];
  const limits = limitRows(data.limits).map(row=>[row.label,row.observed,row.target,row.outcome]);
  const count = (status:string)=>limits.filter(row=>row[3]===status).length;
  const interval = ([low,high]:number[]) => '['+low.toFixed(4)+', '+high.toFixed(4)+']';
  const signed = (value:number) => (value>0?'+':'')+value.toFixed(4);
  return <>
    <div className="result-mosaic">
      <Tile title="Cohort AUROC" note="Both retrospective cohorts ranked edited receipts close to chance." headings={['Retrospective cohort','Receipts','AUROC','Macro F1','ECE']} rows={data.cohorts.map(r=>[r.name,r.documents,r.auroc.toFixed(4),r.macro_f1,r.ece])}>
        <div className="cohort-bars">{data.cohorts.map(r=><div key={r.name}><p>{r.name}<b>{r.auroc.toFixed(4)}</b></p><div className="score-track"><i style={{width:pct(r.auroc)}}/></div></div>)}<div className="score-axis"><span>0</span><span>0.5 · Chance</span><span>1</span></div></div>
      </Tile>
      <Tile title="Missed targets" note="Frozen study targets across detection, calibration, and compute." headings={['Measure','Observed','Target','Outcome']} rows={limits}>
        <strong className="missed-count">{count('Missed')}</strong><p>{count('Met')} met · {count('N/A')} undefined</p>
      </Tile>
      <Tile title="Reliability" note="Development bins. Filled dots show the detector and rings show constant prevalence. The diagonal marks perfect calibration." headings={['Model','Bin','Receipts','Mean estimate','Observed edits']} rows={bins.map(b=>[b.model,b.bin,b.count,pct(b.mean_probability),pct(b.observed_fraction)])}>
        <Plot diagonal points={bins.map(b=>({x:b.mean_probability,y:b.observed_fraction,baseline:b.model==='Constant prevalence'}))} x="estimated probability" y="Observed edit rate"/>
      </Tile>
      <Tile title="Stress conditions" note={'AUROC on the same '+data.stress_pairs+' development pairs under each condition.'} headings={['Condition','AUROC','Edited recall','False-positive rate']} rows={data.stress.map(r=>[stressConditions[r.id] ?? r.id,r.auroc.toFixed(4),pct(r.recall),pct(r.fpr)])}>
        <div className="stress-bars">{data.stress.map(r=><div key={r.id}><span>{stressConditions[r.id] ?? r.id}</span><div className="score-track"><i style={{width:pct(r.auroc)}}/></div><b>{r.auroc.toFixed(3)}</b></div>)}</div>
      </Tile>
      <Tile title="Risk and coverage" note="Each point represents a saved development threshold. Error is undefined when no receipts are accepted." headings={['Confidence','Coverage','Accepted error','Reviews','Edits','False flags']} rows={data.risk.map(r=>[pct(r.confidence),pct(r.coverage),r.accepted_error===null?'Undefined':pct(r.accepted_error),r.review_count,r.edits_caught,r.false_flags])}>
        <Plot points={data.risk.flatMap(r=>r.accepted_error===null?[]:[{x:r.coverage,y:r.accepted_error}])} x="coverage" y="Accepted error"/>
      </Tile>
      <Tile title="Size vs. latency" note={'Development measurements at a budget of '+data.review_budget+' reviews.'} headings={['Model','Size (MiB)','Median (ms)','p95 (ms)','Recall']} rows={data.pareto.map(r=>[r.id,r.checkpoint_mib.toFixed(2),r.median_ms.toFixed(1),r.p95_ms.toFixed(1),pct(r.recall)])}>
        <div className="cost-list"><b>Checkpoint</b><b>MiB</b><b>p95 ms</b>{data.pareto.map(r=><div key={r.id}><span>{r.id}</span><strong>{r.checkpoint_mib.toFixed(2)}</strong><strong>{r.p95_ms.toFixed(1)}</strong></div>)}</div>
      </Tile>
      <Tile title="External baseline" note="The pretrained TruFor forensic model on the same receipts. It stays at chance in-domain but ranks WildReceipt edits well; its calibrated cutoff still flags almost none of them." headings={['Cohort','Receipts','TruFor AUROC [95% CI]','Residual-42 AUROC','Paired difference [95% CI]','TruFor recall / FPR at cutoff']} rows={data.external_baseline.map(r=>[r.name,r.documents.toLocaleString('en-US'),r.trufor.toFixed(4)+' '+interval(r.trufor_interval),r.residual.toFixed(4),signed(r.delta)+' '+interval(r.delta_interval),pct(r.recall)+' / '+pct(r.fpr)])}>
        <div className="baseline-bars">{data.external_baseline.map(r=><div key={r.name}>
          <p>{r.name}<span>{signed(r.delta)}</span></p>
          <div className="baseline-row"><span>TruFor</span><div className="score-track"><i style={{width:pct(r.trufor)}}/></div><b>{r.trufor.toFixed(4)}</b></div>
          <div className="baseline-row residual"><span>Residual-42</span><div className="score-track"><i style={{width:pct(r.residual)}}/></div><b>{r.residual.toFixed(4)}</b></div>
        </div>)}<p className="baseline-key">AUROC from 0 to 1; the dashed line marks chance (0.5). The figure beside each cohort is TruFor minus residual-42.</p></div>
      </Tile>
      <Tile title="Follow-up: dense detector" note="The same network retrained on mask-guided tiles with a high-pass input, three seeds, locked before the test and WildReceipt splits were scored. It ranks CORD/SROIE edits well but gains little on WildReceipt. The demo still uses residual-42." headings={['Cohort','Receipts','Dense AUROC (mean ± SD, 3 seeds)','Residual-42 AUROC','Seed-42 paired difference [95% CI]','Dense recall / FPR at 5% cutoff']} rows={data.follow_up.map(r=>[r.name,r.documents.toLocaleString('en-US'),r.dense.toFixed(4)+' ± '+r.dense_sd.toFixed(4),r.residual.toFixed(4),signed(r.delta)+' '+interval(r.delta_interval),pct(r.recall)+' / '+pct(r.fpr)])}>
        <div className="baseline-bars">{data.follow_up.map(r=><div key={r.name}>
          <p>{r.name}<span>{signed(r.delta)}</span></p>
          <div className="baseline-row dense"><span>Dense</span><div className="score-track"><i style={{width:pct(r.dense)}}/></div><b>{r.dense.toFixed(4)}</b></div>
          <div className="baseline-row residual"><span>Residual-42</span><div className="score-track"><i style={{width:pct(r.residual)}}/></div><b>{r.residual.toFixed(4)}</b></div>
        </div>)}<p className="baseline-key">AUROC from 0 to 1; the dashed line marks chance (0.5). Dense bars show the mean of three seeds; the figure beside each cohort is the seed-42 dense minus residual-42 difference.</p></div>
      </Tile>
    </div>
    <details className="static-detail"><summary>Data sources</summary><ul className="static-sources">{Object.values(data.sources).map(s=><li key={s.path}><code>{s.path}</code></li>)}</ul><a className="inline-link" href="/data/results.json">Published results JSON</a></details>
  </>;
}
