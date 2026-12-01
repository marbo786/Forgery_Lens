'use client';

import { useEffect, useRef, useState } from 'react';
import { CircleHelp, ArrowDownRight } from 'lucide-react';
import { decisionLabels, percent, type Analysis } from '@/lib/receipt-client';
import specimen from '../../specimens/specimen.json';
import paper from '@/data/hero-receipt.json';

export type SavedEvidence = Pick<Analysis, 'decision' | 'calibrated_probability' | 'confidence' | 'top_tile' | 'tiles'>;
const edit = specimen.edit_region;
const width = paper.width;
const height = paper.height;

function heroMotion(gsap: typeof import('gsap').gsap, section: HTMLElement) {
  const media = gsap.matchMedia();
  media.add('(prefers-reduced-motion: no-preference)', () => {
    const scroll = gsap.timeline({ scrollTrigger: { trigger: section, start: 'top top', end: 'bottom top', scrub: true } });
    scroll.to('.hero-start', { xPercent: -8 }, 0).to('.hero-end h1, .hero-end .hero-word', { xPercent: 8 }, 0)
      .to('.hero-sheet', { rotation: 0, scale: 1.05 }, 0).fromTo('.hero-tiles', {opacity: 0}, {opacity: .4}, 0);
  });
  media.add('(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)', () => {
    const move = (e: PointerEvent) => {
      const r = section.getBoundingClientRect();
      gsap.to('.hero-art', { x: ((e.clientX-r.left)/r.width-.5)*12, duration: .3, overwrite: true });
    };
    section.addEventListener('pointermove', move);
    return () => { section.removeEventListener('pointermove', move); gsap.killTweensOf(section.querySelector('.hero-art')); };
  });
}

export function EvidenceSpecimen({ evidence }: { evidence: Record<'edited' | 'original', SavedEvidence> }) {
  const root = useRef<HTMLElement>(null);
  const [split, setSplit] = useState(100);
  const result = split ? evidence.edited : evidence.original;
  const tile = result.top_tile;
  const misses = tile.x >= edit.x + edit.width || edit.x >= tile.x + tile.width ||
    tile.y >= edit.y + edit.height || edit.y >= tile.y + tile.height;

  // The intro animation is CSS (hero.css) so it plays from the first paint. GSAP only drives the scroll and
  // pointer effects, which need no JavaScript before the page is interactive, so it loads lazily.
  useEffect(() => {
    const section = root.current;
    if (!section) return;
    let active = true;
    let revert: (() => void) | undefined;
    void Promise.all([import('gsap'), import('gsap/ScrollTrigger')]).then(([{ gsap }, { ScrollTrigger }]) => {
      if (!active) return;
      gsap.registerPlugin(ScrollTrigger);
      const context = gsap.context(() => heroMotion(gsap, section), section);
      revert = () => context.revert();
    }).catch(() => {});
    return () => { active = false; revert?.(); };
  }, []);


  return <section ref={root} className="study-hero" aria-label="ForgeryLens introduction">
    <div className="hero-grid" aria-hidden="true" />
    <h1 className="sr-only">ForgeryLens</h1>
    <span className="hero-start hero-word" aria-hidden="true">Forgery</span>
    <p className="hero-intro">Explore how a frozen model reads a fictional receipt, tile by tile.</p>
    <div className="hero-art"><svg className="hero-sheet" viewBox="0 0 336 480" role="img" aria-label="Fictional receipt comparison with ground truth and model tile">
      <defs>
        <clipPath id="edited-area"><rect width={width*split/100} height={height}/></clipPath>
        <clipPath id="lens-circle"><circle cx="115" cy="201" r="60"/></clipPath>
        <g id="paper-art" fontFamily="Arial, sans-serif" fill="#252522">
          <rect width={width} height={height} fill="#e3e2de"/>
          <text x="42" y="55" fontSize="30">PAPER TRAIL</text><text x="42" y="81" fontSize="14">FICTIONAL RESEARCH SPECIMEN</text>
          <path d="M42 100.5h253 M42 411.5h253" stroke="currentColor" color="#252522"/>
          {paper.rows.map(([label,amount,y])=><text key={y} x="42" y={y} fontSize="16">{label}<tspan x="229">{amount}</tspan></text>)}
          <text x="42" y="444" fontSize="14">DEMO / NO TRANSACTION</text>
          <g clipPath="url(#edited-area)"><rect x={edit.x*width} y={edit.y*height} width={edit.width*width} height={edit.height*height} fill="white"/>
            <text x="229" y={paper.rows[4][2]} fontSize="16">{paper.replacement}</text>
            <rect x={edit.x*width} y={edit.y*height} width={edit.width*width} height={edit.height*height} fill="none" stroke="#242420" strokeWidth="3" strokeDasharray="5 4"/></g>
        </g>
      </defs>
      <use href="#paper-art"/>
      <g className="hero-tiles" fill="none" stroke="#373730">{result.tiles?.map(t=><rect key={t.x+'-'+t.y} x={t.x*width} y={t.y*height} width={t.width*width} height={t.height*height}/>)}</g>
      {[6,2].map(stroke=><rect key={stroke} x={tile.x*width} y={tile.y*height} width={tile.width*width} height={tile.height*height} fill="none" stroke={stroke===6?'#242420':'#c5f84c'} strokeWidth={stroke}/>)}
      <g className="lens-sweep"><g clipPath="url(#lens-circle)"><use href="#paper-art" transform="translate(115 201) scale(1.6) translate(-115 -201)"/></g>
        <circle cx="115" cy="201" r="61" fill="none" stroke="#252522" strokeWidth="9"/><circle cx="115" cy="201" r="65" fill="none" stroke="#bdbdb6" strokeWidth="2"/></g>
    </svg></div>
    <div className="hero-end"><span className="hero-word" aria-hidden="true">Lens</span><p>A receipt forensics research study</p><a className="control control-primary" href="#demo">Open the studio <ArrowDownRight aria-hidden="true"/></a></div>
    <div className="hero-hud"><strong>Saved model output</strong><p><CircleHelp size={16}/> {decisionLabels[result.decision]} · {percent(result.calibrated_probability)} edit probability</p>
      <label>Original <input type="range" min="0" max="100" value={split} aria-label="Compare original and edited receipt" aria-valuetext={split+'% edited visible'} onChange={e=>setSplit(e.target.valueAsNumber)}/> Edited</label>
      <small>Dashed = ground truth · Solid = model’s top tile.<br/>{misses?'The highlight misses this edit.':'The highlight overlaps this edit.'}</small></div>
  </section>;
}
