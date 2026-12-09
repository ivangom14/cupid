import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react-native';
import { Text } from 'react-native';

import { AuthContext } from '@/session/authContext';

import { ScopedProviders } from './ScopedProviders';
import { authValue } from './testSupport';

describe('ScopedProviders', () => {
  it('vacía la caché de consultas al cambiar de ámbito, pero no mientras se mantiene', async () => {
    const client = new QueryClient();
    const ui = (accountId: string) => (
      <QueryClientProvider client={client}>
        <AuthContext.Provider
          value={authValue({ status: 'signedIn', scope: { kind: 'account', accountId } })}
        >
          <ScopedProviders>
            <Text>hijo</Text>
          </ScopedProviders>
        </AuthContext.Provider>
      </QueryClientProvider>
    );
    const view = await render(ui('A'));
    client.setQueryData(['me', 'profile'], { secret: 'de A' });
    await view.rerender(ui('A'));
    expect(client.getQueryData(['me', 'profile'])).toBeTruthy();
    await view.rerender(ui('B'));
    expect(client.getQueryData(['me', 'profile'])).toBeUndefined();
  });
});
