# CRAC COMPUTER — Project Specification & Claude Code Instructions

## 1. Project overview

Build a production-minded, responsive computer institute website and institute management web application for:

- **Institute name:** CRAC COMPUTER
- **Address:** Agarapada, Bhadrak – 756115, Odisha, India
- **Primary users:** prospective students, enrolled students, teachers, accountants/front-desk staff, administrators.
- **Primary goal:** manage the institute digitally while keeping the backend independent and reusable by a future Android/iOS application.

The solution must be one repository with separate Angular frontend and Python FastAPI backend. Keep static/public assets in a separate top-level `static/` folder.

Do not implement everything in one giant component or route. Use modular, maintainable architecture, typed DTOs, migrations, tests, validation, role-based authorization, audit logs and clear documentation.

## 2. Non-negotiable architecture

```text
CRAC_COMPUTER/
├── frontend/                 # Angular SPA; independently buildable/deployable
├── backend/                  # FastAPI REST API; independently deployable
├── static/                   # Shared static assets and generated public files
│   ├── images/
│   ├── documents/
│   └── certificates/
├── docs/
├── docker-compose.yml
├── .env.example
├── .gitignore
├── README.md
└── CLAUDE.md
```

- Frontend and backend must communicate only through versioned HTTP APIs (`/api/v1/...`).
- Do not put business logic in Angular.
- Do not make the API depend on Angular or browser-specific behaviour.
- Configure CORS using environment variables.
- Use PostgreSQL in production and allow SQLite only for lightweight local tests if needed.
- Use SQLAlchemy 2.x and Alembic migrations.
- Use Pydantic schemas for request/response validation.
- Store uploaded/generated files under configurable storage paths; never store file bytes in database rows.
- Never commit secrets, real student data, payment credentials or production `.env` files.
- Provide OpenAPI/Swagger docs and API versioning from the beginning.

## 3. Recommended technology choices

### Backend
- Python 3.12+
- FastAPI
- SQLAlchemy 2.x
- Alembic
- PostgreSQL
- Pydantic v2
- JWT access and refresh token authentication
- Password hashing with Argon2id (or a vetted passlib-compatible Argon2 implementation)
- ReportLab for PDF certificates and receipts
- Pytest, HTTPX
- Ruff and mypy where practical

### Frontend
- Current stable Angular with standalone components and TypeScript strict mode
- Angular Material
- Reactive Forms
- Angular Router with lazy-loaded feature routes
- HttpClient with auth/error interceptors
- RxJS/signals where appropriate
- Responsive layout for desktop, tablet and mobile
- Unit tests using the Angular-supported test runner

### Infrastructure
- Docker and Docker Compose for local development
- Nginx or a suitable static host for Angular
- FastAPI served independently (for example, behind a reverse proxy)
- PostgreSQL database
- Persistent volume for uploads and generated certificates
- CI checks for linting, tests and builds

Before implementation, check current stable package versions and compatibility. Pin dependencies; do not blindly use deprecated APIs.

## 4. User roles and access control

Implement server-side role-based access control. Hiding a button in Angular is not authorization.

### Super Admin
- Full access to all modules and settings.
- Create, deactivate and manage admin/staff/teacher accounts.
- Configure institute profile, academic sessions, fee rules and certificate templates.
- View all reports and audit logs.

### Admin
- Manage courses, batches, students, teachers, admissions, payments, attendance and certificates.
- View operational and financial reports.
- Cannot change super-admin credentials or protected system settings.

### Accountant / Reception
- Register students and manage enquiries.
- Record payments, installments, discounts and receipts.
- View permitted payment reports and outstanding dues.
- Cannot delete posted payments; corrections must use reversal/refund/adjustment entries.

### Teacher
- View assigned batches and enrolled students.
- Record attendance and permitted assessment results.
- View course/batch details.
- No access to financial reports unless explicitly granted.

### Student
- Secure personal login.
- View own profile, enrolled courses, batch, installment schedule, paid amount, outstanding balance and receipts.
- View attendance and assessment information released to the student.
- Download own certificates once issued.
- Cannot access another student's data.

Use least privilege. Add permission checks to every protected API endpoint and test cross-user access denial.

## 5. Public website requirements

Create a polished, trustworthy, modern educational institute website branded **CRAC COMPUTER**.

