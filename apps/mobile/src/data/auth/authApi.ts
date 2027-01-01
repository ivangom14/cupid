// Llamadas tipadas a las rutas de identidad (contrato §1). Los tipos vienen de los generados.
import type {
  Accepted,
  Account,
  AccountDeleted,
  AddEmailRequest,
  AuthProvider,
  AuthProviders,
  AuthResult,
  ChangePasswordRequest,
  ConsentDecision,
  ConsentHistory,
  ConsentsUpdate,
  DataExport,
  DataExportRequest,
  DeclareAgeRequest,
  DeletionStatusResult,
  DeleteAccountRequest,
  EmailRequest,
  LegalDocuments,
  LoginRequest,
  OidcLinkRequest,
  OidcNonce,
  OidcSignInRequest,
  PhoneCodeRequest,
  PhoneCodeSent,
  PhoneLinkRequest,
  PhoneVerifyRequest,
  PublicContacts,
  RegisterRequest,
  RemovePasswordRequest,
  ResetPasswordRequest,
  SessionList,
  SetPasswordRequest,
  VerifyEmailRequest,
} from '@/contracts/api.generated';

import type { HttpClient, RequestSpec } from '../http/client';

/** Ejecuta una petición con Bearer y renovación (ver `SessionManager.authorized`). */
export type Authorized = <T>(spec: Omit<RequestSpec, 'accessToken'>) => Promise<T>;

export class AuthApi {
  constructor(
    private readonly http: HttpClient,
    private readonly authorized: Authorized,
  ) {}

  // --- públicas
  legalDocuments() {
    return this.http.request<LegalDocuments>({ method: 'GET', path: '/legal/documents' });
  }
  contacts() {
    return this.http.request<PublicContacts>({ method: 'GET', path: '/legal/contacts' });
  }
  deletionStatus(receiptToken: string) {
    return this.http.request<DeletionStatusResult>({
      method: 'POST',
      path: '/account-deletion/status',
      body: { receiptToken },
    });
  }
  providers() {
    return this.http.request<AuthProviders>({ method: 'GET', path: '/auth/providers' });
  }
  register(body: RegisterRequest) {
    return this.http.request<Accepted>({ method: 'POST', path: '/auth/register', body });
  }
  verifyEmail(body: VerifyEmailRequest) {
    return this.http.request<AuthResult>({ method: 'POST', path: '/auth/email/verify', body });
  }
  resendVerification(body: EmailRequest) {
    return this.http.request<Accepted>({ method: 'POST', path: '/auth/email/resend', body });
  }
  login(body: LoginRequest) {
    return this.http.request<AuthResult>({ method: 'POST', path: '/auth/login', body });
  }
  forgotPassword(body: EmailRequest) {
    return this.http.request<Accepted>({ method: 'POST', path: '/auth/password/forgot', body });
  }
  resetPassword(body: ResetPasswordRequest) {
    return this.http.request<void>({ method: 'POST', path: '/auth/password/reset', body });
  }
  oidcNonce() {
    return this.http.request<OidcNonce>({ method: 'POST', path: '/auth/oidc/nonce' });
  }
  oidcSignIn(provider: AuthProvider, body: OidcSignInRequest) {
    return this.http.request<AuthResult>({ method: 'POST', path: `/auth/oidc/${provider}`, body });
  }

  requestPhoneCode(body: PhoneCodeRequest) {
    return this.http.request<PhoneCodeSent>({ method: 'POST', path: '/auth/phone/code', body });
  }
  verifyPhone(body: PhoneVerifyRequest) {
    return this.http.request<AuthResult>({ method: 'POST', path: '/auth/phone/verify', body });
  }

  // --- cuenta autenticada
  requestLinkPhoneCode(body: PhoneCodeRequest) {
    return this.authorized<PhoneCodeSent>({ method: 'POST', path: '/account/phone/code', body });
  }
  linkPhone(body: PhoneLinkRequest) {
    return this.authorized<Account>({ method: 'PUT', path: '/account/phone', body });
  }
  unlinkPhone() {
    return this.authorized<Account>({ method: 'DELETE', path: '/account/phone' });
  }
  requestAddEmailCode(body: EmailRequest) {
    return this.authorized<Accepted>({ method: 'POST', path: '/account/email/code', body });
  }
  addEmail(body: AddEmailRequest) {
    return this.authorized<Account>({ method: 'PUT', path: '/account/email', body });
  }
  setPassword(body: SetPasswordRequest) {
    return this.authorized<Account>({ method: 'POST', path: '/account/password/setup', body });
  }
  removePassword(body: RemovePasswordRequest) {
    return this.authorized<Account>({ method: 'POST', path: '/account/password/removal', body });
  }
  account() {
    return this.authorized<Account>({ method: 'GET', path: '/account' });
  }
  requestEmailVerification() {
    return this.authorized<Accepted>({ method: 'POST', path: '/account/email/verification' });
  }
  declareAge(body: DeclareAgeRequest) {
    return this.authorized<Account>({ method: 'PUT', path: '/account/age', body });
  }
  updateConsents(decisions: ConsentDecision[]) {
    const body: ConsentsUpdate = { decisions };
    return this.authorized<Account>({ method: 'PUT', path: '/account/consents', body });
  }
  changePassword(body: ChangePasswordRequest) {
    return this.authorized<void>({ method: 'PUT', path: '/account/password', body });
  }
  sessions() {
    return this.authorized<SessionList>({ method: 'GET', path: '/account/sessions' });
  }
  revokeSession(sessionId: string) {
    return this.authorized<void>({
      method: 'DELETE',
      path: `/account/sessions/${encodeURIComponent(sessionId)}`,
    });
  }
  revokeOtherSessions() {
    return this.authorized<void>({ method: 'POST', path: '/account/sessions/revoke-others' });
  }
  linkIdentity(provider: AuthProvider, body: OidcLinkRequest) {
    return this.authorized<Account>({
      method: 'POST',
      path: `/account/identities/${provider}`,
      body,
    });
  }
  unlinkIdentity(provider: AuthProvider) {
    return this.authorized<Account>({ method: 'DELETE', path: `/account/identities/${provider}` });
  }
  consentHistory(cursor?: string | null) {
    const query = cursor ? `?cursor=${encodeURIComponent(cursor)}` : '';
    return this.authorized<ConsentHistory>({
      method: 'GET',
      path: `/account/consents/history${query}`,
    });
  }
  exportData(password: string | null) {
    const body: DataExportRequest = { password };
    return this.authorized<DataExport>({
      method: 'POST',
      path: '/account/data-export',
      body,
      timeoutMs: 60_000,
    });
  }
  deleteAccount(password: string | null) {
    const body: DeleteAccountRequest = { confirm: 'DELETE', password };
    return this.authorized<AccountDeleted>({ method: 'POST', path: '/account/deletion', body });
  }
}
