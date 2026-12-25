'use client';
import {useEffect, useRef} from 'react';

/**
 * Decorative falling snow, scoped to the element this canvas fills (its nearest
 * positioned ancestor). Canvas + requestAnimationFrame only — no libraries.
 *
 * The home page's Content-Security-Policy forbids inline styles, so this sets no
 * `style` attribute: the canvas bitmap size is set through the width/height
 * properties, and placement is done with the `absolute inset-0` utility classes.
 * It honours prefers-reduced-motion (renders nothing), does not block clicks or
 * scrolling (pointer-events: none), stays sharp on high-DPR screens, resizes with
 * the section, recycles flakes at the top, and pauses when off-screen or the tab
 * is hidden.
 */

// ---- Tunable settings -------------------------------------------------------
const SETTINGS = {
  countDesktop: 80, // flakes on a wide viewport
  countMobile: 35, // flakes at or below mobileMaxWidth
  mobileMaxWidth: 640, // px
  minRadius: 1, // px (CSS pixels)
  maxRadius: 4,
  minOpacity: 0.3,
  maxOpacity: 0.9,
  minFallSpeed: 12, // px per second
  maxFallSpeed: 42,
  driftAmplitude: 14, // px, peak side-to-side sway
  driftFrequency: 0.5, // sways per second
  color: '150, 170, 195', // pale blue-grey RGB, visible on a light background
};
// -----------------------------------------------------------------------------

type Flake = {x: number; y: number; r: number; o: number; vy: number; amp: number; freq: number; phase: number};

const rand = (min: number, max: number) => min + Math.random() * (max - min);

/**
 * @param color RGB triplet, e.g. '255, 255, 255' for white on a dark section.
 * @param bold  Raise the opacity floor so flakes read brighter and more present.
 */
export function Snow({color = SETTINGS.color, bold = false}: {color?: string; bold?: boolean} = {}) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const minOpacity = bold ? 0.55 : SETTINGS.minOpacity;
    const maxOpacity = bold ? 1 : SETTINGS.maxOpacity;
    // matchMedia is absent under jsdom; treat that as "no preference" and let the ctx guard below bail.
    const reduce = typeof window.matchMedia === 'function' ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
    if (reduce?.matches) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return; // jsdom (and any context-less environment) stops here — nothing animates in tests

    let width = 0;
    let height = 0;
    let flakes: Flake[] = [];
    let raf = 0;
    let last = 0;
    let running = false;
    let onScreen = true;

    const count = () => (window.innerWidth <= SETTINGS.mobileMaxWidth ? SETTINGS.countMobile : SETTINGS.countDesktop);

    const makeFlake = (fromTop: boolean): Flake => ({
      x: rand(0, Math.max(width, 1)),
      y: fromTop ? rand(-20, -2) : rand(0, Math.max(height, 1)),
      r: rand(SETTINGS.minRadius, SETTINGS.maxRadius),
      o: rand(minOpacity, maxOpacity),
      vy: rand(SETTINGS.minFallSpeed, SETTINGS.maxFallSpeed),
      amp: rand(SETTINGS.driftAmplitude * 0.3, SETTINGS.driftAmplitude),
      freq: rand(SETTINGS.driftFrequency * 0.6, SETTINGS.driftFrequency * 1.4),
      phase: rand(0, Math.PI * 2),
    });

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2); // 2 is sharp enough; caps fill cost
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      canvas.width = Math.max(1, Math.round(width * dpr));
      canvas.height = Math.max(1, Math.round(height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); // draw in CSS pixels, sharp on retina
      const target = count();
      if (flakes.length < target) while (flakes.length < target) flakes.push(makeFlake(false));
      else if (flakes.length > target) flakes.length = target;
    };

    const draw = (dt: number) => {
      ctx.clearRect(0, 0, width, height);
      for (const f of flakes) {
        f.y += f.vy * dt;
        f.phase += f.freq * dt * Math.PI * 2;
        if (f.y - f.r > height) {
          Object.assign(f, makeFlake(true));
          continue;
        }
        ctx.beginPath();
        ctx.arc(f.x + Math.sin(f.phase) * f.amp, f.y, f.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${color}, ${f.o})`;
        ctx.fill();
      }
    };

    const frame = (t: number) => {
      if (!running) return;
      const dt = last ? Math.min((t - last) / 1000, 0.05) : 0; // clamp so a backgrounded tab does not jump
      last = t;
      draw(dt);
      raf = requestAnimationFrame(frame);
    };

    const sync = () => {
      const shouldRun = onScreen && document.visibilityState !== 'hidden';
      if (shouldRun && !running) {
        running = true;
        last = 0;
        raf = requestAnimationFrame(frame);
      } else if (!shouldRun && running) {
        running = false;
        if (raf) cancelAnimationFrame(raf);
        raf = 0;
      }
    };

    resize();

    // Pause when scrolled out of view (if the browser supports it).
    let io: IntersectionObserver | null = null;
    if (typeof IntersectionObserver === 'function') {
      io = new IntersectionObserver((entries) => {
        onScreen = entries[0]?.isIntersecting ?? true;
        sync();
      });
      io.observe(canvas);
    }

    // Resize with the section (if supported).
    let ro: ResizeObserver | null = null;
    if (typeof ResizeObserver === 'function') {
      ro = new ResizeObserver(() => resize());
      ro.observe(canvas);
    }

    const onVisibility = () => sync();
    document.addEventListener('visibilitychange', onVisibility);

    sync();

    return () => {
      running = false;
      if (raf) cancelAnimationFrame(raf);
      io?.disconnect();
      ro?.disconnect();
      document.removeEventListener('visibilitychange', onVisibility);
    };
  }, [color, bold]);

  return <canvas ref={ref} aria-hidden="true" className="pointer-events-none absolute inset-0 size-full" />;
}
