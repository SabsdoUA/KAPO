import { Component, Suspense, type ReactNode } from 'react';
import { Failure } from './listingUi';
import type { Strings } from './messages';

export class DeferredRoute extends Component<{
  t: Strings;
  children: ReactNode;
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
    return (
      <Suspense fallback={<p role="status">{t.loading}</p>}>
        {children}
      </Suspense>
    );
  }
}
