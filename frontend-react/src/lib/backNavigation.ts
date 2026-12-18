type BackHandler = () => boolean;
type BackHandlerEntry = {
  handler: BackHandler;
  canHandle: boolean;
};

const backHandlers: BackHandlerEntry[] = [];
const subscribers = new Set<() => void>();

function notifySubscribers(): void {
  subscribers.forEach((subscriber) => subscriber());
}

export function registerBackHandler(
  handler: BackHandler,
  canHandle: boolean,
): () => void {
  const entry = { handler, canHandle };
  backHandlers.push(entry);
  notifySubscribers();
  return () => {
    const index = backHandlers.lastIndexOf(entry);
    if (index >= 0) backHandlers.splice(index, 1);
    notifySubscribers();
  };
}

export function runBackHandler(): boolean {
  for (let index = backHandlers.length - 1; index >= 0; index -= 1) {
    const entry = backHandlers[index];
    if (entry?.canHandle && entry.handler()) return true;
  }
  return false;
}

export function hasBackHandler(): boolean {
  return backHandlers.some((entry) => entry.canHandle);
}

export function subscribeBackNavigation(subscriber: () => void): () => void {
  subscribers.add(subscriber);
  return () => subscribers.delete(subscriber);
}