### Pages
1. Home
2. About the Institute
3. Courses
4. Course Details
5. Internship Programs
6. Admissions / Enquiry
7. Student Login
8. Contact Us
9. Certificate Verification
10. Privacy Policy and Terms

### Homepage sections
- Header with logo/name, navigation and prominent Student Login / Enquire Now actions.
- Hero section with headline such as “Build Your Digital Skills with CRAC COMPUTER”.
- Short introduction and location: Agarapada, Bhadrak – 756115.
- Featured courses.
- Internship and practical-training highlights.
- Why choose CRAC COMPUTER.
- Admission steps.
- Testimonials (use clearly marked sample content until genuine testimonials are supplied).
- Contact details, enquiry form, map/location link and footer.

### Course catalogue
Each published course may display:
- Course name, category, short and full description.
- Duration, eligibility, syllabus/modules.
- Learning outcomes.
- Mode (classroom/online/hybrid).
- Published fee or “Contact institute” if not configured.
- Internship/practical project availability.
- Enquiry CTA.

Course content must be managed from the admin application; do not hardcode course cards in Angular.

### Enquiry form
Capture name, phone, email (optional), interested course, preferred contact time and message. Validate and protect against spam. Store enquiries in the backend and show them in the admin dashboard.

### SEO and accessibility
- Page titles and meta descriptions.
- Semantic HTML, keyboard navigation, visible focus states and accessible labels.
- Optimized images and responsive layouts.
- Do not fabricate accreditation, affiliation, placement statistics, reviews or guarantees.

## 6. Institute management application

Use a separate application shell and route namespace, for example `/app`. Provide distinct login experiences or a common login that redirects by role.

### Dashboard
Show role-appropriate cards and charts:
- Total active students
- New admissions in selected period
- Active courses and batches
- Teachers
- Today's collections
- Monthly collections
- Outstanding fees
- Upcoming installment due dates
- Attendance summary
- Recent admissions and payment activity

All figures must come from API aggregation endpoints. Include date filters and empty/loading/error states. Do not use fake dashboard numbers outside seeded demo data.

### Student management
- Register a student with unique admission number/student code.
- Capture full name, guardian name, date of birth (optional), phone, alternate phone, email, address, joining date, photo (optional), emergency contact (optional), notes and status.
- Enrol student into one or more courses/batches.
- Assign fee plan and installment schedule.
- Search, filter, sort, paginate and export permitted lists.
- View student profile with tabs: overview, enrolments, fees, payments, attendance, assessments, documents and certificates.
- Support active, completed, discontinued and suspended statuses.
- Prevent accidental duplicate admissions using configurable duplicate checks (e.g. phone + name); allow authorized override with audit trail.

### Course management
- Create/update/archive courses.
- Fields: course code, title, category, description, duration, eligibility, syllabus, fee, status, public visibility.
- Course modules and learning outcomes.
- Do not hard-delete a course already referenced by enrolments; archive it.

### Batch management
- Batch code/name, course, teacher, start/end date, schedule, capacity, classroom/location and status.
- Assign students and teachers.
- Prevent enrolment beyond capacity unless authorized override.

### Teacher/staff management
- Profile, contact information, joining date, employment status, assigned courses/batches and login account.
- Do not expose staff personal data to students or public website.

### Fee plans and installment management
- Set course fee and optional admission/registration fee.
- Support full payment or configurable installments.
- Installment schedule fields: sequence, due date, amount, status.
- Support scholarships/discounts only with reason and authorized user.
- Record partial payments against an installment.
- Support payment methods: cash, UPI, bank transfer, card and other configurable methods.
- Store transaction/reference number where applicable.
- Generate printable/downloadable receipt with institute identity, student, course, amount, payment method, transaction reference, date, receipt number and remaining balance.
- Payment entries are immutable financial records. Corrections must create a reversal/refund/adjustment with reason and linked original transaction.
- Never store card numbers, CVV, UPI PIN or banking passwords.
- Do not claim online payment gateway integration unless configured and tested. Keep a payment-provider abstraction for future integration.

### Financial reports
- Daily collection report
- Date-range collection report
- Payment-method summary
- Student-wise ledger
- Course-wise collection
- Installment due report
- Overdue/outstanding report
- Discounts, refunds and reversals report
- Export CSV and print-friendly PDF where appropriate
- Reconcile totals: collections less refunds/reversals must match ledger totals.
- Use timezone-aware timestamps and INR formatting.

