import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, switchMap, throwError } from 'rxjs';
import { AuthService } from './auth.service';

export const authInterceptor: HttpInterceptorFn = (request, next) => {
  if (!request.url.startsWith('/api/')) {
    return next(request);
  }

  const auth = inject(AuthService);
  const accessToken = auth.getAccessToken();
  const csrfRequired =
    request.url.endsWith('/auth/refresh') || request.url.endsWith('/auth/logout');
  const csrfToken = csrfRequired ? auth.getCsrfToken() : null;
  const headers: Record<string, string> = {};
  const isAuthFlow = [
    '/auth/login',
    '/auth/csrf',
    '/auth/refresh',
    '/auth/logout',
  ].some((path) => request.url.endsWith(path));

  if (accessToken) {
    headers['Authorization'] = `Bearer ${accessToken}`;
  }
  if (csrfToken) {
    headers['X-CSRF-Token'] = csrfToken;
  }

  const authenticatedRequest = request.clone({
    withCredentials: true,
    setHeaders: headers,
  });

  return next(authenticatedRequest).pipe(
    catchError((error: unknown) => {
      if (
        !(error instanceof HttpErrorResponse) ||
        error.status !== 401 ||
        isAuthFlow ||
        !accessToken
      ) {
        return throwError(() => error);
      }

      return auth.renewSession().pipe(
        switchMap((renewed) => {
          const currentAccessToken = auth.getAccessToken();
          if (!renewed || !currentAccessToken) {
            return throwError(() => error);
          }
          return next(
            request.clone({
              withCredentials: true,
              setHeaders: { Authorization: `Bearer ${currentAccessToken}` },
            }),
          );
        }),
      );
    }),
  );
};
