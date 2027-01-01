import { CanActivateFn, Router } from '@angular/router';
import { inject } from '@angular/core';
import { map } from 'rxjs';
import { AuthService } from './auth.service';
import { UserRole } from './auth.types';

export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);

  return auth
    .restoreSession()
    .pipe(map((authenticated) => authenticated || router.createUrlTree(['/login'])));
};

export const roleGuard: CanActivateFn = (route) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  const requiredRoles = route.data['roles'] as UserRole[] | undefined;

  return auth.restoreSession().pipe(
    map((authenticated) => {
      if (!authenticated) {
        return router.createUrlTree(['/login']);
      }
      const currentUser = auth.currentUser;
      if (!currentUser || !requiredRoles?.includes(currentUser.role)) {
        return router.createUrlTree(['/forbidden']);
      }
      return true;
    }),
  );
};
