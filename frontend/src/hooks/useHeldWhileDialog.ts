import { useEffect, useLayoutEffect, useState, type RefObject } from 'react';

const MARKER = '[data-todo-modal-open]';

// Whether something opened from an entry (a dialog, a question, a slot menu,
// the spool picker) is up inside `root`.
export const dialogInside = (root: RefObject<Element | null>) => !!root.current?.querySelector(MARKER);

// The data a To do list shows. A refetch that changes or removes the entry
// that owns an open dialog would unmount the dialog with it, half filled in:
// while a `data-todo-modal-open` marker is inside `root`, the list keeps the
// data it had, and takes the latest once the marker is gone. Only markers
// inside this list's own root count, so another list on the page neither
// holds this one back nor is held by it. `active` is false while the root is
// not on the page (a closed panel): nothing is held then.
export function useHeldWhileDialog<T>(data: T, root: RefObject<Element | null>, active = true): T {
  const [shown, setShown] = useState(data);
  useLayoutEffect(() => {
    if (data !== shown && (!active || !dialogInside(root))) setShown(data);
  }, [data, shown, root, active]);
  const waiting = data !== shown;
  useEffect(() => {
    if (!waiting) return;
    const element = root.current;
    // Nothing to watch, or the dialog went between the render and now.
    if (!active || !element || !dialogInside(root)) {
      setShown(data);
      return;
    }
    const observer = new MutationObserver(() => {
      if (!dialogInside(root)) setShown(data);
    });
    observer.observe(element, { subtree: true, childList: true, attributes: true, attributeFilter: ['data-todo-modal-open'] });
    return () => observer.disconnect();
  }, [waiting, data, root, active]);
  return shown;
}
