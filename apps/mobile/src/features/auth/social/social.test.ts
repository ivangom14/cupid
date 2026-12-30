import { createSocialSignIn } from '.';
import { reverseClientId } from './googleAdapter';

const GOOGLE = {
  web: '123-web.apps.googleusercontent.com',
  ios: '123-ios.apps.googleusercontent.com',
  android: '123-and.apps.googleusercontent.com',
};

describe('social sign-in port', () => {
  it('supports Apple only on iOS with the explicit flag', () => {
    expect(createSocialSignIn({ platform: 'ios', appleEnabled: true }).supports('apple')).toBe(
      true,
    );
    expect(createSocialSignIn({ platform: 'ios', appleEnabled: false }).supports('apple')).toBe(
      false,
    );
    expect(createSocialSignIn({ platform: 'android', appleEnabled: true }).supports('apple')).toBe(
      false,
    );
    expect(createSocialSignIn({ platform: 'web', appleEnabled: true }).supports('apple')).toBe(
      false,
    );
  });

  it('offers Google only where that platform has a client id (nothing is simulated)', () => {
    expect(createSocialSignIn({ platform: 'web', appleEnabled: false }).supports('google')).toBe(
      false,
    );
    expect(
      createSocialSignIn({ platform: 'web', appleEnabled: false, google: GOOGLE }).supports(
        'google',
      ),
    ).toBe(true);
    expect(
      createSocialSignIn({
        platform: 'web',
        appleEnabled: false,
        google: { ios: GOOGLE.ios },
      }).supports('google'),
    ).toBe(false);
  });

  it('native redirect uses the reversed client id scheme', () => {
    expect(reverseClientId(GOOGLE.ios)).toBe('com.googleusercontent.apps.123-ios');
  });

  it('without configuration both providers fail with provider_disabled', async () => {
    const social = createSocialSignIn({ platform: 'android', appleEnabled: false });
    await expect(social.getIdToken('google', 'n')).rejects.toMatchObject({
      failure: { kind: 'api', code: 'provider_disabled' },
    });
    await expect(social.getIdToken('apple', 'n')).rejects.toMatchObject({
      failure: { code: 'provider_disabled' },
    });
  });
});
