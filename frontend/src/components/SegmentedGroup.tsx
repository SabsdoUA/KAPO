import { useRef, type ComponentProps } from 'react';
import { useSegmentMarker } from '../app/motion';

/**
 * A role="group" of aria-pressed buttons whose selection slides between
 * options (the group's ::before, see motion.css). `active` is the selected
 * value; the marker moves when it changes.
 */
export function SegmentedGroup({
  active,
  ...props
}: ComponentProps<'div'> & { active: unknown }) {
  const group = useRef<HTMLDivElement>(null);
  useSegmentMarker(group, active);
  return <div ref={group} role="group" {...props} />;
}
