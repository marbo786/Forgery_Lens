'use client';

import { useEffect, useRef, useState } from 'react';

const links = [['demo', 'Studio'], ['method', 'Method'], ['results', 'Results'], ['limits', 'Limits']] as const;
const repository = 'https://github.com/marbo786/Forgery_Lens';

export function ActiveNavigation() {
  const header = useRef<HTMLElement>(null);
  const menu = useRef<HTMLDialogElement>(null);
  const [current, setCurrent] = useState<string>();
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let frame = 0;
    const desktop = matchMedia('(min-width: 48rem)');
    function update() {
      frame = 0;
      const edge = header.current?.getBoundingClientRect().bottom ?? 0;
      let active;
      for (const section of document.querySelectorAll('main section[id]')) {
        if (section.getBoundingClientRect().top <= edge + 28) active = section.id;
      }
      setCurrent(active);
      setScrolled(window.scrollY > 8);
      if (desktop.matches && menu.current?.open) menu.current.close();
    }
    function schedule() {
      if (!frame) frame = requestAnimationFrame(update);
    }
    const observer = new ResizeObserver(schedule);
    observer.observe(document.body);
    window.addEventListener('scroll', schedule, { passive: true });
    desktop.addEventListener('change', schedule);
    update();
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener('scroll', schedule);
      desktop.removeEventListener('change', schedule);
    };
  }, []);

  function sectionLinks(inDialog = false) {
    return links.map(([id, label]) => (
      <a key={id} href={'#' + id} aria-current={current === id ? 'location' : undefined}
        onClick={inDialog ? () => menu.current?.close() : undefined}>{label}</a>
    ));
  }

  return (
    <header className="site-header" ref={header} data-scroll-header data-scrolled={scrolled}>
      <p className="research-strip">Research prototype. The demo model performs near chance. Do not use for real reimbursement or fraud decisions.</p>
      <div className="header-inner">
        <nav className="desktop-links" aria-label="Main navigation">{sectionLinks()}</nav>
        <button className="menu-trigger" aria-haspopup="dialog" aria-controls="site-menu" aria-expanded={open}
          onClick={() => { menu.current?.showModal(); setOpen(true); }}>Menu</button>
        <a className="site-wordmark" href="#main">ForgeryLens</a>
        <a className="repository-link" href={repository}>GitHub <span aria-hidden="true">↗</span></a>
      </div>
      <dialog id="site-menu" className="mobile-menu" ref={menu} aria-label="Site menu" data-lenis-prevent onClose={() => setOpen(false)}>
        {/* autofocus inside a modal <dialog> sets where focus lands when showModal() opens it (HTML spec guidance). */}
        {/* eslint-disable-next-line jsx-a11y/no-autofocus */}
        <button type="button" autoFocus onClick={() => menu.current?.close()}>Close menu</button>
        <nav aria-label="Mobile navigation">{sectionLinks(true)}</nav>
      </dialog>
    </header>
  );
}
