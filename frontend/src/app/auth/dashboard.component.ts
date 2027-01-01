import { ChangeDetectorRef, Component, inject, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { AuthService } from './auth.service';
import {
  CategoryBreakdownItem,
  DashboardAnalytics,
  DashboardKpiCard,
  DashboardPeriod,
  ManagementService,
  TopCourseItem,
  TrendPoint,
} from './management.service';

interface DonutSegment {
  category: string;
  count: number;
  percentage: number;
  color: string;
  dasharray: string;
  dashoffset: string;
}

interface QuickAction {
  label: string;
  route: string;
  tone: 'yellow' | 'blue' | 'green' | 'purple';
  icon: 'student' | 'payment' | 'attendance' | 'certificate' | 'report' | 'batch' | 'course' | 'profile';
}

interface ChartPoint {
  x: number;
  y: number;
  label: string;
  valueLabel: string;
}

const DONUT_RADIUS = 45;
const DONUT_CIRCUMFERENCE = 2 * Math.PI * DONUT_RADIUS;
const DONUT_COLORS = ['#2563eb', '#16a34a', '#f59e0b', '#8b5cf6'];
const BAR_COLORS = ['blue', 'green', 'orange', 'purple-bar'];

@Component({
  selector: 'cr-dashboard',
  imports: [FormsModule, RouterLink],
  template: `
    <section class="dashboard-page">
      <!-- Welcome Banner -->
      <div class="welcome-banner">
        <div class="banner-content">
          <p class="banner-subtitle">Welcome to</p>
          <h1 class="banner-title">{{ analytics?.institute_name || 'CRAC COMPUTER' }}</h1>
          <p class="banner-desc">
            Your Destination for Quality Computer Education &amp; Skills Development
          </p>
          <a [routerLink]="exploreCoursesRoute" class="banner-cta">
            Explore Courses <span aria-hidden="true">&rarr;</span>
          </a>
        </div>
        <div class="banner-visual">
          <div class="banner-artwork" aria-hidden="true">
            <span class="tagline-script">Build Your<br />Bright Future</span>
            <svg viewBox="0 0 220 118" class="lab-svg" role="presentation">
              <defs>
                <linearGradient id="screenGrad" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0%" stop-color="#38bdf8" />
                  <stop offset="100%" stop-color="#1d4ed8" />
                </linearGradient>
              </defs>
              <rect x="8" y="14" width="124" height="76" rx="10" fill="rgba(255,255,255,0.16)" stroke="rgba(255,255,255,0.38)" />
              <rect x="18" y="24" width="104" height="52" rx="6" fill="url(#screenGrad)" opacity="0.88" />
              <rect x="28" y="34" width="44" height="6" rx="3" fill="#ffd21f" />
              <rect x="28" y="45" width="76" height="4" rx="2" fill="rgba(255,255,255,0.85)" />
              <rect x="28" y="54" width="60" height="4" rx="2" fill="rgba(255,255,255,0.65)" />
              <rect x="28" y="63" width="32" height="4" rx="2" fill="rgba(255,255,255,0.5)" />
              <rect x="52" y="90" width="36" height="8" rx="3" fill="rgba(255,255,255,0.32)" />
              <rect x="34" y="98" width="72" height="6" rx="3" fill="rgba(255,255,255,0.46)" />
              <circle cx="174" cy="48" r="22" fill="rgba(255,210,31,0.22)" />
              <path d="M174 30l24 11-24 11-24-11 24-11z" fill="#ffd21f" />
              <path d="M161 48v10c0 5 26 5 26 0V48" fill="none" stroke="#ffffff" stroke-width="2.6" stroke-linecap="round" />
              <rect x="148" y="76" width="54" height="24" rx="8" fill="rgba(255,255,255,0.16)" stroke="rgba(255,255,255,0.32)" />
              <rect x="158" y="84" width="34" height="4" rx="2" fill="#ffd21f" />
              <rect x="158" y="91" width="24" height="4" rx="2" fill="rgba(255,255,255,0.75)" />
            </svg>
          </div>
          @if (analytics?.institute_address) {
            <div class="location-badge">
              <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                <circle cx="12" cy="10" r="3" />
              </svg>
              <span>{{ analytics?.institute_address }}</span>
            </div>
          }
        </div>
      </div>

      @if (errorMessage) {
        <div class="status-banner error" role="alert">
          <span>{{ errorMessage }}</span>
          <button type="button" class="retry-btn" (click)="load()">Retry</button>
        </div>
      }

      @if (loading && !analytics) {
        <div class="metrics-grid" aria-busy="true" aria-label="Loading dashboard metrics">
          @for (n of skeletonCards; track n) {
            <div class="metric-card skeleton-card">
              <div class="skeleton-box icon"></div>
              <div class="metric-info">
                <div class="skeleton-box val"></div>
                <div class="skeleton-box lbl"></div>
              </div>
            </div>
          }
        </div>
      }

      @if (analytics) {
        <!-- KPI Cards -->
        <div class="metrics-grid" [class.refreshing]="loading">
          @for (card of analytics.kpis; track card.key) {
            <article [class]="'metric-card tone-' + card.tone">
              <div [class]="'metric-icon-wrap ' + card.tone" aria-hidden="true">
                @switch (card.key) {
                  @case ('total_students') {
                    <svg class="metric-icon-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
                      <circle cx="9" cy="7" r="4" />
                      <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
                      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
                    </svg>
                  }
                  @case ('total_collections') {
                    <svg class="metric-icon-svg" viewBox="0 0 24 24" aria-hidden="true">
                      <text x="12" y="19" text-anchor="middle" fill="currentColor" font-size="21" font-weight="700">&#8377;</text>
                    </svg>
                  }
                  @case ('courses_offered') {
                    <svg class="metric-icon-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                      <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
                      <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
                    </svg>
                  }
                  @case ('active_courses') {
                    <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2">
                      <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
                      <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
                    </svg>
                  }
                  @case ('published_courses') {
                    <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2">
                      <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
                      <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
                    </svg>
                  }
                  @case ('certificates_issued') {
                    <svg class="metric-icon-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                      <rect x="3" y="4" width="18" height="14" rx="2" />
                      <circle cx="12" cy="11" r="2.5" />
                      <path d="M9 18l-1 4 4-2 4 2-1-4" />
                    </svg>
                  }
                  @case ('my_certificates') {
                    <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2">
                      <rect x="3" y="4" width="18" height="14" rx="2" />
                      <circle cx="12" cy="11" r="2.5" />
                      <path d="M9 18l-1 4 4-2 4 2-1-4" />
                    </svg>
                  }
                  @case ('attendance_sessions') {
                    <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2">
                      <rect x="3" y="4" width="18" height="18" rx="2" />
                      <line x1="16" y1="2" x2="16" y2="6" />
                      <line x1="8" y1="2" x2="8" y2="6" />
                      <line x1="3" y1="10" x2="21" y2="10" />
                    </svg>
                  }
                  @case ('attendance_present') {
                    <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2">
                      <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
                      <polyline points="22 4 12 14.01 9 11.01" />
                    </svg>
                  }
                  @default {
                    <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2">
                      <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
                      <circle cx="9" cy="7" r="4" />
                      <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
                      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
                    </svg>
                  }
                }
              </div>

              <div class="metric-info">
                <div class="metric-header">
                  <strong class="metric-value">{{ card.value }}</strong>
                  @if (card.delta_percent !== null) {
                    <span
                      class="metric-trend"
                      [class.positive]="card.delta_percent > 0"
                      [class.negative]="card.delta_percent < 0"
                      [class.neutral]="card.delta_percent === 0"
                    >
                      {{ formatDelta(card.delta_percent) }}
                    </span>
                  }
                </div>
                <span class="metric-label">{{ card.key === 'total_collections' ? 'Net Collected' : card.label }}</span>
                @if (card.key === 'total_collections' && card.gross_value) {
                  <small class="metric-gross">Gross: {{ card.gross_value }}</small>
                }
              </div>

              @if (hasSparkline(card)) {
                <svg class="kpi-spark-svg" viewBox="0 0 120 36" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
                  <path [attr.d]="sparkAreaPath(card)" [class]="'spark-area ' + card.tone" />
                  <path [attr.d]="sparkLinePath(card)" [class]="'spark-line ' + card.tone" fill="none" stroke-width="2" />
                </svg>
              }
            </article>
          }
        </div>

        <!-- Middle Row: Overview Donut, Fee Collection Trend (finance roles only), Quick Actions -->
        <div class="dashboard-row" [class.two-col]="!analytics.can_view_finance">
          <!-- Institute Overview (Donut Chart) -->
          <div class="dash-card overview-card">
            <div class="card-header">
              <h3>
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#1456d9" stroke-width="2.2" aria-hidden="true">
                  <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
                  <circle cx="9" cy="7" r="4" />
                  <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
                  <path d="M16 3.13a4 4 0 0 1 0 7.75" />
                </svg>
                {{ overviewTitle }}
              </h3>
              <select
                class="period-select"
                aria-label="Dashboard period"
                [(ngModel)]="selectedPeriod"
                (ngModelChange)="onPeriodChange()"
              >
                <option value="this_month">This Month</option>
                <option value="last_month">Last Month</option>
                <option value="last_90_days">Last 90 Days</option>
                <option value="this_year">This Year</option>
              </select>
            </div>

            @if (donutSegments.length > 0) {
              <div class="overview-content">
                <div class="donut-chart-container">
                  <svg viewBox="0 0 120 120" class="donut-svg" role="img" aria-label="Students by category">
                    <circle cx="60" cy="60" r="45" class="donut-base" />
                    @for (seg of donutSegments; track seg.category) {
                      <circle
                        cx="60"
                        cy="60"
                        r="45"
                        class="donut-segment"
                        [attr.stroke]="seg.color"
                        [attr.stroke-dasharray]="seg.dasharray"
                        [attr.stroke-dashoffset]="seg.dashoffset"
                      >
                        <title>{{ seg.category }}: {{ seg.count }} ({{ seg.percentage }}%)</title>
                      </circle>
                    }
                  </svg>
                  <div class="donut-center">
                    <strong>{{ analytics.total_enrolled_students }}</strong>
                    <span>Students</span>
                  </div>
                </div>
                <ul class="legend-list">
                  @for (seg of donutSegments; track seg.category) {
                    <li>
                      <span class="legend-name">
                        <span class="dot" [style.background]="seg.color"></span>
                        {{ seg.category }}
                      </span>
                      <span class="pct">{{ formatPercent(seg.percentage) }}</span>
                    </li>
                  }
                </ul>
              </div>
            } @else {
              <div class="empty-chart-state">
                <div class="donut-chart-container muted-donut">
                  <svg viewBox="0 0 120 120" class="donut-svg" aria-hidden="true">
                    <circle cx="60" cy="60" r="45" class="donut-base" />
                  </svg>
                  <div class="donut-center">
                    <strong>{{ analytics.total_enrolled_students }}</strong>
                    <span>{{ isStudent ? 'Enrolments' : 'Students' }}</span>
                  </div>
                </div>
                <p class="empty-text">
                  {{ isStudent ? 'No course category breakdown available for student accounts.' : 'No data found.' }}
                </p>
              </div>
            }
          </div>

          <!-- Fee Collection Trend (visible ONLY to finance roles) -->
          @if (analytics.can_view_finance && analytics.collection_trend) {
            <div class="dash-card trend-card">
              <div class="card-header">
                <h3>
                  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#1456d9" stroke-width="2.2" aria-hidden="true">
                    <line x1="18" y1="20" x2="18" y2="10" />
                    <line x1="12" y1="20" x2="12" y2="4" />
                    <line x1="6" y1="20" x2="6" y2="14" />
                  </svg>
                  Fee Collection Trend
                </h3>
                <div class="chart-legend">
                  <span class="legend-item"><span class="line-dot blue"></span> Current</span>
                  <span class="legend-item"><span class="line-dot gray"></span> Previous</span>
                </div>
              </div>

              @if (hasTrendData) {
                <div class="chart-container">
                  <div class="y-axis" aria-hidden="true">
                    @for (tick of yAxisTicks; track $index) {
                      <span>{{ tick }}</span>
                    }
                  </div>
                  <div class="line-graph-area">
                    <svg viewBox="0 0 320 150" class="line-svg" role="img" aria-label="Fee collection trend line chart">
                      <defs>
                        <linearGradient id="trendAreaGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stop-color="#2563eb" stop-opacity="0.18" />
                          <stop offset="100%" stop-color="#2563eb" stop-opacity="0.01" />
                        </linearGradient>
                      </defs>
                      <line x1="0" y1="15" x2="320" y2="15" stroke="#edf1f5" stroke-dasharray="4" />
                      <line x1="0" y1="55" x2="320" y2="55" stroke="#edf1f5" stroke-dasharray="4" />
                      <line x1="0" y1="95" x2="320" y2="95" stroke="#edf1f5" stroke-dasharray="4" />
                      <line x1="0" y1="135" x2="320" y2="135" stroke="#e2e8f0" />

                      <path [attr.d]="previousLinePath" fill="none" stroke="#94a3b8" stroke-width="2" stroke-dasharray="5 5" />
                      <path [attr.d]="currentAreaPath" fill="url(#trendAreaGrad)" />
                      <path [attr.d]="currentLinePath" fill="none" stroke="#1d4ed8" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />

                      @for (pt of currentPoints; track pt.label) {
                        <circle [attr.cx]="pt.x" [attr.cy]="pt.y" r="5" fill="#1d4ed8" stroke="#fff" stroke-width="2">
                          <title>{{ pt.label }}: {{ pt.valueLabel }}</title>
                        </circle>
                      }
                    </svg>
                    <div class="x-axis">
                      @for (pt of analytics.collection_trend; track pt.label) {
                        <span>{{ pt.label }}</span>
                      }
                    </div>
                  </div>
                </div>
              } @else {
                <div class="empty-state-box">No data found.</div>
              }
            </div>
          }

          <!-- Quick Actions -->
          <div class="dash-card actions-card">
            <div class="card-header quick-header">
              <h3>
                <svg viewBox="0 0 24 24" width="18" height="18" fill="#f59e0b" aria-hidden="true">
                  <path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z" />
                </svg>
                Quick Actions
              </h3>
            </div>
            <div class="action-buttons">
              @for (action of quickActions; track action.label) {
                <a [routerLink]="action.route" class="action-btn" [class]="action.tone">
                  @switch (action.icon) {
                    @case ('student') {
                      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
                        <circle cx="8.5" cy="7" r="4" />
                        <line x1="20" y1="8" x2="20" y2="14" />
                        <line x1="23" y1="11" x2="17" y2="11" />
                      </svg>
                    }
                    @case ('payment') {
                      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
                        <rect x="2" y="5" width="20" height="14" rx="2" />
                        <path d="M2 10h20" />
                      </svg>
                    }
                    @case ('attendance') {
                      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
                        <rect x="3" y="4" width="18" height="18" rx="2" />
                        <line x1="16" y1="2" x2="16" y2="6" />
                        <line x1="8" y1="2" x2="8" y2="6" />
                        <line x1="3" y1="10" x2="21" y2="10" />
                      </svg>
                    }
                    @case ('certificate') {
                      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
                        <rect x="3" y="4" width="18" height="14" rx="2" />
                        <circle cx="12" cy="11" r="2.5" />
                        <path d="M9 18l-1 4 4-2 4 2-1-4" />
                      </svg>
                    }
                    @case ('report') {
                      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
                        <line x1="18" y1="20" x2="18" y2="10" />
                        <line x1="12" y1="20" x2="12" y2="4" />
                        <line x1="6" y1="20" x2="6" y2="14" />
                      </svg>
                    }
                    @case ('batch') {
                      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
                        <rect x="2" y="7" width="20" height="14" rx="2" />
                        <path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2" />
                      </svg>
                    }
                    @case ('course') {
                      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
                        <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
                      </svg>
                    }
                    @default {
                      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
                        <circle cx="12" cy="8" r="4" />
                        <path d="M4 20c0-4 3.6-7 8-7s8 3 8 7" />
                      </svg>
                    }
                  }
                  <span>{{ action.label }}</span>
                </a>
              }
            </div>
          </div>
        </div>

        <!-- Bottom Row: Recent Activities, Top Courses, Promo Banner -->
        <div class="dashboard-row bottom-row" [class.two-col]="isStudent">
          <!-- Recent Activities -->
          <div class="dash-card activities-card">
            <div class="card-header">
              <h3>
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#1456d9" stroke-width="2.2" aria-hidden="true">
                  <circle cx="12" cy="12" r="10" />
                  <polyline points="12 6 12 12 16 14" />
                </svg>
                Recent Activities
              </h3>
              @if (analytics.can_view_audit) {
                <a routerLink="/app/audit" class="view-all-link">View All &rarr;</a>
              }
            </div>

            @if (analytics.recent_activities.length > 0) {
              <div class="activities-list">
                @for (item of analytics.recent_activities; track item.id) {
                  <div class="activity-item">
                    <span class="act-icon" [class]="activityIconClass(item.kind)" aria-hidden="true">
                      @switch (item.kind) {
                        @case ('payment') {
                          <strong>&#8377;</strong>
                        }
                        @case ('student') {
                          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2">
                            <circle cx="12" cy="8" r="4" />
                            <path d="M4 20c0-4 3.6-7 8-7s8 3 8 7" />
                          </svg>
                        }
                        @case ('certificate') {
                          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2">
                            <rect x="3" y="4" width="18" height="14" rx="2" />
                            <circle cx="12" cy="11" r="2" />
                          </svg>
                        }
                        @case ('attendance') {
                          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2">
                            <rect x="3" y="4" width="18" height="18" rx="2" />
                            <line x1="3" y1="10" x2="21" y2="10" />
                          </svg>
                        }
                        @default {
                          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2">
                            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
                          </svg>
                        }
                      }
                    </span>
                    <div class="act-details">
                      <strong>{{ item.summary }}</strong>
                      <span class="act-time">{{ relativeTime(item.occurred_at) }}</span>
                    </div>
                  </div>
                }
              </div>
            } @else {
              <div class="empty-state-box">No data found.</div>
            }
          </div>

          <!-- Top Courses (hidden for students to avoid exposing institute enrolment counts) -->
          @if (!isStudent) {
            <div class="dash-card top-courses-card">
              <div class="card-header">
                <h3>
                  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#f59e0b" stroke-width="2.2" aria-hidden="true">
                    <path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6" />
                    <path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18" />
                    <path d="M4 22h16" />
                    <path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22" />
                    <path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22" />
                    <path d="M18 2H6v7a6 6 0 0 0 12 0V2Z" />
                  </svg>
                  Top Courses
                </h3>
                <a [routerLink]="analytics.can_view_finance ? '/app/reports' : '/app/courses'" class="view-all-link">
                  View Report &rarr;
                </a>
              </div>

              @if (analytics.top_courses.length > 0) {
                <div class="bar-chart-area" role="img" aria-label="Top courses by enrolment">
                  @for (course of analytics.top_courses; track course.course_id; let idx = $index) {
                    <div class="bar-column" [attr.title]="course.course_title">
                      <span class="bar-val">{{ course.enrolled_count }}</span>
                      <div
                        class="bar"
                        [class]="barColor(idx)"
                        [style.height.px]="barHeight(course)"
                      ></div>
                      <span class="bar-label">{{ shortCourseLabel(course) }}</span>
                    </div>
                  }
                </div>
              } @else {
                <div class="empty-state-box">No data found.</div>
              }
            </div>
          }

          <!-- Join Promo Card -->
          <div class="dash-card promo-card">
            <div class="promo-content">
              <h3>Join {{ analytics.institute_name || 'CRAC COMPUTER' }}</h3>
              <p>Get trained. Get certified. Get ahead.</p>
              <a routerLink="/admissions" class="promo-cta">Enquire Now &rarr;</a>
            </div>
            <div class="promo-image" aria-hidden="true">
              <svg viewBox="0 0 120 90" class="promo-svg">
                <path d="M60 14l48 21-48 21-48-21 48-21z" fill="#ffd21f" />
                <path d="M34 45v15c0 9 52 9 52 0V45" fill="none" stroke="#ffffff" stroke-width="3.5" stroke-linecap="round" />
                <line x1="100" y1="38" x2="100" y2="62" stroke="#ffd21f" stroke-width="3" stroke-linecap="round" />
                <circle cx="100" cy="64" r="4" fill="#ffd21f" />
              </svg>
            </div>
          </div>
        </div>
      }
    </section>
  `,
})
export class DashboardComponent implements OnInit {
  private readonly auth = inject(AuthService);
  private readonly management = inject(ManagementService);
  private readonly cdr = inject(ChangeDetectorRef);

  readonly skeletonCards = [1, 2, 3, 4];

  selectedPeriod: DashboardPeriod = 'this_month';
  analytics: DashboardAnalytics | null = null;
  loading = true;
  errorMessage = '';

  donutSegments: DonutSegment[] = [];
  currentPoints: ChartPoint[] = [];
  currentLinePath = '';
  currentAreaPath = '';
  previousLinePath = '';
  yAxisTicks: string[] = [];
  hasTrendData = false;

  get role(): string {
    return this.auth.currentUser?.role ?? '';
  }

  get isStudent(): boolean {
    return this.role === 'student';
  }

  get isTeacher(): boolean {
    return this.role === 'teacher';
  }

  get exploreCoursesRoute(): string {
    return this.isStudent ? '/courses' : '/app/courses';
  }

  get overviewTitle(): string {
    if (this.isStudent) {
      return 'My Overview';
    }
    if (this.isTeacher) {
      return 'Batch Overview';
    }
    return 'Institute Overview';
  }

  get quickActions(): QuickAction[] {
    if (this.role === 'super_admin' || this.role === 'admin') {
      return [
        { label: 'Register New Student', route: '/app/students', tone: 'yellow', icon: 'student' },
        { label: 'Record Payment', route: '/app/fees', tone: 'blue', icon: 'payment' },
        { label: 'Mark Attendance', route: '/app/attendance', tone: 'green', icon: 'attendance' },
        { label: 'Generate Certificate', route: '/app/certificates', tone: 'purple', icon: 'certificate' },
      ];
    }
    if (this.role === 'accountant') {
      return [
        { label: 'View Students', route: '/app/students', tone: 'yellow', icon: 'student' },
        { label: 'Record Payment', route: '/app/fees', tone: 'blue', icon: 'payment' },
        { label: 'Financial Reports', route: '/app/reports', tone: 'green', icon: 'report' },
        { label: 'Manage Courses', route: '/app/courses', tone: 'purple', icon: 'course' },
      ];
    }
    if (this.role === 'teacher') {
      return [
        { label: 'View Students', route: '/app/students', tone: 'yellow', icon: 'student' },
        { label: 'Manage Batches', route: '/app/batches', tone: 'blue', icon: 'batch' },
        { label: 'Mark Attendance', route: '/app/attendance', tone: 'green', icon: 'attendance' },
        { label: 'View Courses', route: '/app/courses', tone: 'purple', icon: 'course' },
      ];
    }
    return [
      { label: 'My Profile', route: '/app/my-profile', tone: 'yellow', icon: 'profile' },
      { label: 'My Fees', route: '/app/my-fees', tone: 'blue', icon: 'payment' },
      { label: 'My Attendance', route: '/app/my-attendance', tone: 'green', icon: 'attendance' },
      { label: 'My Certificates', route: '/app/my-certificates', tone: 'purple', icon: 'certificate' },
    ];
  }

  ngOnInit(): void {
    this.load();
  }

  onPeriodChange(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.errorMessage = '';
    this.management.getDashboardAnalytics(this.selectedPeriod).subscribe({
      next: (data) => {
        this.analytics = data;
        this.buildDonut(data.category_breakdown);
        this.buildTrendChart(data.collection_trend ?? [], Number(data.trend_max_amount ?? 0));
        this.loading = false;
        this.cdr.markForCheck();
      },
      error: () => {
        this.errorMessage = 'Unable to load dashboard data.';
        this.loading = false;
        this.cdr.markForCheck();
      },
    });
  }

  formatDelta(delta: number): string {
    if (delta > 0) {
      return `↑ ${Math.round(delta)}%`;
    }
    if (delta < 0) {
      return `↓ ${Math.abs(Math.round(delta))}%`;
    }
    return '0%';
  }

  formatPercent(pct: number): string {
    return `${Number.isInteger(pct) ? pct : pct.toFixed(1)}%`;
  }

  hasSparkline(card: DashboardKpiCard): boolean {
    return card.sparkline.length >= 2 && card.sparkline.some((v) => v > 0);
  }

  sparkLinePath(card: DashboardKpiCard): string {
    const pts = this.computeSparkPoints(card.sparkline);
    return pts.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ');
  }

  sparkAreaPath(card: DashboardKpiCard): string {
    const pts = this.computeSparkPoints(card.sparkline);
    if (!pts.length) {
      return '';
    }
    const line = pts.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ');
    return `${line} L 120 36 L 0 36 Z`;
  }

  barColor(index: number): string {
    return BAR_COLORS[index % BAR_COLORS.length];
  }

  barHeight(course: TopCourseItem): number {
    return Math.max(12, Math.round((course.percentage / 100) * 108));
  }

  shortCourseLabel(course: TopCourseItem): string {
    const title = course.course_title.trim();
    if (title.length <= 12) {
      return title;
    }
    return course.course_code;
  }

  activityIconClass(kind: string): string {
    switch (kind) {
      case 'student':
        return 'blue-bg';
      case 'payment':
        return 'green-bg';
      case 'certificate':
        return 'purple-bg';
      case 'attendance':
        return 'orange-bg';
      default:
        return 'slate-bg';
    }
  }

  relativeTime(isoString: string): string {
    const timestamp = Date.parse(isoString);
    if (Number.isNaN(timestamp)) {
      return '';
    }
    const diffSeconds = Math.floor((Date.now() - timestamp) / 1000);
    if (diffSeconds < 60) {
      return 'Just now';
    }
    const diffMinutes = Math.floor(diffSeconds / 60);
    if (diffMinutes < 60) {
      return `${diffMinutes} min ago`;
    }
    const diffHours = Math.floor(diffMinutes / 60);
    if (diffHours < 24) {
      return `${diffHours} ${diffHours === 1 ? 'hour' : 'hours'} ago`;
    }
    const diffDays = Math.floor(diffHours / 24);
    if (diffDays < 7) {
      return `${diffDays} ${diffDays === 1 ? 'day' : 'days'} ago`;
    }
    return new Date(timestamp).toLocaleDateString('en-IN', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    });
  }

  private computeSparkPoints(values: number[]): { x: number; y: number }[] {
    const maxVal = Math.max(...values, 1);
    const stepX = values.length > 1 ? 120 / (values.length - 1) : 120;
    return values.map((val, idx) => ({
      x: idx * stepX,
      y: 30 - (Math.max(val, 0) / maxVal) * 22,
    }));
  }

  private buildDonut(items: CategoryBreakdownItem[]): void {
    if (!items.length) {
      this.donutSegments = [];
      return;
    }
    let offset = 0;
    this.donutSegments = items.map((item, idx) => {
      const length = (item.percentage / 100) * DONUT_CIRCUMFERENCE;
      const seg: DonutSegment = {
        category: item.category,
        count: item.count,
        percentage: item.percentage,
        color: DONUT_COLORS[idx % DONUT_COLORS.length],
        dasharray: `${length.toFixed(2)} ${DONUT_CIRCUMFERENCE.toFixed(2)}`,
        dashoffset: `${(-offset).toFixed(2)}`,
      };
      offset += length;
      return seg;
    });
  }

  private buildTrendChart(points: TrendPoint[], rawMax: number): void {
    const hasValues = points.some(
      (p) => Number(p.current_amount) > 0 || Number(p.previous_amount) > 0,
    );
    this.hasTrendData = hasValues;
    if (!points.length || !hasValues) {
      this.currentPoints = [];
      this.currentLinePath = '';
      this.currentAreaPath = '';
      this.previousLinePath = '';
      this.yAxisTicks = [];
      return;
    }

    const niceMax = this.niceScaleMax(rawMax);
    this.yAxisTicks = [
      this.formatAxisAmount(niceMax),
      this.formatAxisAmount((niceMax * 2) / 3),
      this.formatAxisAmount(niceMax / 3),
      '₹0',
    ];

    const left = 18;
    const right = 302;
    const top = 15;
    const bottom = 135;
    const usableW = right - left;
    const usableH = bottom - top;
    const stepX = points.length > 1 ? usableW / (points.length - 1) : 0;

    const toY = (val: number): number => bottom - (Math.max(val, 0) / niceMax) * usableH;

    this.currentPoints = points.map((p, idx) => {
      const cur = Number(p.current_amount);
      return {
        x: left + idx * stepX,
        y: toY(cur),
        label: p.label,
        valueLabel: new Intl.NumberFormat('en-IN', {
          style: 'currency',
          currency: 'INR',
          maximumFractionDigits: 0,
        }).format(cur),
      };
    });

    this.currentLinePath = this.currentPoints
      .map((pt, idx) => `${idx === 0 ? 'M' : 'L'} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
      .join(' ');
    const last = this.currentPoints[this.currentPoints.length - 1];
    const first = this.currentPoints[0];
    this.currentAreaPath = `${this.currentLinePath} L ${last.x.toFixed(1)} ${bottom} L ${first.x.toFixed(1)} ${bottom} Z`;

    this.previousLinePath = points
      .map((p, idx) => {
        const x = left + idx * stepX;
        const y = toY(Number(p.previous_amount));
        return `${idx === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`;
      })
      .join(' ');
  }

  private niceScaleMax(rawMax: number): number {
    if (rawMax <= 0) {
      return 1000;
    }
    const magnitude = Math.pow(10, Math.floor(Math.log10(rawMax)));
    const normalized = rawMax / magnitude;
    let ceilFactor = 10;
    if (normalized <= 1.5) {
      ceilFactor = 1.5;
    } else if (normalized <= 3) {
      ceilFactor = 3;
    } else if (normalized <= 5) {
      ceilFactor = 5;
    } else if (normalized <= 7.5) {
      ceilFactor = 7.5;
    }
    return ceilFactor * magnitude;
  }

  private formatAxisAmount(value: number): string {
    if (value >= 100000) {
      const lakhs = value / 100000;
      return `₹${Number.isInteger(lakhs) ? lakhs : lakhs.toFixed(1)}L`;
    }
    if (value >= 1000) {
      const k = value / 1000;
      return `₹${Number.isInteger(k) ? k : k.toFixed(1)}K`;
    }
    return `₹${Math.round(value)}`;
  }
}