### Student portal
Students can:
- View profile and enrolled course/batch.
- View total course fee, discounts, paid amount and balance.
- View installment list with due dates, amounts and statuses.
- View payment history and download receipts.
- View attendance and released results.
- Download issued certificates.
- Update only explicitly permitted contact fields; sensitive changes require admin approval.

### Attendance and assessment
- Batch/date-wise attendance.
- Status: present, absent, late, excused.
- Prevent duplicate attendance for same student, batch and session.
- Teacher can manage assigned batches only.
- Assessments/results are optional but provide a clean extensible module.

## 7. Certificate generation and verification

Build a certificate module with:
- Configurable certificate template and institute logo/signatory fields.
- Certificate number generated uniquely and sequentially or via a collision-safe identifier.
- Student name, course name, completion date, issue date, certificate number and optional grade.
- Preview before issuing.
- Generate downloadable, print-ready PDF.
- Store file path and metadata; do not store PDF bytes in the database.
- Track draft, issued, revoked states.
- Issued certificates must not be silently edited. Reissue/revoke with reason and audit history.
- Add QR code or verification URL containing an unguessable verification token.
- Public certificate verification page should disclose only minimum certificate details (e.g. valid/invalid, student name, course, issue date and certificate number as approved by institute).
- Never expose student phone, address, date of birth, payment data or internal student ID publicly.
- Add admin search/filter and download.
- Add student portal download for certificates belonging to that student only.

## 8. Data model — initial entities

Design normalized SQLAlchemy models and Alembic migrations. At minimum consider:

- User
- Role / Permission (or a carefully designed role enum for the first version)
- StudentProfile
- TeacherProfile
- StaffProfile
- Course
- CourseModule
- Batch
- BatchStudent (enrolment)
- FeePlan
- Installment
- Payment
- PaymentAllocation
- PaymentAdjustment / Refund
- Receipt
- AttendanceSession
- AttendanceRecord
- Assessment
- AssessmentResult
- Enquiry
- CertificateTemplate
- Certificate
- InstituteSetting
- UploadedDocument
- AuditLog
- RefreshToken / Session

Define foreign keys, indexes, uniqueness constraints, created_at/updated_at, status fields and deletion rules. Use Decimal/Numeric for money, never float. Store currency as INR initially but avoid hardcoding currency logic into every component.

Important financial modelling:
- A student may enrol in multiple courses.
- Each enrolment has its own agreed fee/discount and payment schedule.
- A payment can be allocated to one or more installments.
- Partial payments must be supported.
- Outstanding balance must be calculated from ledger/allocation data, not manually edited.
- Prevent over-allocation unless an explicit advance-credit model is implemented.
- Use database transactions for payment posting and allocation.

## 9. API design

Prefix all endpoints with `/api/v1`.

Suggested modules:
- `/auth`: login, refresh, logout, password change, current user
- `/public`: published courses, institute information, enquiries, certificate verification
- `/students`: CRUD, profile, enrolments, student portal
- `/teachers`: CRUD and assignments
- `/courses`: CRUD/archive and modules
- `/batches`: CRUD, enrolments, schedules
- `/fees`: fee plans, installments, outstanding
- `/payments`: create, allocate, reverse/refund, receipts
- `/reports`: collections, dues, ledgers, summaries
- `/attendance`: sessions and records
- `/assessments`: assessments and results
- `/certificates`: templates, preview, issue, revoke, download
- `/settings`: institute profile and configuration
- `/audit`: authorized audit log search

API conventions:
- Consistent response schemas and error format.
- Correct HTTP status codes.
- Pagination, filtering and sorting for list endpoints.
- Input validation and clear field-level errors.
- OpenAPI tags and examples.
- Idempotency protection for payment posting where appropriate.
- Rate limiting for login, enquiry and public verification endpoints.
- Never trust user_id, role, amount paid or balance values supplied by the browser without server-side authorization and calculation.

## 10. Security, privacy and reliability

