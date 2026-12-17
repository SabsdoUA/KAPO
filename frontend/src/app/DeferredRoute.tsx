import {
  Component,
  createContext,
  useContext,
  type ComponentType,
  type ReactElement,
} from 'react';
import {
  queryOptions,
  useQuery,
  type QueryClient,
} from '@tanstack/react-query';
import { PagePending } from '../components/primitives';
import { Failure } from './listingUi';
import { sk, type Strings } from './messages';

export const RouteStrings = createContext<Strings>(sk);

// A newly mounted Suspense fallback can stay visible for ~300 ms even
// after a small chunk loads. Reveal each import as soon as it resolves.
function moduleOptions<T>(name: string, load: () => Promise<T>) {
  return queryOptions({
    queryKey: ['route-module', name],
    queryFn: load,
    staleTime: Infinity,
    gcTime: Infinity,
    networkMode: 'always',
    retry: false,
    throwOnError: true,
  });
}

export function usePageModule<T>(name: string, load: () => Promise<T>) {
  return useQuery(moduleOptions(name, load)).data;
}

export function deferredPage<Props extends object>(
  name: string,
  load: () => Promise<ComponentType<Props>>,
) {
  function Content(props: Props) {
    const t = useContext(RouteStrings);
    const Screen = usePageModule(name, load);
    if (!Screen) return <PagePending>{t.loading}</PagePending>;
    return <Screen {...props} />;
  }
  // Each page type owns its boundary, so navigation clears a failed import.
  function Page(props: Props) {
    const t = useContext(RouteStrings);
    return (
      <DeferredRoute t={t}>
        <Content {...props} />
      </DeferredRoute>
    );
  }
  Page.preload = (client: QueryClient) =>
    client.prefetchQuery(moduleOptions(name, load));
  return Page;
}

export class DeferredRoute extends Component<{
  t: Strings;
  children: ReactElement;
}> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    const { t, children } = this.props;
    if (this.state.failed) {
      return (
        <Failure
          t={t}
          message={t.pageLoadFailed}
          retry={() => window.location.reload()}
        />
      );
    }
    return children;
  }
}
