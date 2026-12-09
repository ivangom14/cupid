import { createSocialSignIn } from '.';

describe('social sign-in port', () => {
  it('supports Apple only on iOS with the explicit flag; Google never in this phase', () => {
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
    expect(createSocialSignIn({ platform: 'ios', appleEnabled: true }).supports('google')).toBe(
      false,
    );
  });

  it('Google adapter throws provider_disabled; Apple off throws provider_disabled', async () => {
    const social = createSocialSignIn({ platform: 'android', appleEnabled: false });
    await expect(social.getIdToken('google', 'n')).rejects.toMatchObject({
      failure: { kind: 'api', code: 'provider_disabled' },
    });
    await expect(social.getIdToken('apple', 'n')).rejects.toMatchObject({
      failure: { code: 'provider_disabled' },
    });
  });
});
