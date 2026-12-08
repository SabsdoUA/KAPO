import { useLayoutEffect, type RefObject } from 'react';
import { flushSync } from 'react-dom';

/*
 * Small motion helpers shared by the shell. Every helper applies the change
 * first and lets the animation follow it, so nothing waits on an animation.
 */

export function reducedMotion() {
  return (
    typeof window !== 'undefined' &&
    window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  );
}

type ViewTransitionLike = {
  ready: Promise<void>;
  finished: Promise<void>;
  skipTransition: () => void;
};
type TransitionDocument = Document & {
  startViewTransition?: (update: () => void) => ViewTransitionLike;
};

let themeTransition: ViewTransitionLike | null = null;
let themeRequest = 0;
let themeIconTimer: ReturnType<typeof setTimeout> | undefined;

/* The circular reveal costs a full-page snapshot. Skip it where that is
   likely to stutter: reduced motion, a hidden tab, data saving or devices
   that report little memory. */
function canRevealTheme(doc: TransitionDocument) {
  if (!doc.startViewTransition || reducedMotion() || doc.hidden) return false;
  const device = navigator as Navigator & {
    deviceMemory?: number;
    connection?: { saveData?: boolean };
  };
  if (device.connection?.saveData) return false;
  return !(device.deviceMemory !== undefined && device.deviceMemory < 2);
}

/**
 * Switches the theme. `apply` must update React state; it runs inside
 * flushSync so the new palette is in the DOM before the browser takes the
 * "new" snapshot. With View Transitions the new palette is revealed as a
 * circle from `origin` (the pressed toggle); without them it applies at once.
 * A second switch while one is running skips the first animation, so the
 * latest choice is always the one on screen.
 */
export function switchTheme(
  theme: 'light' | 'dark',
  origin: Element | null,
  apply: () => void,
) {
  const doc = document as TransitionDocument;
  const root = doc.documentElement;
  const request = ++themeRequest;
  // A skipped transition still runs its update; only the latest may apply.
  const update = () => {
    if (request !== themeRequest) return;
    flushSync(apply);
    root.dataset.theme = theme;
  };
  themeTransition?.skipTransition();
  themeTransition = null;
  // Lets the sun and moon icons turn with the switch, not on page load.
  clearTimeout(themeIconTimer);
  root.dataset.themeSwitch = '';
  themeIconTimer = setTimeout(() => delete root.dataset.themeSwitch, 300);
  if (!canRevealTheme(doc) || root.dataset.theme === theme) {
    update();
    return;
  }
  const box = origin?.getBoundingClientRect();
  const x = box ? box.left + box.width / 2 : innerWidth / 2;
  const y = box ? box.top + box.height / 2 : innerHeight / 2;
  const radius = Math.hypot(
    Math.max(x, innerWidth - x),
    Math.max(y, innerHeight - y),
  );
  root.dataset.themeReveal = '';
  let transition: ViewTransitionLike;
  try {
    transition = doc.startViewTransition!(update);
  } catch {
    delete root.dataset.themeReveal;
    update();
    return;
  }
  themeTransition = transition;
  transition.ready
    .then(() => {
      if (themeTransition !== transition) return;
      root.animate(
        {
          clipPath: [
            `circle(0px at ${x}px ${y}px)`,
            `circle(${radius}px at ${x}px ${y}px)`,
          ],
        },
        {
          duration: 250,
          easing: 'cubic-bezier(0.2, 0, 0, 1)',
          pseudoElement: '::view-transition-new(root)',
        },
      );
    })
    .catch(() => undefined);
  transition.finished
    .catch(() => undefined)
    .finally(() => {
      if (themeTransition === transition) {
        themeTransition = null;
        delete root.dataset.themeReveal;
      }
    });
}

let languageTimer: ReturnType<typeof setTimeout> | undefined;

/**
 * Marks the document for a short crossfade on translated labels. The text is
 * already in the new language; CSS fades it in from partial opacity, so it
 * stays readable. Rapid switches restart the fade instead of stacking.
 */
export function markLanguageSwap() {
  const root = document.documentElement;
  clearTimeout(languageTimer);
  delete root.dataset.langSwap;
  if (reducedMotion()) return;
  // Restart the CSS animation on elements that are still animating.
  void root.offsetWidth;
  root.dataset.langSwap = '';
  languageTimer = setTimeout(() => delete root.dataset.langSwap, 220);
}

/**
 * Positions the sliding marker of a segmented control under its pressed
 * button. The marker is the group's ::before; it reads --marker-x/-w/-h/-y.
 * `data-marker` is set after the first measurement, so the first paint does
 * not animate and the pressed button keeps its own background until then.
 */
export function useSegmentMarker(
  group: RefObject<HTMLElement | null>,
  active: unknown,
) {
  useLayoutEffect(() => {
    const node = group.current;
    if (!node) return;
    function place() {
      const target = node!.querySelector<HTMLElement>('[aria-pressed="true"]');
      if (!target) {
        delete node!.dataset.marker;
        return;
      }
      node!.style.setProperty('--marker-x', target.offsetLeft + 'px');
      node!.style.setProperty('--marker-y', target.offsetTop + 'px');
      node!.style.setProperty('--marker-w', target.offsetWidth + 'px');
      node!.style.setProperty('--marker-h', target.offsetHeight + 'px');
      node!.dataset.marker = '';
    }
    place();
    const observer =
      typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(place);
    observer?.observe(node);
    for (const child of node.children) observer?.observe(child);
    return () => observer?.disconnect();
  }, [group, active]);
}