- Hash passwords with Argon2id; never store plaintext passwords.
- Short-lived access tokens and rotating refresh tokens; revoke sessions on logout/password reset.
- Prefer secure, HttpOnly, SameSite cookies for browser refresh tokens; document CSRF protection. If using bearer tokens, keep storage and XSS risk explicit and avoid localStorage for long-lived secrets.
- Enforce authorization in backend services/dependencies.
- Validate file type, extension, size and content; generate safe server filenames.
- Protect against SQL injection, XSS, CSRF, IDOR and brute-force login.
- Use HTTPS in production.
- Add audit logs for student data changes, fee changes, payments, refunds, certificate issue/revoke and permission changes.
- Apply data minimization and retention policies.
- Add database backups and a documented restore procedure.
- Do not log passwords, tokens, full payment credentials or unnecessary personal data.
- Add privacy policy and consent text for enquiry/admission forms.
- Use synthetic demo data only.

## 11. UI/UX direction

Brand: **CRAC COMPUTER**.

Design direction:
- Professional, modern, friendly educational institute.
- Use a restrained navy/blue base with a warm accent (Claude may propose a cohesive palette).
- Consistent typography, spacing, buttons, tables, cards and form validation.
- Dashboard with clear left navigation, top bar, profile menu and responsive mobile navigation.
- Data tables with search, filters, pagination and clear empty states.
- Confirmation dialogs for destructive/sensitive actions.
- Toast/snackbar feedback for success/failure.
- Never rely on colour alone to communicate status.
- Provide accessible contrast and keyboard navigation.
- Use realistic but clearly identified demo content; do not invent institute phone numbers, email addresses, affiliations or claims.

## 12. Static folder and media

Keep shared static content in top-level `static/`:
- `static/images/` for approved logo, banners and public website images.
- `static/documents/` for public downloadable documents.
- `static/certificates/` for generated certificates if local filesystem storage is selected.

In production, prefer private object storage for student documents and certificates, with authorized API downloads. Public static hosting must never expose private student files. Provide environment configuration for storage root and public asset base URL.

## 13. Environment variables

Create `.env.example` with placeholders, at minimum:
- APP_ENV
- API_HOST
- API_PORT
- DATABASE_URL
- SECRET_KEY
- JWT_ACCESS_TOKEN_MINUTES
- JWT_REFRESH_TOKEN_DAYS
- CORS_ORIGINS
- FRONTEND_BASE_URL
- STORAGE_ROOT
- PUBLIC_ASSET_BASE_URL
- INSTITUTE_NAME
- INSTITUTE_ADDRESS
- DEFAULT_CURRENCY=INR
- LOG_LEVEL

Validate required production settings at startup. Never use a real secret in examples.

## 14. Build sequence — follow in order

Do not attempt the entire system in one response. Complete one phase, run checks, summarize files changed and wait for approval before moving to the next phase unless the user explicitly asks to continue.

### Phase 0 — Discovery and project plan
- Inspect the existing repository before changing files.
- Confirm Angular/Python versions and environment.
- Produce architecture diagram, route map, ER diagram and implementation checklist.
- Identify assumptions and unresolved institute-specific details.
- Do not invent contact numbers, logo or course catalogue.

### Phase 1 — Monorepo scaffold
- Create the top-level folder structure.
- Initialize Angular frontend and FastAPI backend independently.
- Add Docker Compose for PostgreSQL and local services.
- Add `.env.example`, `.gitignore`, README and health endpoint.
- Confirm Angular and FastAPI can run independently.

### Phase 2 — Backend foundation
- Configure settings, database session, SQLAlchemy base, Alembic and logging.
- Add common response/error handling.
- Add health and version endpoints.
- Add pytest setup and initial tests.
- Confirm migration up/down works.

### Phase 3 — Authentication and authorization
- Implement login, refresh, logout, current-user endpoint and password change.
- Seed first super-admin only through a secure CLI/bootstrap command.
- Implement roles and server-side permissions.
- Add tests for unauthorized and cross-role access.

### Phase 4 — Public website
- Build responsive home, about, courses, course detail, internships, contact, enquiry, login and certificate verification pages.
- Load public content through API.
- Add SEO metadata, accessibility and responsive tests.

### Phase 5 — Admin dashboard and institute setup
- Build app shell, navigation, dashboard cards/charts, institute settings and audit view.
- Add loading/error/empty states.
- Dashboard metrics must be API-driven.

