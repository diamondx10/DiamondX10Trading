// Fetch wrapper for the dx10 backend (same origin, /api/*).
export interface DeskStatus { desk: string; equity: number | null; open_positions: number }
export interface Status { equity: number | null; capital: number; drawdown_pct: number | null; kill_switch_on: boolean; mt5_ok: boolean; telegram_ready: boolean; live_running: boolean; listener_running: boolean; verdict_watch_running: boolean; desks: DeskStatus[] }
export interface Position { desk: string; symbol: string; direction: string; entry: number; sl: number | null; tp: number | null; volume: number; unrealised_pnl: number | null; opened: string }
// Portfolio risk report (GET /api/portfolio-risk): same numbers as the
// `portfolio-risk` CLI. Read-only; no order placement.
export interface PortfolioExposure { symbol: string; desk: string; direction: string; volume: number; price: number | null; notional_usd: number; signed_notional_usd: number }
// VaR / MC co the la null khi co vi the nhung chua du lich su gia
// chung de tinh (engine tra None kem warning); empty state tra 0.0.
export interface PortfolioVaR { parametric_95: number | null; parametric_cvar_95: number | null; historical_95: number | null; historical_cvar_95: number | null; mc_95: number | null; mc_cvar_95: number | null; limit_usd: number; limit_pct: number; breached: boolean }
export interface PortfolioMc { paths: number | null; seed: number | null; horizon_days: number; mean_pnl: number | null; sd_pnl: number | null; p5: number | null; p50: number | null; p95: number | null; prob_breach_drawdown_pct: number | null }
export interface ComponentVaR { symbol: string; desk: string; var_usd: number; share_pct: number }
export interface StressCase { name: string; pnl_usd: number; pnl_pct: number; breaches_drawdown: boolean }
export interface PortfolioRiskReport {
  has_positions: boolean
  demo: boolean
  equity_usd: number
  symbols: string[]
  exposures: PortfolioExposure[]
  var: PortfolioVaR
  mc: PortfolioMc
  component_var: ComponentVaR[]
  concentration: { largest_symbol: string | null; largest_share_pct: number | null }
  stress: StressCase[]
  warnings: string[]
  notes: string[]
}
export async function fetchPortfolioRisk(): Promise<PortfolioRiskReport> {
  return apiGet<PortfolioRiskReport>('/api/portfolio-risk')
}
export interface Signal { symbol: string; action: string; rsi: number | null; atr: number | null; patterns: string[]; regime: string | null }
export interface SynthesisItem { symbol: string; ta_action: string; fa_direction: string | null; fa_confidence: number | null; recommendation: string; size_factor: number | null; verdict_age_hours: number | null; rationale: string }
export interface TaLiveFa { direction: string | null; confidence: number | null; factor: number | null; blocked: boolean | null; status: string | null }
export interface TaLiveAi { win_prob: number | null; blocked: boolean | null }
export interface TaLiveGates { kill_switch: boolean | null; session: boolean | null; market_closed: boolean | null; margin: boolean | null; trade_allowed: boolean | null }
export interface TaLiveIndicators { sma10: number | null; sma30: number | null; rsi: number | null; adx: number | null; atr_pct: number | null; h1_trend: string | null }
export interface TaLiveRecord { desk: string; symbol: string; updated_utc: string | null; cycle_time_utc: string | null; stamp: string | null; indicators: TaLiveIndicators; ta_signal: string | null; ta_reason: string | null; fa: TaLiveFa | null; ai: TaLiveAi | null; gates: TaLiveGates; decision: string | null; reason: string | null; price: number | null; sl: number | null; tp: number | null; volume: number | null; risk_usd: number | null; pending_order_id: string | null }
export interface TaLiveResponse { desk: string; record: TaLiveRecord | null }
export interface PendingOrder { id: string; desk: string; manager: string; symbol: string; action: string; entry: number; sl: number | null; tp: number | null; volume: number; risk_usd: number | null; status: string; created_utc: string; expires_utc: string; ticket: number | null }
export interface DecisionRow { time: string; symbol: string; action: string; reason: string; desk: string; manager: string }
export interface Briefing { desk: string; file: string; name: string; created: string; path: string }
export interface Verdict { desk: string; analyst: string; direction: string; confidence: number | null; drivers: string[]; risks: string[]; note: string; created_utc: string; age_hours: number | null }
export interface Article { title: string; url: string; source: string; tier: number | string; published: string }
// Bar time: epoch GIÂY (int) tu backend (DataFeed contract) hoac
// chuoi ISO — CandleChart xu ly ca hai (xem component).
export interface Bar { time: string | number; open: number; high: number; low: number; close: number }
export interface MuseJob { status: 'sending' | 'sent' | 'verdict_stored' | 'timeout' | 'error'; verdict: Record<string, unknown> | null; reason: string }
// Analysis feed (homepage): GET /api/posts, POST /api/posts, POST /api/publish.
// Every post carries a conclusion (action BUY/SELL/NEUTRAL). The backend
// sends a Telegram summary whenever the conclusion is BUY or SELL.
export interface Post {
  id: string
  created_utc: string
  desk: string
  analyst: string
  symbol: string
  action: 'BUY' | 'SELL' | 'NEUTRAL'
  confidence: number | null
  summary: string
  drivers: string[]
  risks: string[]
  entry: number | null
  sl: number | null
  tp: number | null
  source: string
  verdict_created_utc: string | null
  // Set when the post was published in TEST mode (news.test_mode):
  // the feed shows a [TEST] badge and Telegram carries a "[TEST] "
  // prefix. Absent (undefined) on ordinary posts.
  test_mode?: boolean
}
export interface PostsResponse { posts: Post[] }
export interface PostCreate {
  desk: string
  symbol: string
  action: string
  summary: string
  confidence?: number | null
  entry?: number | null
  sl?: number | null
  tp?: number | null
  drivers?: string[]
  risks?: string[]
}

