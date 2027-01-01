import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';

@Component({
  selector: 'cr-forbidden',
  imports: [RouterLink],
  template: `
    <main>
      <h1>Access not permitted</h1>
      <p>Your account does not have permission to view this page.</p>
      <a routerLink="/app">Return to overview</a>
    </main>
  `,
  styles: `
    main { max-width: 40rem; margin: 15vh auto; padding: 1rem; }
    h1 { color: #142d4e; }
    a { color: #174f87; }
  `,
})
export class ForbiddenComponent {}
