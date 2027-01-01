import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import {
  BehaviorSubject,
  Observable,
  catchError,
  finalize,
  map,
  of,
  shareReplay,
  switchMap,
  tap,
} from 'rxjs';
import { AuthUser, CsrfResponse, LoginCredentials, TokenResponse, UserRole } from './auth.types';

const authApi = '/api/v1/auth';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly userSubject = new BehaviorSubject<AuthUser | null>(null);
  private accessToken: string | null = null;
  private csrfToken: string | null = null;
  private refreshRequest?: Observable<boolean>;

  readonly user$ = this.userSubject.asObservable();

  get currentUser(): AuthUser | null {
    return this.userSubject.value;
  }

  getAccessToken(): string | null {
    return this.accessToken;
  }

  getCsrfToken(): string | null {
    return this.csrfToken;
  }

  login(credentials: LoginCredentials): Observable<AuthUser> {
    return this.http
      .post<TokenResponse>(`${authApi}/login`, credentials, { withCredentials: true })
      .pipe(
        tap((tokens) => this.saveSession(tokens)),
        map((tokens) => tokens.user),
      );
  }

  restoreSession(): Observable<boolean> {
    if (this.accessToken) {
      return of(true);
    }
    return this.renewSession();
  }

  renewSession(): Observable<boolean> {
    if (this.refreshRequest) {
      return this.refreshRequest;
    }

    this.refreshRequest = this.http
      .get<CsrfResponse>(`${authApi}/csrf`, { withCredentials: true })
      .pipe(
        switchMap(({ csrf_token }) => {
          this.csrfToken = csrf_token;
          return this.http.post<TokenResponse>(
            `${authApi}/refresh`,
            {},
            { withCredentials: true, headers: { 'X-CSRF-Token': csrf_token } },
          );
        }),
        tap((tokens) => this.saveSession(tokens)),
        map(() => true),
        catchError(() => {
          this.clearSession();
          return of(false);
        }),
        finalize(() => {
          this.refreshRequest = undefined;
        }),
        shareReplay({ bufferSize: 1, refCount: false }),
      );
    return this.refreshRequest;
  }

  currentUserRequest(): Observable<AuthUser> {
    return this.http.get<AuthUser>(`${authApi}/me`).pipe(
      tap((user) => this.userSubject.next(user)),
    );
  }

  listUsers(offset = 0, limit = 100): Observable<AuthUser[]> {
    return this.http.get<AuthUser[]>(`${authApi}/users`, {
      params: { offset: String(offset), limit: String(limit) },
    });
  }

  createUser(payload: {
    email: string;
    password: string;
    role: UserRole;
  }): Observable<AuthUser> {
    return this.http.post<AuthUser>(`${authApi}/users`, payload);
  }

  updateUser(
    userId: string,
    payload: {
      email?: string;
      role?: UserRole;
      is_active?: boolean;
      password?: string | null;
    },
  ): Observable<AuthUser> {
    return this.http.patch<AuthUser>(`${authApi}/users/${userId}`, payload);
  }

  setUserActive(userId: string, isActive: boolean): Observable<AuthUser> {
    return this.http.patch<AuthUser>(`${authApi}/users/${userId}/active`, {
      is_active: isActive,
    });
  }

  deleteUser(userId: string): Observable<void> {
    return this.http.delete<void>(`${authApi}/users/${userId}`);
  }

  logout(): Observable<void> {
    return this.http
      .post<void>(`${authApi}/logout`, {}, { withCredentials: true })
      .pipe(tap(() => this.clearSession()));
  }

  private saveSession(tokens: TokenResponse): void {
    this.accessToken = tokens.access_token;
    this.csrfToken = tokens.csrf_token;
    this.userSubject.next(tokens.user);
  }

  private clearSession(): void {
    this.accessToken = null;
    this.csrfToken = null;
    this.userSubject.next(null);
  }
}
