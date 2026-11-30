'use client';

import { useEffect, useRef } from 'react';
import { steps } from '@/lib/pipeline-steps';
import receipt from './assets/receipt-hero.webp';
import samples from '@/data/sample-results.json';
import { CircleHelp } from 'lucide-react';
import { percent, decisionLabels, type Decision } from '@/lib/receipt-client';
import '../app/method.css';

const result = samples.edited.result;

export default function Pipeline() {
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const rows = Array.from(list.current!.querySelectorAll('details'));
    const desktop = matchMedia('(min-width: 48rem) and (hover: hover)');
    let frame = 0;
    function followScroll() {
      if (!desktop.matches || frame || list.current?.contains(document.activeElement)) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const line = window.innerHeight * .45;
        const row = rows.find(el => {
          const box = el.getBoundingClientRect();
          return box.top <= line && box.bottom >= line;
        });
        if (row) row.open = true;
      });
    }
    window.addEventListener('scroll', followScroll, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', followScroll);
    };
  }, []);

  return <div ref={list}>{steps.map(({ title, text }, index) => (
    <details className="method-row" name="receipt-method" key={title} open={index === 0}
      onPointerEnter={e => { if (e.pointerType === 'mouse' && matchMedia('(min-width: 48rem)').matches) e.currentTarget.open = true; }}>
      <summary onFocus={e => { if (matchMedia('(min-width: 48rem)').matches) e.currentTarget.parentElement!.setAttribute('open',''); }}
        onClick={e => { if (matchMedia('(min-width: 48rem)').matches) { e.preventDefault(); e.currentTarget.parentElement!.setAttribute('open',''); } }}>
        {title}<span aria-hidden="true" className="method-indicator"/>
      </summary>
      <div className="method-detail">
        <div className="method-image" aria-hidden="true">
          <img src={receipt.src} alt="" width={receipt.width} height={receipt.height}/>
          {(title === 'Tile' || title === 'Score') && <svg viewBox="0 0 1 1" preserveAspectRatio="none">
            {(title === 'Tile' ? result.tiles : [result.top_tile]).map(tile => <rect key={tile.x+'-'+tile.y}
              x={tile.x} y={tile.y} width={tile.width} height={tile.height} fill="none" stroke="black" vectorEffect="non-scaling-stroke"/>)}
          </svg>}
        </div>
        <p>{text}
          {title === 'Calibrate' && <small>Saved model output · {percent(result.calibrated_probability)} estimated edit probability</small>}
          {title === 'Decide' && <small><CircleHelp size={16}/> Saved model output · {decisionLabels[result.decision as Decision]}</small>}
        </p>
      </div>
    </details>
  ))}</div>;
}