### Phase 6 — Courses, batches, teachers and students
- Implement backend models, migrations, services, endpoints and tests first.
- Then build Angular feature modules and forms.
- Add search, pagination, filters and profile views.
- Verify permissions per role.

### Phase 7 — Fees, installments and payment ledger
- Design and review the financial schema before coding.
- Implement fee plans, installment generation, partial payments, allocations, receipts and adjustments/refunds.
- Use Decimal and database transactions.
- Add reconciliation tests and duplicate-payment/idempotency tests.
- Build student fee view and finance reports.

### Phase 8 — Attendance and assessments
- Implement batch sessions, attendance, teacher access and student view.
- Add duplicate prevention and reports.

### Phase 9 — Certificate module
- Build template settings, preview, issue, PDF generation, QR/verification, revoke/reissue and student download.
- Test private download authorization and public data minimization.

### Phase 10 — Reports and exports
- Implement date-range filters, daily/monthly collection, outstanding, student ledger and course-wise reports.
- Add CSV/PDF exports and reconciliation tests.

### Phase 11 — Hardening and deployment
- Add rate limits, security headers, file validation, audit coverage and backup/restore docs.
- Add CI for lint, tests and builds.
- Create production Dockerfiles and Nginx configuration.
- Document deployment, migrations, backups, monitoring and rollback.

### Phase 12 — UAT and release
- Test all roles with seeded synthetic data.
- Test mobile/tablet/desktop.
- Test financial edge cases, certificate verification and access control.
- Provide admin/user guide and release checklist.
- Do not mark production-ready until tests and security checks pass.

## 15. Claude Code working rules

1. Start by reading this file and the repository README.
2. Inspect existing code before editing. Do not overwrite working code without explaining why.
3. Work phase-by-phase and keep changes small.
4. Before coding a phase, state the intended files and acceptance criteria.
5. Prefer complete, runnable implementations over pseudocode and TODO placeholders.
6. Do not silently omit requested requirements.
7. Keep frontend API contracts synchronized with backend OpenAPI schemas.
8. Add tests for business rules, especially permissions and financial calculations.
9. Run formatter, linter, tests and builds after each phase; report actual command results.
10. If a command fails, diagnose and fix it rather than claiming success.
11. Never fabricate test results, deployment status, credentials or institute facts.
12. Ask only when a missing business decision blocks safe implementation; otherwise use a clearly documented reversible default.
13. Update README and this file when architecture or decisions change.
14. Do not use real student information in fixtures, screenshots or tests.
15. Preserve API compatibility and document breaking changes.

## 16. Prompt sequence for Claude Code

Use these prompts one at a time. Claude must read `CLAUDE.md` before each task.

### Prompt 1 — Architecture and discovery
"Read CLAUDE.md completely. Inspect this repository and the installed development tools. Do not implement features yet. Produce a concise architecture proposal, folder tree, ER diagram, API module list, Angular route map, security risks and phase-wise acceptance criteria for CRAC COMPUTER. Identify assumptions and missing institute details. Do not invent phone numbers, email, courses, affiliations or logo assets."

### Prompt 2 — Create the monorepo
"Read CLAUDE.md and implement Phase 1 only. Create separate independently runnable Angular and FastAPI projects, top-level static folder, PostgreSQL Docker Compose, environment example, gitignore and README. Add backend health/version endpoint and a frontend API connectivity/health page. Run both builds and report exact results. Do not implement business modules yet."

### Prompt 3 — Backend foundation
"Implement Phase 2 only according to CLAUDE.md. Add FastAPI configuration, SQLAlchemy 2, Alembic, PostgreSQL session management, Pydantic settings, structured errors, logging, health checks and pytest. Create and run the initial migration. Include tests and report command output."

### Prompt 4 — Authentication and roles
"Implement Phase 3 only. Build secure login, refresh, logout, current-user and password-change APIs; role/permission checks; secure first-super-admin bootstrap CLI; Angular login/logout/session handling and protected route guards. Enforce authorization on the server. Add tests for all roles, expired tokens, revoked refresh tokens and cross-role access."

### Prompt 5 — Public website
"Implement Phase 4 only. Build the CRAC COMPUTER public website with responsive Home, About, Courses, Course Details, Internship, Admissions/Enquiry, Contact, Student Login and Certificate Verification pages. Public course content and enquiry submission must use the API. Use the supplied institute identity/address only; use placeholders for unknown phone/email/logo and label all demo content. Add SEO and accessibility."

