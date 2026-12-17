import { PagePending } from '../../components/primitives';
import { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import type { SavedSearch, SavedSearchPage } from '../../app/api/generated';
import { request } from '../searches/SaveSearchButton';

export function SearchAlerts({ sk, owner }: { sk: boolean; owner: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [cursor, setCursor] = useState<string | null>(null);
  const client = useQueryClient();
  const list = useQuery({
    queryKey: ['saved-searches', 'settings', owner, cursor],
    enabled: open,
    queryFn: () =>
      request<SavedSearchPage>(
        'saved-searches' +
          (cursor ? '?cursor=' + encodeURIComponent(cursor) : ''),
      ),
  });
  const change = useMutation({
    mutationFn: (search: SavedSearch) =>
      request(
        'saved-searches/' + search.id,
        'PATCH',
        { state: search.state === 'active' ? 'paused' : 'active' },
        { 'If-Match': String(search.version) },
      ),
    onSettled: () =>
      Promise.all(
        ['saved-searches', 'match-inbox'].map((key) =>
          client.invalidateQueries({ queryKey: [key] }),
        ),
      ),
  });
  const title = sk ? 'Uložené vyhľadávania' : 'Saved searches';
  return (
    <>
      <button
        className="button settings-action"
        onClick={() => {
          setOpen(true);
          dialog.current?.showModal();
        }}
      >
        {title}
      </button>
      <dialog
        ref={dialog}
        className="settings-card search-alerts"
        aria-labelledby="search-alerts-title"
        onClose={() => {
          setOpen(false);
          setCursor(null);
          change.reset();
        }}
      >
        <h2 id="search-alerts-title">{title}</h2>
        <p>
          {sk
            ? 'Pozastav sledovanie bez odstránenia vyhľadávania.'
            : 'Pause alerts without deleting a search.'}
        </p>
        {list.isError && (
          <button className="button" onClick={() => void list.refetch()}>
            {sk ? 'Skúsiť znova' : 'Retry loading searches'}
          </button>
        )}
        {list.isLoading && (
          <PagePending>{sk ? 'Načítavam…' : 'Loading…'}</PagePending>
        )}
        {list.data?.items.length === 0 && (
          <p>{sk ? 'Žiadne uložené vyhľadávania.' : 'No saved searches.'}</p>
        )}
        {list.data?.items.map((search) => (
          <div key={search.id} className="settings-row">
            <strong>
              {search.criteria.query ||
                search.image_term ||
                (sk ? 'Vyhľadávanie' : 'Search')}
            </strong>
            <button
              className="button settings-action"
              disabled={change.isPending}
              onClick={() => change.mutate(search)}
            >
              {search.state === 'active'
                ? sk
                  ? 'Pozastaviť'
                  : 'Pause'
                : sk
                  ? 'Obnoviť'
                  : 'Resume'}
            </button>
          </div>
        ))}
        {change.isError && (
          <p role="alert">
            {sk
              ? 'Zmena zlyhala. Skús to znova.'
              : 'Change failed. Please try again.'}
          </p>
        )}
        <div className="settings-row settings-links">
          <button
            className="button settings-action"
            onClick={() => dialog.current?.close()}
          >
            {sk ? 'Zavrieť' : 'Close'}
          </button>
          <Link className="button settings-action" to="/saved-searches/alerts">
            {sk ? 'Upraviť vyhľadávania' : 'Edit searches'}
          </Link>
          {cursor && (
            <button className="button" onClick={() => setCursor(null)}>
              {sk ? 'Na začiatok' : 'First page'}
            </button>
          )}
          {list.data?.next_cursor && (
            <button
              className="button"
              onClick={() => setCursor(list.data!.next_cursor)}
            >
              {sk ? 'Ďalej' : 'Next'}
            </button>
          )}
        </div>
      </dialog>
    </>
  );
}
