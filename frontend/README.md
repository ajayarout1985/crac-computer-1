# Frontend

This project was generated using [Angular CLI](https://github.com/angular/angular-cli) version 22.1.7.

## Development server

Start the FastAPI backend on port 8000, then run:

```bash
npm start
```

The development server proxies `/api` to `http://127.0.0.1:8000`. Open
`http://localhost:4200/` for the public site. Public courses, institute
details, enquiries and certificate verification use the versioned API.
Protected management routes under `/app` restore a session from the HttpOnly
refresh cookie. Browser access tokens remain in memory, and refresh/logout use
the CSRF token returned by the API. Do not persist bearer tokens in
`localStorage` or `sessionStorage`.

The management overview, institute settings, and audit-log views use the
versioned API. Metrics are role-scoped and reflect persisted records only.
Only super administrators can change institute profile settings; admins can
view them and review audit records.

The public catalogue intentionally shows an empty state until published course
data exists. Do not add unverified course, contact, accreditation, testimonial
or placement claims to the site.

## Code scaffolding

Angular CLI includes powerful code scaffolding tools. To generate a new component, run:

```bash
ng generate component component-name
```

For a complete list of available schematics (such as `components`, `directives`, or `pipes`), run:

```bash
ng generate --help
```

## Building

To build the project run:

```bash
ng build
```

This will compile your project and store the build artifacts in the `dist/` directory. By default, the production build optimizes your application for performance and speed.

## Running unit tests

To execute unit tests with the [Vitest](https://vitest.dev/) test runner, use the following command:

```bash
ng test
```

## Running end-to-end tests

For end-to-end (e2e) testing, run:

```bash
ng e2e
```

Angular CLI does not come with an end-to-end testing framework by default. You can choose one that suits your needs.

## Additional Resources

For more information on using the Angular CLI, including detailed command references, visit the [Angular CLI Overview and Command Reference](https://angular.dev/tools/cli) page.
