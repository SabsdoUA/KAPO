import { useCallback, useLayoutEffect, useRef, useState } from 'react';
import { accountCsrf } from '../../app/api/accounts';
import type {
  Comparisons,
  SearchHistoryTurn,
  SearchResult,
  SearchSession,
} from '../../app/api/generated';
import type { Locale } from '../../locales';
import { readHistory } from './historyApi';

class SearchError extends Error {
  constructor(
    readonly code: string,
    readonly currentVersion?: number,
    readonly resetAt?: string,
  ) {
    super(code);
  }

  static fromReply(
    reply: {
      code?: string;
      current_version?: number;
      reset_at?: string;
    } | null,
    status?: number,
  ) {
    return new SearchError(
      reply?.code ??
        (status === 504 || status === 408
          ? 'SEARCH_TIMEOUT'
          : 'SEARCH_UNAVAILABLE'),
      reply?.current_version,
      reply?.reset_at,
    );
  }
}

async function post<T>(
  path: string,
  payload: object,
  signal: AbortSignal,
  version?: number,
) {
  const response = await fetch('/api/v1/search/' + path, {
    method: 'POST',
    cache: 'no-store',
    signal,
    headers: {
      'Content-Type': 'application/json',
      'X-CSRF-Token': accountCsrf(),
      ...(version === undefined ? {} : { 'If-Match': String(version) }),
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw SearchError.fromReply(error, response.status);
  }
  return (await response.json()) as T;
}

function uploadTurn(
  path: string,
  form: FormData,
  signal: AbortSignal,
  version: number,
  progress: (value: number | null) => void,
) {
  return new Promise<SearchResult>((resolve, reject) => {
    const upload = new XMLHttpRequest();
    const abort = () => upload.abort();
    signal.addEventListener('abort', abort, { once: true });
    upload.open('POST', '/api/v1/search/' + path);
    upload.responseType = 'json';
    upload.setRequestHeader('X-CSRF-Token', accountCsrf());
    upload.setRequestHeader('If-Match', String(version));
    upload.upload.onprogress = (event) => {
      if (event.lengthComputable)
        progress(Math.floor((event.loaded * 100) / event.total));
    };
    upload.upload.onload = () => progress(null);
    upload.onload = () => {
      if (upload.status === 200 && upload.response) resolve(upload.response);
      else reject(SearchError.fromReply(upload.response, upload.status));
    };
    upload.onerror = () => reject(new SearchError('SEARCH_UPLOAD_FAILED'));
    upload.onabort = () =>
      reject(new DOMException('Upload cancelled', 'AbortError'));
    upload.onloadend = () => signal.removeEventListener('abort', abort);
    upload.send(form);
  });
}

function replySummary(result: SearchResult): SearchHistoryTurn['reply'] {
  return {
    criteria: result.criteria,
    match_count: result.exact_matches.length,
    alternative_count:
      result.alternatives.length + (result.similar_matches?.length ?? 0),
    preview_count:
      (result.catalog_previews?.length ?? 0) +
      (result.catalog_preview_alternatives?.length ?? 0) +
      (result.catalog_preview_similar?.length ?? 0),
    ...(result.clarification ? { clarification: result.clarification } : {}),
    ...(result.answer ? { answer: result.answer } : {}),
    ...(result.suggestion ? { suggestion: result.suggestion } : {}),
  };
}

type State = {
  scope: string;
  result?: SearchResult;
  message?: string;
  pending?: boolean;
  // Indexed results are shown while the local model reviews them.
  reviewing?: boolean;
  restoring?: boolean;
  restoreError?: string;
  photoTurn?: boolean;
  uploadProgress?: number | null;
  error?: string;
  resetAt?: string | undefined;
  turns?: SearchHistoryTurn[];
  catalogUnavailable?: boolean;
};

export function useConversationalSearch(scope: string, locale: Locale) {
  const [state, setState] = useState<State>({ scope });
  const request = useRef<AbortController>(null);
  const session = useRef<{ scope: string; value: SearchSession }>(null);
  const running = useRef<{ scope: string; controller: AbortController }>(null);
  const last = useRef<{
    scope: string;
    message: string;
    activeListing: string | undefined;
    photos: File[];
  }>(null);

  if (state.scope !== scope) setState({ scope });

  useLayoutEffect(
    () => () => {
      request.current?.abort();
      session.current = null;
      last.current = null;
    },
    [scope],
  );

  function reset() {
    request.current?.abort();
    session.current = null;
    last.current = null;
    setState({ scope });
  }

  const restore = useCallback(
    async (id: string) => {
      request.current?.abort();
      last.current = null;
      const controller = new AbortController();
      request.current = controller;
      session.current = null;
      setState({ scope, restoring: true });
      try {
        const history = await readHistory(id, controller.signal);
        if (controller.signal.aborted) return;
        session.current = { scope, value: history.result };
        setState({
          scope,
          result: history.result,
          turns: history.turns,
          catalogUnavailable: history.catalog_unavailable ?? false,
        });
      } catch (error) {
        if (controller.signal.aborted) return;
        setState({
          scope,
          restoreError:
            error instanceof Error &&
            ['401', '403', '404'].includes(error.message)
              ? 'SEARCH_NOT_FOUND'
              : 'SEARCH_UNAVAILABLE',
        });
      }
    },
    [scope],
  );

  // The local model's judgment replaces the indexed results of the latest turn. A new
  // turn aborts it through the shared controller; on failure the indexed results stay.
  async function review(
    sessionId: string,
    version: number,
    controller: AbortController,
  ) {
    try {
      const result = await post<SearchResult>(
        'sessions/' + sessionId + '/review',
        {},
        controller.signal,
        version,
      );
      if (controller.signal.aborted) return;
      session.current = { scope, value: result };
      setState((old) => {
        if (old.scope !== scope) return old;
        const turns = old.turns ?? [];
        const latest = turns[turns.length - 1];
        const turn =
          result.history_turn ??
          (latest && { ...latest, reply: replySummary(result) });
        return {
          ...old,
          result,
          reviewing: false,
          turns: turn ? [...turns.slice(0, -1), turn] : turns,
        };
      });
    } catch {
      if (controller.signal.aborted) return;
      setState((old) =>
        old.scope === scope ? { ...old, reviewing: false } : old,
      );
    }
  }

  async function submit(
    message: string,
    activeListing?: string,
    photos: File[] = [],
  ) {
    const text = message.trim();
    if (
      (!text && !photos.length) ||
      (running.current?.scope === scope &&
        !running.current.controller.signal.aborted)
    )
      return false;
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    running.current = { scope, controller };
    last.current = { scope, message: text, activeListing, photos };
    const photoTurn = photos.length > 0;
    // The client gives up a little after the gateway would (25 s for a text
    // turn, 175 s for photos), so a lost reply still ends as a timeout.
    let timedOut = false;
    const limit = setTimeout(
      () => {
        timedOut = true;
        controller.abort();
      },
      photoTurn ? 180_000 : 30_000,
    );
    setState((old) => ({
      ...(old.scope === scope ? old : {}),
      scope,
      pending: true,
      photoTurn,
      uploadProgress: photoTurn ? 0 : null,
      message: text,
      error: '',
      resetAt: undefined,
    }));
    try {
      let current =
        session.current?.scope === scope ? session.current.value : undefined;
      if (!current) {
        current = await post<SearchSession>(
          'sessions',
          { locale },
          controller.signal,
        );
        controller.signal.throwIfAborted();
        session.current = { scope, value: current };
      }
      const path = 'sessions/' + current.session_id + '/turns';
      let result: SearchResult;
      if (photoTurn) {
        const form = new FormData();
        form.append('message', text);
        if (activeListing) form.append('active_listing_id', activeListing);
        for (const photo of photos) form.append('images', photo);
        result = await uploadTurn(
          path,
          form,
          controller.signal,
          current.version,
          (value) => {
            if (!controller.signal.aborted)
              setState((old) => ({ ...old, uploadProgress: value }));
          },
        );
      } else {
        result = await post<SearchResult>(
          path,
          {
            message: text,
            ...(activeListing ? { active_listing_id: activeListing } : {}),
            defer_review: true,
          },
          controller.signal,
          current.version,
        );
      }
      controller.signal.throwIfAborted();
      session.current = { scope, value: result };
      last.current = null;
      const turn: SearchHistoryTurn = result.history_turn ?? {
        id: crypto.randomUUID(),
        created_at: new Date().toISOString(),
        message:
          text ||
          (locale === 'sk' ? 'Vyhľadávanie podľa fotky' : 'Photo search'),
        reply: replySummary(result),
      };
      setState((old) => ({
        scope,
        result,
        message: text,
        reviewing: !!result.model_review_pending,
        turns: [...(old.scope === scope ? (old.turns ?? []) : []), turn],
      }));
      if (result.model_review_pending)
        void review(current.session_id, result.version, controller);
      return true;
    } catch (error) {
      // An aborted request was replaced or reset; its outcome must not touch
      // the newer state. A timeout aborts too, but it is this request's end.
      if (controller.signal.aborted && !timedOut) return false;
      if (request.current !== controller) return false;
      const code = timedOut
        ? 'SEARCH_TIMEOUT'
        : error instanceof SearchError
          ? error.code
          : 'SEARCH_UNAVAILABLE';
      if (code === 'SEARCH_NOT_FOUND' || code === 'INVALID_GUEST_SESSION') {
        session.current = null;
      } else if (
        error instanceof SearchError &&
        code === 'STALE_VERSION' &&
        typeof error.currentVersion === 'number' &&
        session.current?.scope === scope
      ) {
        session.current.value = {
          ...session.current.value,
          version: error.currentVersion,
        };
      }
      setState((old) => ({
        ...old,
        pending: false,
        error: code,
        resetAt: error instanceof SearchError ? error.resetAt : undefined,
      }));
      return false;
    } finally {
      clearTimeout(limit);
      if (running.current?.controller === controller) running.current = null;
    }
  }

  return {
    state: state.scope === scope ? state : { scope },
    submit,
    retry: () => {
      const previous = last.current;
      return previous?.scope === scope
        ? submit(previous.message, previous.activeListing, previous.photos)
        : Promise.resolve(false);
    },
    reset,
    restore,
  };
}

export function compareListings(listingIds: string[], signal: AbortSignal) {
  return post<Comparisons>('comparisons', { listing_ids: listingIds }, signal);
}
