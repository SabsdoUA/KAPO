import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter } from 'react-router-dom';

import { prefetchPublicRoute } from './app/api/catalog';
import { Alpha } from './app/Alpha';

const queryClient = new QueryClient();
prefetchPublicRoute(queryClient, window.location);
const root = document.getElementById('root');
if (!root) throw new Error('Missing application root');

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Alpha />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