export async function fetchPosts(limit = 20, desk?: string): Promise<PostsResponse> {
  const q = new URLSearchParams({ limit: String(limit) })
  if (desk) q.set('desk', desk)
  return apiGet<PostsResponse>(`/api/posts?${q.toString()}`)
}

// News cards on the feed (homepage): GET /api/news-cards. A card is a
// news item the team follows; `impact` is Muse's per-item impact
// analysis, null while the analysis is still awaited (rule 58).
export interface NewsCardImpact {
  impact: string | null
  direction: string | null
  confidence: number | null
  summary: string | null
  affected_symbol: string | null
  verdict_created_utc: string | null
}
export interface NewsCard {
  id: string
  title: string
  link: string
  source: string
  summary: string | null
  tier: number
  desk: string
  analyst: string
  published_utc: string
  created_utc: string
  impact: NewsCardImpact | null
  // Same [TEST] marking as Post.test_mode, when the backend sets it.
  test_mode?: boolean
}
export interface NewsCardsResponse { cards: NewsCard[] }

export async function fetchNewsCards(limit = 50, desk?: string): Promise<NewsCardsResponse> {
  const q = new URLSearchParams({ limit: String(limit) })
  if (desk) q.set('desk', desk)
  return apiGet<NewsCardsResponse>(`/api/news-cards?${q.toString()}`)
}

// Load news now (all desks, same as the `news --all` CLI): fetches
// market news and posts new cards to the feed immediately.
export interface NewsFetchResult { fetched: number; matched: number; new: number; cards_created: number; errors: string[] }
export async function fetchNewsNow(): Promise<NewsFetchResult> {
  return apiPost<NewsFetchResult>('/api/news-fetch', {})
}

// Fetch now — one on-demand scoring run (same scoring pipeline as
// the cron slot): fetch gold news + spot price, score + hysteresis,
// validate, post new cards. PREVIEW ONLY since rule 100: the scored
// verdict is returned for display but NEVER stored — the official
// FA verdict comes from the analyst pipeline / verdict-watch.
// No Telegram from this path.
export interface FetchNowResult { direction: string; confidence: number; score: number; score_adj: number; articles: number; price: number | null; verdict_stored: boolean; preview: boolean; cards_created: number; errors: string[] }
export async function fetchNow(): Promise<FetchNowResult> {
  return apiPost<FetchNowResult>('/api/fetch-now', {})
}

// News TEST mode (news.test_mode in config.yaml): when on, every
// qualifying item is published with test_mode=true and its Telegram
// message carries a "[TEST] " prefix.
export interface NewsTestMode { test_mode: boolean }
export async function getNewsTestMode(): Promise<NewsTestMode> {
  return apiGet<NewsTestMode>('/api/news-test-mode')
}
export async function setNewsTestMode(test_mode: boolean): Promise<NewsTestMode> {
  return apiPost<NewsTestMode>('/api/news-test-mode', { test_mode })
}

// Auto-fetch (background loop in the server, rule 60): when on, the
// server fetches news every interval_min minutes even with the
// browser closed, and posts new cards. Never sends Telegram itself.
export interface NewsAutoFetchState { enabled: boolean; interval_min: number; last_fetch_utc: string | null; next_fetch_utc: string | null }
export async function getNewsAutoFetch(): Promise<NewsAutoFetchState> {
  return apiGet<NewsAutoFetchState>('/api/news-auto-fetch')
}
export async function setNewsAutoFetch(enabled: boolean, interval_min: number): Promise<NewsAutoFetchState> {
  return apiPost<NewsAutoFetchState>('/api/news-auto-fetch', { enabled, interval_min })
}

export async function createPost(body: PostCreate): Promise<{ post: Post }> {
  return apiPost<{ post: Post }>('/api/posts', body)
}

