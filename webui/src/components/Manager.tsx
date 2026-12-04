// Manager tab — the landing view after sign-in. Status cards from
// GET /api/status plus controls for Live (recommend mode), the Telegram
// listener, system diagnostics, a Telegram test message and the kill
// switch. Each button reports the backend's result reason.
import { useEffect, useState } from 'react'
import {
  apiGet, fmtUsd, getListener, getLive, getNewsTestMode, getVerdictWatch,
  runDiagnostics, setNewsTestMode, startAll, startListener, startLive,
  startVerdictWatch, stopListener, stopLive, stopVerdictWatch, telegramTest,
  toggleKillSwitch, type ActionResult, type LiveState, type ListenerState,
  type Status, type VerdictWatchState,
} from '../api'
import { useI18n } from '../i18n'
import LogViewer from './LogViewer'
import { Err, Loading, StatusDot, useFetch } from './shared'

export default function Manager() {
  const { t } = useI18n()
  const { data, loading, error, reload } = useFetch(() => apiGet<Status>('/api/status'))
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  const [live, setLive] = useState<LiveState | null>(null)
  const [listener, setListener] = useState<ListenerState | null>(null)
  const [verdictWatch, setVerdictWatch] = useState<VerdictWatchState | null>(null)
  const [testMode, setTestMode] = useState<boolean | null>(null)

  // Trang thai tien trinh (live/listener/verdict-watch) load ngay khi
  // mo tab — truoc day chi load khi bam Refresh nen card chay/dung
  // khong hien dung luc mo trang (loi web UI 2026-12-04).
  useEffect(() => { refreshLive() }, [])

  // Che do TEST cho tin tuc (news.test_mode, quy tac 59): doc 1 lan
  // khi mo tab; bat/tat thi POST ngay (luu vao config.yaml).
  useEffect(() => {
    let cancelled = false
    getNewsTestMode()
      .then((r) => { if (!cancelled) setTestMode(r.test_mode) })
      .catch(() => { if (!cancelled) setTestMode(null) })
    return () => { cancelled = true }
  }, [])

  async function act(label: string, fn: () => Promise<ActionResult | unknown>) {
    setBusy(label); setMsg(null)
    try {
      const r = await fn()
      const reason = (r as ActionResult | null)?.reason
      setMsg(reason ? `${label}: ${reason}` : `${label}: ${t('common.ok')}`)
      reload()
    } catch (e) {
      setMsg(`${label} ${t('common.failed')}: ${e instanceof Error ? e.message : String(e)}`)
    } finally {
      setBusy('')
    }
  }

  async function refreshLive() {
    try {
      setLive(await getLive())
      setListener(await getListener())
      setVerdictWatch(await getVerdictWatch())
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e))
    }
  }

  if (loading) return <Loading />
  if (error || !data) return <Err message={error ?? t('common.empty')} onRetry={reload} />
  const s = data

  return (
    <div>
      <div className="card">
        <h2>{t('mgr.title')}</h2>
        <p className="muted">{t('mgr.subtitle')}</p>
      </div>
      {msg && <div className="notice">{msg}</div>}
      <div className="grid">
        <div className="card">
          <div className="stat-label">{t('mgr.mt5')}</div>
          <StatusDot on={s.mt5_ok} label={s.mt5_ok ? t('mgr.connected') : t('mgr.notConnected')} />
        </div>
        <div className="card">
          <div className="stat-label">{t('mgr.live')}</div>
          <StatusDot on={s.live_running} label={s.live_running ? t('mgr.running') : t('mgr.stopped')} />
          {live?.mode && <div className="stat-sub">{live.mode}</div>}
        </div>
        <div className="card">
          <div className="stat-label">{t('mgr.listener')}</div>
          <StatusDot on={s.listener_running} label={s.listener_running ? t('mgr.running') : t('mgr.stopped')} />
        </div>
        <div className="card">
          <div className="stat-label">{t('mgr.verdictWatch')}</div>
          <StatusDot on={s.verdict_watch_running} label={s.verdict_watch_running ? t('mgr.running') : t('mgr.stopped')} />
        </div>
        <div className="card">
          <div className="stat-label">{t('mgr.telegram')}</div>
          <StatusDot on={s.telegram_ready} label={s.telegram_ready ? t('mgr.configured') : t('mgr.notConfigured')} />
        </div>
        <div className="card">
          <div className="stat-label">{t('mgr.killSwitch')}</div>
          <div className="stat-value" style={{ fontSize: 20, color: s.kill_switch_on ? 'var(--red)' : 'inherit' }}>
            {s.kill_switch_on ? t('mgr.on') : t('mgr.off')}
          </div>
        </div>
        <div className="card">
          <div className="stat-label">{t('mgr.equity')}</div>
          <div className="stat-value">{fmtUsd(s.equity)}</div>
        </div>
      </div>

      <div className="card">
        <h2>{t('mgr.controls')}</h2>
        <p className="muted small">{t('mgr.modeRecommend')}</p>
        <div style={{ marginBottom: 12 }}>
          <button className="btn" disabled={busy !== '' || (s.live_running && s.listener_running && s.verdict_watch_running)} onClick={() => act(t('mgr.startAll'), async () => {
            const r = await startAll()
            return { ok: r.live.ok && r.listener.ok && r['verdict-watch'].ok, reason: `${t('mgr.live')}: ${r.live.reason} · ${t('mgr.listener')}: ${r.listener.reason} · ${t('mgr.verdictWatch')}: ${r['verdict-watch'].reason}` }
          })}>{t('mgr.startAll')}</button>
        </div>
        <div className="btn-row">
          <button className="btn" disabled={busy !== '' || s.live_running} onClick={() => act(t('mgr.startLive'), async () => {
            const r = await startLive('recommend', 'xauusd')
            if (!r.ok) throw new Error(r.reason)
            return r
          })}>{t('mgr.startLive')}</button>
          <button className="btn secondary" disabled={busy !== '' || !s.live_running} onClick={() => act(t('mgr.stopLive'), stopLive)}>{t('mgr.stopLive')}</button>
          <button className="btn secondary" disabled={busy !== '' || s.listener_running} onClick={() => act(t('mgr.startListener'), async () => {
            const r = await startListener()
            if (!r.ok) throw new Error(r.reason)
            return r
          })}>{t('mgr.startListener')}</button>
          <button className="btn secondary" disabled={busy !== '' || !s.listener_running} onClick={() => act(t('mgr.stopListener'), stopListener)}>{t('mgr.stopListener')}</button>
          <button className="btn secondary" disabled={busy !== '' || s.verdict_watch_running} onClick={() => act(t('mgr.startVerdictWatch'), async () => {
            const r = await startVerdictWatch()
            if (!r.ok) throw new Error(r.reason)
            return r
          })}>{t('mgr.startVerdictWatch')}</button>
          <button className="btn secondary" disabled={busy !== '' || !s.verdict_watch_running} onClick={() => act(t('mgr.stopVerdictWatch'), stopVerdictWatch)}>{t('mgr.stopVerdictWatch')}</button>
          <button className="btn secondary" disabled={busy !== ''} onClick={() => act(t('mgr.runDiagnostics'), async () => {
            const r = await runDiagnostics()
            if (!r.ok) throw new Error(r.reason)
            return r
          })}>{t('mgr.runDiagnostics')}</button>
          <button className="btn secondary" disabled={busy !== ''} onClick={() => act(t('mgr.telegramTest'), telegramTest)}>{t('mgr.telegramTest')}</button>
          <button className="btn secondary" disabled={busy !== ''} onClick={async () => { await refreshLive(); reload() }}>{t('mgr.refresh')}</button>
        </div>
        {(live || listener || verdictWatch) && (
          <p className="muted" style={{ marginTop: 12 }}>
            Live: {live ? (live.running ? `${t('mgr.running')} (${live.mode ?? ''})` : t('mgr.stopped')) : '—'}
            {' · '}Listener: {listener ? (listener.running ? t('mgr.running') : t('mgr.stopped')) : '—'}
            {' · '}{t('mgr.verdictWatch')}: {verdictWatch ? (verdictWatch.running ? t('mgr.running') : t('mgr.stopped')) : '—'}
          </p>
        )}
        <div style={{ marginTop: 16 }}>
          <label className="toggle">
            <input type="checkbox" checked={s.kill_switch_on} disabled={busy !== ''}
              onChange={() => act(s.kill_switch_on ? t('mgr.killSwitchOff') : t('mgr.killSwitchOn'), () => toggleKillSwitch(!s.kill_switch_on))} />
            <strong style={{ color: s.kill_switch_on ? 'var(--red)' : 'inherit' }}>
              {s.kill_switch_on ? t('mgr.killSwitchOn') : t('mgr.killSwitchOff')}
            </strong>
          </label>
        </div>
        <div style={{ marginTop: 16 }}>
          <label className="toggle">
            <input type="checkbox" checked={testMode ?? false} disabled={busy !== '' || testMode === null}
              onChange={() => act(t('mgr.testMode'), async () => {
                const r = await setNewsTestMode(!(testMode ?? false))
                setTestMode(r.test_mode)
                return r
              })} />
            <strong>{t('mgr.testMode')}</strong>
          </label>
          <p className="muted small">{t('mgr.testModeHint')}</p>
        </div>
      </div>

      <LogViewer />
    </div>
  )
}
