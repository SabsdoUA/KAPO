const key = 'kapo.new-listing-operation';

export function startNewListing() {
  const operation = crypto.randomUUID();
  sessionStorage.setItem(key, operation);
  return '/sell?new=' + encodeURIComponent(operation);
}

export function pendingNewListing() {
  const operation = sessionStorage.getItem(key);
  return operation ? '/sell?new=' + encodeURIComponent(operation) : '/sell';
}

export function newListingOperation(search: string) {
  const operation = new URLSearchParams(search).get('new');
  return operation === sessionStorage.getItem(key) ? operation : null;
}