### Prompt 6 — Admin dashboard
"Implement Phase 5 only. Create the responsive management app shell and role-aware dashboard. Add API-driven metrics, navigation, date filters, activity feed, institute settings and audit-log view. Ensure no fake metrics are shown in non-demo mode. Add loading, empty and error states."

### Prompt 7 — Student, course, batch and teacher modules
"Implement Phase 6 only. Build backend models/migrations/services/endpoints/tests for students, courses, batches, enrolments and teachers/staff. Then build Angular screens and forms with search, filters, pagination and profile tabs. Enforce role permissions, unique admission identifiers, archival rules and batch capacity."

### Prompt 8 — Fees and installments
"Before coding, explain and validate the proposed fee/payment schema against CLAUDE.md. Then implement Phase 7: enrolment-specific fee plans, installment schedule, partial payments, payment allocations, receipts, reversals/refunds and student fee portal. Use Decimal, database transactions and immutable posted payments. Add robust reconciliation, duplicate request, over-allocation and authorization tests. Never trust a browser-supplied balance."

### Prompt 9 — Attendance and assessments
"Implement Phase 8 only. Add batch attendance sessions, present/absent/late/excused records, teacher assignment restrictions, duplicate prevention, optional assessments/results and student views. Add backend and frontend tests."

### Prompt 10 — Certificates
"Implement Phase 9 only. Build certificate template management, preview, unique certificate number, issue/revoke/reissue audit trail, PDF generation, QR verification URL, public verification page and secure student download. Public verification must expose only approved minimal fields. Add tests for PDF creation, revoked certificates and IDOR/private-file access."

### Prompt 11 — Reports
"Implement Phase 10 only. Build daily/date-range collections, payment-method summary, student ledger, course-wise collections, outstanding/overdue, refunds/reversals and CSV/PDF exports. Reconcile report totals against the payment ledger and add tests for date boundaries and refunds."

### Prompt 12 — Security and deployment
"Implement Phase 11 only. Review the complete application against CLAUDE.md. Fix security issues, add rate limiting, secure headers, upload validation, audit coverage, backup/restore documentation, CI, production Dockerfiles and Nginx configuration. Run all backend tests, frontend tests, lint and production builds. Report only verified results and list remaining risks."

### Prompt 13 — User acceptance testing
"Perform Phase 12. Create synthetic test accounts for every role and a repeatable UAT checklist. Test student admission through enrolment, installment payments and receipts, overdue reports, attendance, certificate issue/download/verification/revocation, and role-based access. Test responsive layouts. Fix defects and produce an admin guide, teacher guide, student guide and release checklist."

### Prompt 14 — Future mobile API readiness
"Review the API as a future mobile-app contract. Ensure no browser-only assumptions, document token/session strategy for native clients, pagination, error schemas, upload/download flows and versioning. Generate an API integration guide and example requests. Do not build the mobile app in this phase."

## 17. Acceptance criteria

The initial release is acceptable only when:
- Public website is responsive and uses backend-managed course content.
- Enquiry forms create records visible to authorized staff.
- Admin can create courses, batches, teachers and students.
- Student can be enrolled in a course and assigned a fee plan.
- Installments, partial payments, receipts and outstanding balances reconcile correctly.
- Accountant can view date-filtered collection and due reports.
- Student login exposes only that student's own records.
- Teacher access is limited to assigned batches and permitted functions.
- Certificates can be generated, downloaded and publicly verified without exposing private data.
- Every protected API checks authorization server-side.
- Frontend and backend can be built/deployed independently.
- API documentation is available and suitable for future mobile integration.
- Tests, migrations, setup instructions and backup instructions are present.

## 18. Institute details to confirm before production

Keep these as configurable settings and do not fabricate them:
- Official logo and brand colours
- Contact phone and WhatsApp number
- Official email and website domain
- Course list, fees, durations, eligibility and syllabus
- Internship descriptions and duration
- Teacher names and designations
- Certificate signatory name/designation and signature image
- Institute registration/accreditation claims, if any
- Payment gateway provider and merchant account, if online payments are required
- Exact privacy/retention policy and consent wording
