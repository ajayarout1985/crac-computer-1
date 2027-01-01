import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { authInterceptor } from './auth.interceptor';
import { AuthService } from './auth.service';
import { TokenResponse } from './auth.types';

const tokens: TokenResponse = {
  access_token: 'short-lived-access-token',
  token_type: 'bearer',
  expires_in: 900,
  csrf_token: 'csrf-session',
  user: {
    id: 'test-user',
    email: 'student@example.org',
    role: 'student',
    is_active: true,
  },
};

describe('AuthService', () => {
  let auth: AuthService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    auth = TestBed.inject(AuthService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('keeps the access token in memory after login', () => {
    auth.login({ email: 'student@example.org', password: 'passphrase' }).subscribe();
    const request = http.expectOne('/api/v1/auth/login');

    expect(request.request.withCredentials).toBe(true);
    request.flush(tokens);

    expect(auth.getAccessToken()).toBe(tokens.access_token);
    expect(auth.currentUser?.role).toBe('student');
    expect(window.localStorage.getItem('access_token')).toBeNull();
  });

  it('sends the double-submit CSRF header when restoring a session', () => {
    auth.restoreSession().subscribe();
    const csrfRequest = http.expectOne('/api/v1/auth/csrf');
    csrfRequest.flush({ csrf_token: 'csrf-session' });
    const request = http.expectOne('/api/v1/auth/refresh');

    expect(request.request.headers.get('X-CSRF-Token')).toBe('csrf-session');
    request.flush(tokens);

    expect(auth.getAccessToken()).toBe(tokens.access_token);
  });

  it('renews an expired access token and retries the protected request once', () => {
    const client = TestBed.inject(HttpClient);
    auth.login({ email: 'student@example.org', password: 'passphrase' }).subscribe();
    http.expectOne('/api/v1/auth/login').flush(tokens);

    let response: unknown;
    client.get('/api/v1/protected').subscribe((value) => (response = value));
    const rejectedRequest = http.expectOne('/api/v1/protected');
    expect(rejectedRequest.request.headers.get('Authorization')).toBe(
      `Bearer ${tokens.access_token}`,
    );
    rejectedRequest.flush(
      { error: { code: 'http_error', message: 'Expired' } },
      { status: 401, statusText: 'Unauthorized' },
    );

    http.expectOne('/api/v1/auth/csrf').flush({ csrf_token: 'next-csrf-token' });
    const refreshRequest = http.expectOne('/api/v1/auth/refresh');
    expect(refreshRequest.request.headers.get('X-CSRF-Token')).toBe('next-csrf-token');
    refreshRequest.flush({
      ...tokens,
      access_token: 'rotated-access-token',
      csrf_token: 'rotated-csrf-token',
    });

    const retry = http.expectOne('/api/v1/protected');
    expect(retry.request.headers.get('Authorization')).toBe('Bearer rotated-access-token');
    retry.flush({ ok: true });

    expect(response).toEqual({ ok: true });
    expect(auth.getAccessToken()).toBe('rotated-access-token');
  });
});
