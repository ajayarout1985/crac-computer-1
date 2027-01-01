import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { of } from 'rxjs';
import { AuthService } from './auth.service';
import { roleGuard } from './auth.guards';

@Component({ template: '' })
class TestPage {}

describe('roleGuard', () => {
  it('redirects a student away from super-admin routes', async () => {
    const authStub = {
      restoreSession: () => of(true),
      currentUser: {
        id: 'student-id',
        email: 'student@example.org',
        role: 'student',
        is_active: true,
      },
    };
    TestBed.configureTestingModule({
      providers: [
        provideRouter([
          {
            path: 'super-admin',
            canActivate: [roleGuard],
            data: { roles: ['super_admin'] },
            component: TestPage,
          },
          { path: 'forbidden', component: TestPage },
        ]),
        { provide: AuthService, useValue: authStub },
      ],
    });
    const router = TestBed.inject(Router);

    await router.navigateByUrl('/super-admin');

    expect(router.url).toBe('/forbidden');
  });
});
