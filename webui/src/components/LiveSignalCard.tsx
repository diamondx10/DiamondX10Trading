import { apiGet, fmtNum, fmtUsd, type TaLiveResponse } from '../api'
import { useI18n } from '../i18n'
import { useRelativeTime } from './Feed'
import { Empty, Err, Loading, useFetch } from './shared'

// The live TA/FA cycle record (rule 83): written by live every M15 cycle
// to decisions/ta-sync/<desk>-latest.json and served by GET /api/ta-live.
// Shared by the Signals tab (follows the selected desk) and the Overview
// tab (fixed to xauusd). No auto-polling: loads on mount and on refreshKey
// change; the parent owns the Refresh button.
export default function LiveSignalCard({ desk, refreshKey = 0 }: { desk: string; refreshKey?: number }) {
  const { t } = useI18n()
  const relTime = useRelativeTime()
  const live = useFetch(() => apiGet<TaLiveResponse>(`/api/ta-live?desk=${desk}`), [desk, refreshKey])

  const yn = (v: boolean | null | undefined) => (v === null || v === undefined ? '—' : v ? t('sig.liveYes') : t('sig.liveNo'))

  return (
    <div className="card">
      <h2>{t('sig.liveTitle')}</h2>
      {live.loading ? <Loading /> : live.error || !live.data ? <Err message={live.error ?? t('common.empty')} onRetry={live.reload} />
        : !live.data.record ? <Empty text={t('sig.liveEmpty')} /> : (() => {
          const r = live.data.record
          const ind = r.indicators
          const ageMin = r.updated_utc ? (Date.now() - Date.parse(r.updated_utc)) / 60000 : null
          const stale = ageMin !== null && ageMin > 30
          return (
            <div>
              <p className="muted small">
                {r.symbol} · {r.stamp ?? '—'} · {r.updated_utc ? relTime(r.updated_utc) : '—'}
                {stale && <> · <span style={{ color: 'var(--red)', fontWeight: 600 }}>{t('sig.liveStale')}</span></>}
              </p>
              <p>
                <span className="stat-label">{t('sig.liveTaSignal')}: </span>
                <span className={`badge ${(r.ta_signal ?? '').toLowerCase()}`}>{r.ta_signal ?? '—'}</span>
                {r.ta_reason && <span className="small"> {r.ta_reason}</span>}
              </p>
              <div className="grid">
                <div><div className="stat-label">SMA10</div><div>{fmtNum(ind.sma10, 2)}</div></div>
                <div><div className="stat-label">SMA30</div><div>{fmtNum(ind.sma30, 2)}</div></div>
                <div><div className="stat-label">RSI</div><div>{fmtNum(ind.rsi, 1)}</div></div>
                <div><div className="stat-label">ADX</div><div>{fmtNum(ind.adx, 1)}</div></div>
                <div><div className="stat-label">ATR%</div><div>{ind.atr_pct === null ? '—' : `${fmtNum(ind.atr_pct * 100, 3)}%`}</div></div>
                <div><div className="stat-label">{t('sig.liveH1')}</div><div>{ind.h1_trend ?? '—'}</div></div>
              </div>
              <p>
                <span className="stat-label">{t('sig.liveFa')}: </span>
                {r.fa === null ? <span className="muted small">{t('sig.liveFaNone')}</span> : (
                  <span>
                    <span className={`badge ${(r.fa.direction ?? '').toLowerCase()}`}>{r.fa.direction ?? '—'}</span>
                    {' '}{r.fa.confidence === null ? '—' : `${(r.fa.confidence * 100).toFixed(0)}%`}
                    {r.fa.factor !== null && r.fa.factor !== undefined && <> · ×{fmtNum(r.fa.factor, 2)}</>}
                    {r.fa.blocked ? <> · <span style={{ color: 'var(--red)', fontWeight: 600 }}>{t('sig.liveBlocked')}</span></> : null}
                    {r.fa.status ? <> · <span className="muted small">{r.fa.status}</span></> : null}
                  </span>
                )}
              </p>
              <p>
                <span className="stat-label">{t('sig.liveAi')}: </span>
                {r.ai === null ? <span className="muted small">{t('sig.liveAiNone')}</span> : (
                  <span>
                    {r.ai.win_prob === null ? '—' : `${(r.ai.win_prob * 100).toFixed(1)}%`}
                    {r.ai.blocked ? <> · <span style={{ color: 'var(--red)', fontWeight: 600 }}>{t('sig.liveBlocked')}</span></> : null}
                  </span>
                )}
              </p>
              <p className="muted small">
                <span className="stat-label">{t('sig.liveGates')}: </span>
                {t('sig.liveGateKill')}: {yn(r.gates.kill_switch)} · {t('sig.liveGateSession')}: {yn(r.gates.session)} · {t('sig.liveGateMarket')}: {yn(r.gates.market_closed)} · {t('sig.liveGateMargin')}: {yn(r.gates.margin)} · {t('sig.liveGateTrade')}: {yn(r.gates.trade_allowed)}
              </p>
              <p>
                <span className="stat-label">{t('sig.liveDecision')}: </span>
                <span className={`badge ${(r.decision ?? '').toLowerCase()}`}>{r.decision ?? '—'}</span>
                {r.reason && <span className="small"> {r.reason}</span>}
              </p>
              {r.price !== null && (
                <p>
                  <span className="stat-label">{t('sig.liveOrder')}: </span>
                  {t('sig.livePrice')} {fmtNum(r.price, 2)}
                  {r.sl !== null && <> · SL {fmtNum(r.sl, 2)}</>}
                  {r.tp !== null && <> · TP {fmtNum(r.tp, 2)}</>}
                  {r.volume !== null && <> · {fmtNum(r.volume, 2)} lot</>}
                  {r.risk_usd !== null && <> · {fmtUsd(r.risk_usd)}</>}
                </p>
              )}
              {r.pending_order_id && (
                <p><span className="stat-label">{t('sig.livePending')}: </span><span className="small">{r.pending_order_id}</span></p>
              )}
            </div>
          )
        })()}
    </div>
  )
}