export async function publishPosts(desk?: string, symbol?: string): Promise<PostsResponse> {
  const body: Record<string, string> = {}
  if (desk) body.desk = desk
  if (symbol) body.symbol = symbol
  return apiPost<PostsResponse>('/api/publish', body)
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try { const j = await res.json(); detail = j.detail || j.reason || detail } catch { /* keep default */ }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

// ---- OTP auth + manager console + terminal logs ----
// Auth uses an httpOnly cookie ("dx10_session") set by the backend on a
// successful verify; the browser sends it automatically afterwards. The OTP
// itself is never present in any response and is never logged here.
export interface AuthStatus { authenticated: boolean }
export interface OtpRequestResult { sent: boolean; fallback?: string; reason?: string }
export interface LiveState { running: boolean; mode: string | null; started: string | null }
export interface ListenerState { running: boolean }
export interface VerdictWatchState { running: boolean }
export interface ActionResult { ok: boolean; reason: string }
export type LogProcess = 'live' | 'listener' | 'diagnostics' | 'verdict-watch'
export interface LogResponse { process: string; running: boolean; started_utc: string | null; exit_code: number | null; lines: string[]; total: number }

export interface OtpFailure extends Error {
  code?: string
  retryAfter?: number
}

function otpError(message: string, code?: string, retryAfter?: number): OtpFailure {
  const e = new Error(message) as OtpFailure
  e.code = code
  e.retryAfter = retryAfter
  return e
}

export async function getAuthStatus(): Promise<AuthStatus> {
  return apiGet<AuthStatus>('/api/auth/status')
}

export async function requestOtp(): Promise<OtpRequestResult> {
  const res = await fetch('/api/auth/request-otp', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({}),
  })
  const body = (await res.json().catch(() => ({}))) as Record<string, unknown>
  if (res.status === 429) {
    const retryAfter = typeof body.retry_after === 'number' ? body.retry_after : 60
    throw otpError(`HTTP 429`, 'cooldown', retryAfter)
  }
  if (!res.ok) {
    throw otpError(typeof body.reason === 'string' ? body.reason : `HTTP ${res.status}`, 'send_failed')
  }
  return body as unknown as OtpRequestResult
}

export async function verifyOtp(code: string): Promise<void> {
  const res = await fetch('/api/auth/verify-otp', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code }),
  })
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as Record<string, unknown>
    const reason = typeof body.reason === 'string' ? body.reason : `HTTP ${res.status}`
    throw otpError(reason, reason)
  }
}

export async function signOut(): Promise<void> {
  await apiPost('/api/auth/sign-out')
}

export async function startLive(mode: 'recommend' | 'auto', desk = 'xauusd'): Promise<ActionResult> {
  return apiPost<ActionResult>('/api/live/start', { mode, desk })
}
export async function stopLive(): Promise<ActionResult> {
  return apiPost<ActionResult>('/api/live/stop')
}
export async function getLive(): Promise<LiveState> {
  return apiGet<LiveState>('/api/live')
}
export async function startListener(): Promise<ActionResult> {
  return apiPost<ActionResult>('/api/listener/start')
}
export interface StartAllResult { live: ActionResult; listener: ActionResult; 'verdict-watch': ActionResult }
export async function startAll(): Promise<StartAllResult> {
  return apiPost<StartAllResult>('/api/start-all')
}
export async function stopListener(): Promise<ActionResult> {
  return apiPost<ActionResult>('/api/listener/stop')
}
export async function getListener(): Promise<ListenerState> {
  return apiGet<ListenerState>('/api/listener')
}
export async function getVerdictWatch(): Promise<VerdictWatchState> {
  return apiGet<VerdictWatchState>('/api/verdict-watch')
}
export async function startVerdictWatch(): Promise<ActionResult> {
  return apiPost<ActionResult>('/api/verdict-watch/start')
}
export async function stopVerdictWatch(): Promise<ActionResult> {
  return apiPost<ActionResult>('/api/verdict-watch/stop')
}
export async function runDiagnostics(): Promise<ActionResult> {
  return apiPost<ActionResult>('/api/diagnostics')
}
export async function telegramTest(): Promise<ActionResult> {
  return apiPost<ActionResult>('/api/telegram-test')
}
export async function toggleKillSwitch(on: boolean): Promise<unknown> {
  return apiPost('/api/kill-switch', { on })
}
export async function fetchLogs(process: LogProcess, after: number): Promise<LogResponse> {
  return apiGet<LogResponse>(`/api/logs?process=${process}&after=${after}`)
}

export async function apiGet<T>(path: string): Promise<T> {
  const res = await fetch(path)
  return handle<T>(res)
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  return handle<T>(res)
}

export const DESKS = ['forex', 'xauusd', 'crypto', 'us_securities'] as const
export const DESK_LABELS: Record<string, string> = { forex: 'Forex', xauusd: 'Gold', crypto: 'Crypto', us_securities: 'Securities' }

export function fmtNum(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return v.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}
export function fmtUsd(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  const sign = v < 0 ? '-' : ''
  return `${sign}$${Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}
export function fmtPct(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  return `${v.toFixed(2)}%`
}
